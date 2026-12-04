#include "fastmc/FmcKernel.hh"

#include "fastmc/FmcGammaPhysics.hh"
#include "fastmc/FmcNeutronPhysics.hh"
#include "fastmc/FmcRayTracer.hh"

#include <chrono>

#include "G4AtomicShells.hh"
#include "G4DynamicParticle.hh"
#include "G4Element.hh"
#include "G4Exception.hh"
#include "G4Gamma.hh"
#include "G4LossTableManager.hh"
#include "G4Material.hh"
#include "G4MaterialCutsCouple.hh"
#include "G4Neutron.hh"
#include "G4PhysicalConstants.hh"
#include "G4ProductionCutsTable.hh"
#include "G4VEmAngularDistribution.hh"
#include "G4VEmModel.hh"
#include "G4VEmProcess.hh"
#include "G4SystemOfUnits.hh"
#include "Randomize.hh"

#include <algorithm>
#include <cmath>

namespace
{
// A photon path with more Rayleigh scatters than this is cut off (never seen;
// protects against a loop in a closed geometry).
const int kMaxKinks = 10000;
}  // namespace

FmcKernel::FmcKernel(FmcRayTracer& tracer, const FmcGammaPhysics& physics)
  : fTracer(tracer), fPhysics(physics)
{}

FmcKernel::~FmcKernel() = default;

void FmcKernel::TracePath(const G4ThreeVector& position, const G4ThreeVector& direction,
                          double energy, int phase)
{
  // Path statistics of this call (step 0 of the Rayleigh speed-up).
  struct Clock
  {
    FmcTraceStats& stats;
    int phase;
    std::chrono::steady_clock::time_point start = std::chrono::steady_clock::now();
    ~Clock()
    {
      stats.seconds[phase] +=
        std::chrono::duration<double>(std::chrono::steady_clock::now() - start).count();
    }
  } clock{fStats, phase};
  ++fStats.paths[phase];
  ++fStats.traces[phase];

  fTracer.Trace(position, direction, fRay);
  if (!fRayleigh || !fRay.complete) return;

  // Rayleigh scattering is independent of the other processes: its place is
  // drawn from its own attenuation coefficient, as in an analog simulation.
  //
  // Cut (fRayleighCut > 0): no more scatters are drawn once the optical depth
  // of the other processes in active volumes, from the start of the path,
  // passes the cut; the path goes on straight from there. Every use of the
  // path beyond that point carries a factor exp(-tau) <= exp(-cut): the
  // survival in p1 and p2, and the escape probability p4 (which counts active
  // volumes only). So the result changes by at most exp(-cut) per kernel call.
  // A degraded photon in xenon would otherwise make hundreds of scatters, far
  // beyond the point where it would have been absorbed.
  auto activeDepth = [this, energy](const FmcSegment& segment, double length) {
    return segment.volumeClass == FmcVolumeClass::Active
             ? fPhysics.Attenuation(segment.material, energy).Total() * length
             : 0.;
  };
  double depth = 0.;  // optical depth of the other processes in active volumes so far
  std::size_t first = 0;  // first segment of the leg that is being followed
  for (int kink = 0; kink < kMaxKinks; ++kink) {
    double target = -std::log(1. - G4UniformRand());  // optical depth to the scatter
    double at = -1.;
    std::size_t index = 0;
    for (std::size_t i = first; i < fRay.segments.size(); ++i) {
      const auto& segment = fRay.segments[i];
      const double mu = fPhysics.Rayleigh(segment.material, energy);
      const double tau = mu * segment.Length();
      if (mu > 0. && tau >= target) {
        at = segment.begin + target / mu;
        index = i;
        depth += activeDepth(segment, at - segment.begin);
        break;
      }
      target -= tau;
      depth += activeDepth(segment, segment.Length());
      if (fRayleighCut > 0. && depth >= fRayleighCut) return;
    }
    if (at < 0.) return;  // the photon leaves the world first
    if (fRayleighCut > 0. && depth >= fRayleighCut) return;

    const G4ThreeVector point = fRay.PointAt(at);
    const G4ThreeVector scattered =
      SampleRayleigh(fRay.segments[index].material, energy, fRay.DirectionAt(at));

    // Cut the path at the scatter and continue it in the new direction.
    fRay.segments.resize(index + 1);
    fRay.segments.back().end = at;
    while (!fRay.fiducial.empty() && fRay.fiducial.back().begin >= at) fRay.fiducial.pop_back();
    if (!fRay.fiducial.empty() && fRay.fiducial.back().end > at) fRay.fiducial.back().end = at;
    if (fRay.legs.empty()) fRay.legs.push_back({0., fRay.origin, fRay.direction});
    fRay.legs.push_back({at, point, scattered});

    ++fStats.kinks[phase];
    ++fStats.traces[phase];
    fTracer.Trace(point, scattered, fNext);
    first = fRay.segments.size();
    for (auto segment : fNext.segments) {
      segment.begin += at;
      segment.end += at;
      fRay.segments.push_back(segment);
    }
    for (auto interval : fNext.fiducial) {
      interval.begin += at;
      interval.end += at;
      fRay.fiducial.push_back(interval);
    }
    fRay.complete = fRay.complete && fNext.complete;
    if (!fRay.complete) return;
  }
}

