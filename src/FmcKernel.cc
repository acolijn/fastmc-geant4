#include "fastmc/FmcKernel.hh"

#include "fastmc/FmcGammaPhysics.hh"
#include "fastmc/FmcRayTracer.hh"

#include "G4AtomicShells.hh"
#include "G4Element.hh"
#include "G4Exception.hh"
#include "G4Material.hh"
#include "G4PhysicalConstants.hh"
#include "G4SystemOfUnits.hh"
#include "Randomize.hh"

#include <algorithm>
#include <cmath>

FmcKernel::FmcKernel(FmcRayTracer& tracer, const FmcGammaPhysics& physics)
  : fTracer(tracer), fPhysics(physics)
{}

double FmcKernel::ForceInteraction(double energy, double from, std::size_t& chosenSegment,
                                   double& distance)
{
  // Probability of the first interaction in each fiducial segment beyond
  // from: (survival up to the segment) * (1 - exp(-mu * length)).
  // For one segment the sum is 1 - exp(-mu L), as in the Python code. For a
  // fiducial volume crossed more than once, the material between the
  // crossings attenuates but gives no event.
  fPieces.clear();
  double survival = 1.;
  double total = 0.;
  for (std::size_t i = 0; i < fRay.segments.size(); ++i) {
    const auto& segment = fRay.segments[i];
    if (segment.end <= from) continue;
    const double mu = fPhysics.Attenuation(segment.material, energy).Total();
    const double tau = mu * (segment.end - std::max(segment.begin, from));
    if (segment.fiducial && tau > 0.) {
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

bool FmcKernel::RunGamma(double energy, const G4ThreeVector& position,
                         const G4ThreeVector& direction, double walkerWeight, int nScatter,
                         FmcEvent& event)
{
  event.Clear();

  G4ThreeVector currentDirection = direction;
  fTracer.Trace(position, currentDirection, fRay);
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
    const double p2 = ForceInteraction(energy, from, segmentIndex, distance);
    if (p2 <= 0.) return false;
    event.p2 *= p2;

    FmcSite site;
    site.position = fRay.PointAt(distance);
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
    const double t = compton->SampleOneMinusCos(energyMeV, lowSampled / MeV, highSampled / MeV,
                                                G4UniformRand(), G4UniformRand());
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
    fTracer.Trace(site.position, currentDirection, fRay);
    from = 0.;

    if (last) {
      // p4: the photon leaves without an interaction in an active volume.
      event.p4 = std::exp(-fRay.OpticalDepth(
        [this, energy](const G4Material* m) { return fPhysics.Attenuation(m, energy).Total(); },
        0., fRay.Length(), true));
    }
  }

  event.weight = walkerWeight * event.p1 * event.p2 * event.p3 * event.p4;
  return true;
}