G4ThreeVector FmcKernel::SampleRayleigh(const G4Material* material, double energy,
                                        const G4ThreeVector& direction)
{
  if (fRayleighModel == nullptr) {
    // The Rayleigh model of the physics list, of this thread.
    for (auto* process : G4LossTableManager::Instance()->GetEmProcessVector()) {
      if (process != nullptr && process->GetProcessName() == "Rayl") {
        fRayleighModel = process->EmModel(0);
      }
    }
    if (fRayleighModel == nullptr) {
      G4Exception("FmcKernel::SampleRayleigh", "fastmc011", FatalException,
                  "/fastmc/gamma/rayleigh needs a physics list with Rayleigh scattering "
                  "(process Rayl; with /process/em/UseGeneralProcess false).");
    }
    else if (fRayleighModel->GetAngularDistribution() == nullptr) {
      G4ExceptionDescription message;
      message << "/fastmc/gamma/rayleigh: the Rayleigh model " << fRayleighModel->GetName()
              << " of this physics list has no separate angular generator and is not supported. "
                 "Supported: the Livermore Rayleigh model (lists standard, option3, option4, "
                 "livermore).";
      G4Exception("FmcKernel::SampleRayleigh", "fastmc012", FatalException, message);
    }
  }
  auto found = fCouples.find(material);
  if (found == fCouples.end()) {
    const G4MaterialCutsCouple* match = nullptr;
    const auto* couples = G4ProductionCutsTable::GetProductionCutsTable();
    for (std::size_t i = 0; i < couples->GetTableSize(); ++i) {
      const auto* couple = couples->GetMaterialCutsCouple(static_cast<G4int>(i));
      if (couple->GetMaterial() == material && couple->IsUsed()) match = couple;
    }
    found = fCouples.emplace(material, match).first;
  }
  // On the stack: a G4DynamicParticle kept on the heap by this object would be
  // returned to the Geant4 allocator of its thread when the program ends,
  // after that allocator is gone (abort at exit in a few percent of the runs).
  G4DynamicParticle photon(G4Gamma::Gamma(), direction, energy);
  const G4Element* element =
    (found->second != nullptr && material->GetNumberOfElements() > 1)
      ? fRayleighModel->SelectRandomAtom(found->second, G4Gamma::Gamma(), energy)
      : material->GetElement(0);
  return fRayleighModel->GetAngularDistribution()->SampleDirection(&photon, energy,
                                                                   element->GetZasInt(), material);
}

void FmcKernel::Escape(const std::function<double(const G4Material*)>& mu, double energy,
                       const G4ParticleDefinition* particle, FmcEvent& event)
{
  if (!fFollowOut) {
    // The particle leaves without an interaction in an active volume, on a straight line.
    event.p4 = std::exp(-fRay.OpticalDepth(mu, 0., fRay.Length(), true));
    return;
  }
  // Up to the end of the active volume the particle is in; from there Geant4.
  double end = fRay.Length();
  bool leaves = false;
  for (const auto& segment : fRay.segments) {
    if (segment.volumeClass != FmcVolumeClass::Active) {
      end = segment.begin;
      leaves = true;
      break;
    }
  }
  event.p4 = std::exp(-fRay.OpticalDepth(mu, 0., end, true));
  if (leaves) {
    event.hasExit = true;
    event.exitParticle = particle;
    event.exitPosition = fRay.PointAt(end);
    event.exitDirection = fRay.DirectionAt(end);
    event.exitEnergy = energy;
  }
}

double FmcKernel::ForceInteraction(const std::function<double(const G4Material*)>& muOf,
                                   double from, bool toFirstPassive, std::size_t& chosenSegment,
                                   double& distance)
{
  // Probability of the first interaction in each fiducial segment beyond
  // from: (survival up to the segment) * (1 - exp(-mu * length)).
  // For one segment the sum is 1 - exp(-mu L), as in the Python code. For a
  // fiducial volume crossed more than once, the material between the
  // crossings attenuates but gives no event.
  // With toFirstPassive the search ends at the first segment that is not
  // active: there the follow-out hands the particle to Geant4 (Escape), and
  // an interaction beyond it would be counted twice, once here and once as a
  // site of the particle followed by Geant4.
  fPieces.clear();
  double survival = 1.;
  double total = 0.;
  for (std::size_t i = 0; i < fRay.segments.size(); ++i) {
    const auto& segment = fRay.segments[i];
    if (segment.end <= from) continue;
    if (toFirstPassive && segment.volumeClass != FmcVolumeClass::Active) break;
    const double mu = muOf(segment.material);
    const double tau = mu * (segment.end - std::max(segment.begin, from));
    // Only in an active volume: a fiducial solid may reach into passive material.
    if (segment.fiducial && segment.volumeClass == FmcVolumeClass::Active && tau > 0.) {
      const double probability = survival * -std::expm1(-tau);
      fPieces.push_back({i, probability, mu});
      total += probability;
    }
    survival *= std::exp(-tau);
  }
  if (total <= 0.) return 0.;

  // A segment in proportion to its probability, then the distance inside it
  // from the exponential distribution cut at its length.
  double pick = G4UniformRand() * total;
  std::size_t chosen = 0;
  for (; chosen + 1 < fPieces.size(); ++chosen) {
    if (pick < fPieces[chosen].probability) break;
    pick -= fPieces[chosen].probability;
  }
  const auto& piece = fPieces[chosen];
  const auto& segment = fRay.segments[piece.segment];
  const double begin = std::max(segment.begin, from);
  const double cut = -std::expm1(-piece.mu * (segment.end - begin));
  chosenSegment = piece.segment;
  distance = begin - std::log1p(-G4UniformRand() * cut) / piece.mu;
  return total;
}

double FmcKernel::PrepareFirstRay(bool neutron, double energy, const G4ThreeVector& position,
                                  const G4ThreeVector& direction)
{
  if (neutron)
    fTracer.Trace(position, direction, fRay);
  else
    TracePath(position, direction, energy, 0);
  fFirst = fRay;
  fUseFirst = true;
  if (!fRay.complete || fRay.fiducial.empty()) return 1.;

  const double to = fRay.fiducial.front().begin;
  const double tau =
    neutron ? fRay.OpticalDepth([this, energy](const G4Material* m) { return fNeutron->Total(m, energy); },
                                0., to)
            : fRay.OpticalDepth(
                [this, energy](const G4Material* m) { return fPhysics.Attenuation(m, energy).Total(); },
                0., to);
  return std::exp(-tau);
}

bool FmcKernel::RunGamma(double energy, const G4ThreeVector& position,
                         const G4ThreeVector& direction, double walkerWeight, int nScatter,
                         FmcEvent& event)
{
  event.Clear();

  event.pRoulette = fRouletteFactor;

  G4ThreeVector currentDirection = direction;
  if (fUseFirst)
    fRay = fFirst;
  else
    TracePath(position, currentDirection, energy, 0);
  if (!fRay.complete) {
    // The navigator did not reach the world boundary: the attenuation along
    // the ray is not known. No event.
    ++fIncompleteRays;
    return false;
  }
  if (fRay.fiducial.empty()) return false;

  // p1: no interaction before the first entry of the fiducial volume.
  double from = fRay.fiducial.front().begin;
  event.p1 = std::exp(-fRay.OpticalDepth(
    [this, energy](const G4Material* m) { return fPhysics.Attenuation(m, energy).Total(); }, 0.,
    from));

  double deposited = 0.;
  for (int scatter = 1; scatter <= nScatter; ++scatter) {
    const bool last = (scatter == nScatter);

    // p2: the interaction takes place inside the fiducial volume.
    std::size_t segmentIndex = 0;
    double distance = 0.;
    const double p2 = ForceInteraction(
      [this, energy](const G4Material* m) { return fPhysics.Attenuation(m, energy).Total(); },
      from, fFollowOut && scatter > 1, segmentIndex, distance);
    if (p2 <= 0.) return false;
    event.p2 *= p2;

    FmcSite site;
    site.position = fRay.PointAt(distance);
    currentDirection = fRay.DirectionAt(distance);
    event.nRayleigh += fRay.KinksBefore(distance);
    const G4Material* material = fRay.segments[segmentIndex].material;

    // p3: the interaction keeps the event inside the recoil window.
    const auto mu = fPhysics.Attenuation(material, energy);
    const double fInc = mu.incoherent / mu.Total();
    const double low = last ? std::max(0., fEMin - deposited) : 0.;
    const double high = std::min(energy, fEMax - deposited);

    // With shell binding and Doppler broadening the deposit is not fixed by
    // the angle. The angle is then drawn in a range widened by the largest
    // Doppler shift, and an event whose deposit ends outside the limits is
    // dropped; the weight stays that of the range that was sampled.
    const FmcDoppler* doppler = fPhysics.Doppler();
    const double lowSampled = doppler ? std::max(0., low - FmcDoppler::Margin(low)) : low;
    const double highSampled = doppler ? std::min(energy, high + FmcDoppler::Margin(high)) : high;

    const FmcCompton* compton = nullptr;
    double pCompton = 0.;
    if (fInc > 0. && high > low) {
      if (material->GetNumberOfElements() != 1) {
        G4ExceptionDescription message;
        message << "Fiducial volume material " << material->GetName()
                << " has more than one element; Compton sampling for compounds is not implemented.";
        G4Exception("FmcKernel::RunGamma", "fastmc010", FatalException, message);
      }
      compton = &fPhysics.Compton(material->GetElement(0)->GetZasInt());
      // Unrestricted deposit: no factor, as in the Python code (do_compton
      // restricts only if the limit is below the photon energy).
      const bool restricted = lowSampled > 0. || highSampled < energy;
      pCompton = fInc * (restricted
                           ? compton->WindowProbability(energy / MeV, lowSampled / MeV,
                                                        highSampled / MeV)
                           : 1.);
    }
    const double total = deposited + energy;
    const double pAbsorption = (last && total >= fEMin && total <= fEMax) ? 1. - fInc : 0.;
    const double pAccept = pCompton + pAbsorption;
    if (pAccept <= 0.) return false;
    event.p3 *= pAccept;

    if (G4UniformRand() * pAccept >= pCompton) {
      // Absorption: the photon ends here. All its energy is deposited.
      site.deposit = energy;
      if (G4UniformRand() * mu.absorption < mu.pair && energy > 2. * electron_mass_c2) {
        // Pair production: the kinetic energy is shared between electron and
        // positron (uniformly), both along the photon.
        site.process = FmcSite::Process::Pair;
        const double kinetic = energy - 2. * electron_mass_c2;
        site.electronEnergy = kinetic * G4UniformRand();
        site.positronEnergy = kinetic - site.electronEnergy;
        site.electronDirection = site.positronDirection = currentDirection;
      }
      else {
        // Photoelectric absorption by the innermost shell that the photon can
        // ionise; the binding energy stays local. Electron along the photon.
        site.process = FmcSite::Process::Absorption;
        const int Z = material->GetElement(0)->GetZasInt();
        double binding = 0.;
        for (int shell = 0; shell < G4AtomicShells::GetNumberOfShells(Z); ++shell) {
          binding = G4AtomicShells::GetBindingEnergy(Z, shell);
          if (binding < energy) break;
        }
        site.electronEnergy = std::max(0., energy - binding);
        site.electronDirection = currentDirection;
      }
      event.sites.push_back(site);
      break;
    }

    const double energyMeV = energy / MeV;
    // Two random numbers in a fixed order. As arguments of the call their order
    // is left to the compiler (clang and gcc differ), and the events would
    // depend on the machine.
    const double u1 = G4UniformRand();
    const double u2 = G4UniformRand();
    const double t =
      compton->SampleOneMinusCos(energyMeV, lowSampled / MeV, highSampled / MeV, u1, u2);
    site.process = FmcSite::Process::Compton;
    double binding = 0.;
    if (doppler) {
      site.deposit = doppler->Deposit(material->GetElement(0)->GetZasInt(), energy, t, &binding);
      if (site.deposit < low || site.deposit > high) return false;
    }
    else {
      site.deposit = FmcCompton::DepositOfOneMinusCos(energyMeV, t) * MeV;
    }

    // Direction of the scattered photon.
    const double cosTheta = 1. - t;
    const double sinTheta = std::sqrt(std::max(0., 1. - cosTheta * cosTheta));
    const double phi = twopi * G4UniformRand();
    G4ThreeVector scattered(sinTheta * std::cos(phi), sinTheta * std::sin(phi), cosTheta);
    scattered.rotateUz(currentDirection);

    // The electron takes the momentum difference of the two photons.
    site.electronEnergy = std::max(0., site.deposit - binding);
    const G4ThreeVector recoil = energy * currentDirection - (energy - site.deposit) * scattered;
    site.electronDirection = recoil.mag2() > 0. ? recoil.unit() : currentDirection;

    event.sites.push_back(site);
    deposited += site.deposit;
    energy -= site.deposit;
    if (energy <= 0.) break;  // all energy transferred: no photon left
    currentDirection = scattered;
    TracePath(site.position, currentDirection, energy, last ? 2 : 1);
    if (!fRay.complete) {
      ++fIncompleteRays;
      return false;
    }
    from = 0.;

    if (last) {
      event.nRayleigh += fRay.KinksBefore(fRay.Length());
      // p4: the photon leaves without an interaction in an active volume.
      Escape([this, energy](const G4Material* m) { return fPhysics.Attenuation(m, energy).Total(); },
             energy, G4Gamma::Gamma(), event);
    }
  }

  event.weight = walkerWeight * event.p1 * event.p2 * event.p3 * event.p4 * event.pRoulette;
  return true;
}

bool FmcKernel::RunNeutron(double energy, const G4ThreeVector& position,
                           const G4ThreeVector& direction, double walkerWeight, int nScatter,
                           FmcEvent& event)
{
  event.Clear();
  if (fNeutron == nullptr) {
    G4Exception("FmcKernel::RunNeutron", "fastmc013", FatalException,
                "No neutron physics set.");
    return false;
  }

  event.pRoulette = fRouletteFactor;

  G4ThreeVector currentDirection = direction;
  if (fUseFirst)
    fRay = fFirst;
  else
    fTracer.Trace(position, currentDirection, fRay);
  if (!fRay.complete) {
    ++fIncompleteRays;
    return false;
  }
  if (fRay.fiducial.empty()) return false;

  auto sigma = [this, &energy](const G4Material* m) { return fNeutron->Total(m, energy); };

  // p1: no interaction before the first entry of the fiducial volume.
  double from = fRay.fiducial.front().begin;
  event.p1 = std::exp(-fRay.OpticalDepth(sigma, 0., from));

  const int elastic = fNeutron->FindProcess("hadElastic");
  FmcNeutronPhysics::FinalState state;
  for (int scatter = 1; scatter <= nScatter; ++scatter) {
    const bool last = (scatter == nScatter);

    // p2: the interaction takes place inside the fiducial volume.
    std::size_t segmentIndex = 0;
    double distance = 0.;
    const double p2 = ForceInteraction(sigma, from, fFollowOut && scatter > 1, segmentIndex, distance);
    if (p2 <= 0.) return false;
    event.p2 *= p2;

    FmcSite site;
    site.position = fRay.PointAt(distance);
    const G4Material* material = fRay.segments[segmentIndex].material;

    // The process, in proportion to the cross-sections; or elastic with its fraction as weight.
    const auto& sigmas = fNeutron->Sigma(material, energy);
    const double total = fNeutron->Total(material, energy);
    std::size_t process = 0;
    if (fForceElastic) {
      if (elastic < 0 || sigmas[elastic] <= 0.) return false;
      process = static_cast<std::size_t>(elastic);
      event.p3 *= sigmas[process] / total;
    }
    else {
      double pick = G4UniformRand() * total;
      for (; process + 1 < sigmas.size(); ++process) {
        if (pick < sigmas[process]) break;
        pick -= sigmas[process];
      }
    }

    fNeutron->Interact(process, energy, site.position, currentDirection,
                       fTracer.TouchableAt(site.position, currentDirection), state);
    site.process = FmcSite::Process::Other;
    site.name = fNeutron->ProcessName(process);
    site.deposit = state.local;
    site.depositNR = state.localRecoil;
    if (fNeutronSecondaries) {
      for (const auto& other : state.others) {
        site.secondaries.push_back({other.definition, other.energy, other.direction});
      }
    }
    event.sites.push_back(site);

    if (!state.hasNeutron) {
      // Capture, or a reaction without a neutron: the chain ends here.
      if (!last) return false;
      break;
    }
    energy = state.neutronEnergy;
    currentDirection = state.neutronDirection;
    fTracer.Trace(site.position, currentDirection, fRay);
    if (!fRay.complete) {
      ++fIncompleteRays;
      return false;
    }
    from = 0.;

    if (last) Escape(sigma, energy, G4Neutron::Definition(), event);
  }

  event.weight = walkerWeight * event.p1 * event.p2 * event.p3 * event.p4 * event.pRoulette;
  return true;
}
