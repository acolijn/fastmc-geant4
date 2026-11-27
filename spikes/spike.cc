// Throw-away technical spikes of implementation step 0. Not part of the library.
//
// Spike A (/spike/navigator true): trace straight rays through the geometry
//   with a second G4Navigator while Geant4 is tracking. Checks the path length
//   in the LXe against the analytic chord and reports the cost per ray.
//
// Spike B (/spike/neutron true): sample neutron final states by calling the
//   PostStepDoIt of the real hadronic processes on a scratch track in LXe.

#include "Actions.hh"
#include "Application.hh"
#include "DetectorConstruction.hh"

#include "G4AutoLock.hh"
#include "G4DynamicParticle.hh"
#include "G4GenericMessenger.hh"
#include "G4HadronicProcess.hh"
#include "G4Navigator.hh"
#include "G4Neutron.hh"
#include "G4ParticleChange.hh"
#include "G4ProcessManager.hh"
#include "G4ProcessVector.hh"
#include "G4RunManager.hh"
#include "G4Step.hh"
#include "G4SystemOfUnits.hh"
#include "G4Threading.hh"
#include "G4TouchableHistory.hh"
#include "G4Track.hh"
#include "G4TransportationManager.hh"
#include "G4CrossSectionDataStore.hh"

#include <algorithm>
#include <chrono>
#include <cmath>
#include <iomanip>
#include <map>
#include <string>
#include <vector>

namespace
{
struct SpikeFlags
{
  G4bool navigator = false;
  G4bool neutron = false;
} gFlags;

struct NavigatorStats
{
  long rays = 0;
  long segments = 0;
  long badRays = 0;  // |navigator - analytic| > 1 micrometre
  double maxDiff = 0.;
  double seconds = 0.;
} gNav;

G4Mutex gMutex = G4MUTEX_INITIALIZER;

// One navigator per thread, independent of the tracking navigator.
G4Navigator* ThreadNavigator()
{
  static G4ThreadLocal G4Navigator* navigator = nullptr;
  if (navigator == nullptr) {
    navigator = new G4Navigator;
    navigator->SetWorldVolume(G4TransportationManager::GetTransportationManager()
                                ->GetNavigatorForTracking()
                                ->GetWorldVolume());
  }
  return navigator;
}

// Path length inside the volume "LXe" along a straight ray, from the navigator.
double TraceLXe(G4ThreeVector point, const G4ThreeVector& direction, long& nSegments)
{
  auto* navigator = ThreadNavigator();
  auto* volume = navigator->LocateGlobalPointAndSetup(point, &direction, false, false);
  double inLXe = 0.;
  int guard = 0;
  while (volume != nullptr && guard++ < 1000) {
    G4double safety = 0.;
    const G4double step = navigator->ComputeStep(point, direction, kInfinity, safety);
    if (step == kInfinity) break;
    if (volume->GetName() == "LXe") inLXe += step;
    ++nSegments;
    point += step * direction;
    navigator->SetGeometricallyLimitedStep();
    volume = navigator->LocateGlobalPointAndSetup(point, &direction, true, false);
  }
  return inLXe;
}

// Analytic chord of a ray (forward direction only) in a cylinder around the z axis.
double ChordInCylinder(const G4ThreeVector& p, const G4ThreeVector& d, double radius, double halfZ)
{
  double t0 = 0.;
  double t1 = 1e99;
  if (std::abs(d.z()) < 1e-14) {
    if (std::abs(p.z()) > halfZ) return 0.;
  }
  else {
    double ta = (-halfZ - p.z()) / d.z();
    double tb = (halfZ - p.z()) / d.z();
    if (ta > tb) std::swap(ta, tb);
    t0 = std::max(t0, ta);
    t1 = std::min(t1, tb);
  }
  const double a = d.x() * d.x() + d.y() * d.y();
  const double b = 2. * (p.x() * d.x() + p.y() * d.y());
  const double c = p.x() * p.x() + p.y() * p.y() - radius * radius;
  if (a < 1e-28) {
    if (c > 0.) return 0.;
  }
  else {
    const double disc = b * b - 4. * a * c;
    if (disc <= 0.) return 0.;
    const double s = std::sqrt(disc);
    t0 = std::max(t0, (-b - s) / (2. * a));
    t1 = std::min(t1, (-b + s) / (2. * a));
  }
  return t1 > t0 ? t1 - t0 : 0.;
}

void SpikeNavigator(const G4Step* step)
{
  const auto* track = step->GetTrack();
  if (track->GetTrackStatus() != fAlive) return;
  if (track->GetParticleDefinition()->GetParticleName() != "gamma") return;

  const auto* detector = static_cast<const DetectorConstruction*>(
    G4RunManager::GetRunManager()->GetUserDetectorConstruction());
  const auto& par = detector->Parameters();

  const G4ThreeVector point = step->GetPostStepPoint()->GetPosition();
  const G4ThreeVector direction = step->GetPostStepPoint()->GetMomentumDirection();

  long nSegments = 0;
  const auto start = std::chrono::steady_clock::now();
  const double traced = TraceLXe(point, direction, nSegments);
  const auto stop = std::chrono::steady_clock::now();
  const double analytic = ChordInCylinder(point, direction, par.lxeRadius, 0.5 * par.lxeHeight);
  const double diff = std::abs(traced - analytic);

  G4AutoLock lock(&gMutex);
  ++gNav.rays;
  gNav.segments += nSegments;
  gNav.maxDiff = std::max(gNav.maxDiff, diff);
  if (diff > 1. * um) ++gNav.badRays;
  gNav.seconds += std::chrono::duration<double>(stop - start).count();
}

G4HadronicProcess* FindNeutronProcess(const G4String& name)
{
  auto* processes = G4Neutron::Definition()->GetProcessManager()->GetProcessList();
  for (std::size_t i = 0; i < processes->size(); ++i) {
    if ((*processes)[i]->GetProcessName() == name) {
      return dynamic_cast<G4HadronicProcess*>((*processes)[i]);
    }
  }
  return nullptr;
}

void SampleNeutron(const G4String& processName, G4double energy, int nCalls)
{
  auto* process = FindNeutronProcess(processName);
  if (process == nullptr) {
    G4cout << "SPIKE B: process " << processName << " not found" << G4endl;
    return;
  }

  const G4ThreeVector position(0., 0., 0.);  // centre of the LXe
  const G4ThreeVector direction(0., 0., 1.);
  auto* navigator = ThreadNavigator();
  auto* volume = navigator->LocateGlobalPointAndSetup(position, &direction, false, false);
  G4TouchableHandle touchable = navigator->CreateTouchableHistory();
  const auto* material = volume->GetLogicalVolume()->GetMaterial();

  long nNoSecondary = 0, nKilled = 0, nSecondaries = 0, nGammas = 0;
  double maxRecoil = 0., sumRecoil = 0., maxImbalance = 0., sumCos = 0., sumGammaEnergy = 0.;
  std::map<std::string, long> recoilNames;
  std::vector<long> recoilHist(8, 0);  // 5 keV bins, 0 to 40 keV
  double macroXS = 0.;

  const auto start = std::chrono::steady_clock::now();
  for (int i = 0; i < nCalls; ++i) {
    auto* particle = new G4DynamicParticle(G4Neutron::Definition(), direction, energy);
    auto* track = new G4Track(particle, 0., position);
    track->SetTouchableHandle(touchable);
    track->SetNextTouchableHandle(touchable);
    track->SetTrackStatus(fAlive);
    auto* step = new G4Step;
    step->InitializeStep(track);
    track->SetStep(step);

    // Prime the cross-section store for this particle, energy and material,
    // as GetMeanFreePath would do during normal tracking.
    macroXS = process->GetCrossSectionDataStore()->ComputeCrossSection(particle, material);

    auto* change = dynamic_cast<G4ParticleChange*>(process->PostStepDoIt(*track, *step));

    const G4int n = change->GetNumberOfSecondaries();
    if (n == 0) ++nNoSecondary;
    const bool killed = change->GetTrackStatus() != fAlive;
    if (killed) ++nKilled;
    double energyOut = killed ? 0. : change->GetEnergy();
    if (!killed) sumCos += change->GetMomentumDirection()->dot(direction);

    for (G4int j = 0; j < n; ++j) {
      auto* secondary = change->GetSecondary(j);
      const auto* definition = secondary->GetParticleDefinition();
      const double kinetic = secondary->GetKineticEnergy();
      ++nSecondaries;
      if (definition->GetParticleName() == "gamma") {
        ++nGammas;
        sumGammaEnergy += kinetic;
      }
      else if (definition->GetAtomicNumber() > 1) {
        ++recoilNames[definition->GetParticleName()];
        maxRecoil = std::max(maxRecoil, kinetic);
        sumRecoil += kinetic;
        const int bin = static_cast<int>(kinetic / (5. * keV));
        if (bin >= 0 && bin < 8) ++recoilHist[bin];
      }
      energyOut += kinetic;
      delete secondary;
    }
    maxImbalance = std::max(maxImbalance, std::abs(energyOut - energy));
    change->Clear();

    delete step;
    delete track;  // deletes the dynamic particle
  }
  const double seconds =
    std::chrono::duration<double>(std::chrono::steady_clock::now() - start).count();

  G4cout << "\nSPIKE B: " << processName << ", E = " << energy / MeV << " MeV, " << nCalls
         << " calls\n"
         << "  macroscopic cross-section     : " << macroXS * cm << " /cm\n"
         << "  calls without secondaries     : " << nNoSecondary << "\n"
         << "  primary killed                : " << nKilled << "\n"
         << "  secondaries per call          : " << double(nSecondaries) / nCalls << "\n"
         << "  gammas per call               : " << double(nGammas) / nCalls
         << ", mean gamma energy per call " << sumGammaEnergy / nCalls / keV << " keV\n"
         << "  mean / max recoil energy      : " << sumRecoil / nCalls / keV << " / "
         << maxRecoil / keV << " keV\n"
         << "  kinematic limit 4A/(1+A)^2 E  : " << 4. * 131.3 / (132.3 * 132.3) * energy / keV
         << " keV (A = 131.3)\n"
         << "  mean cos(theta) of neutron    : " << sumCos / std::max(1L, nCalls - nKilled) << "\n"
         << "  max |E_out - E_in|            : " << maxImbalance / keV << " keV\n"
         << "  time per call                 : " << seconds / nCalls * 1e6 << " microseconds\n"
         << "  recoil spectrum, 5 keV bins   :";
  for (long count : recoilHist) G4cout << " " << count;
  G4cout << "\n  recoil nuclei                 :";
  for (const auto& [name, count] : recoilNames) G4cout << " " << name << ":" << count;
  G4cout << "\n" << G4endl;
}

void SpikeNeutron()
{
  static G4ThreadLocal bool done = false;
  if (done) return;
  done = true;

  G4cout << "\nSPIKE B: neutron processes in this physics list:";
  auto* processes = G4Neutron::Definition()->GetProcessManager()->GetProcessList();
  for (std::size_t i = 0; i < processes->size(); ++i) {
    G4cout << " " << (*processes)[i]->GetProcessName();
  }
  G4cout << G4endl;

  SampleNeutron("hadElastic", 1. * MeV, 100000);
  SampleNeutron("hadElastic", 1. * MeV, 100000);  // repeatability
  SampleNeutron("hadElastic", 5. * MeV, 100000);
  SampleNeutron("neutronInelastic", 1. * MeV, 20000);
  SampleNeutron("neutronInelastic", 5. * MeV, 20000);
}

class SpikeSteppingAction : public SteppingAction
{
  public:
    using SteppingAction::SteppingAction;
    void UserSteppingAction(const G4Step* step) override
    {
      SteppingAction::UserSteppingAction(step);
      if (gFlags.navigator) SpikeNavigator(step);
      if (gFlags.neutron) SpikeNeutron();
    }
};

class SpikeRunAction : public RunAction
{
  public:
    void EndOfRunAction(const G4Run* run) override
    {
      RunAction::EndOfRunAction(run);
      if (!IsMaster() || !gFlags.navigator || gNav.rays == 0) return;
      G4cout << "SPIKE A: second navigator during tracking\n"
             << "  rays traced                   : " << gNav.rays << "\n"
             << "  segments per ray              : " << double(gNav.segments) / gNav.rays << "\n"
             << "  max |navigator - analytic|    : " << gNav.maxDiff / um << " micrometre\n"
             << "  rays off by more than 1 um    : " << gNav.badRays << "\n"
             << "  time per ray                  : " << gNav.seconds / gNav.rays * 1e6
             << " microseconds\n"
             << G4endl;
    }
};

class SpikeActionInitialization : public G4VUserActionInitialization
{
  public:
    SpikeActionInitialization()
    {
      fMessenger = std::make_unique<G4GenericMessenger>(this, "/spike/", "Technical spikes.");
      fMessenger->DeclareProperty("navigator", gFlags.navigator, "Run spike A.");
      fMessenger->DeclareProperty("neutron", gFlags.neutron, "Run spike B.");
    }
    void BuildForMaster() const override { SetUserAction(new SpikeRunAction); }
    void Build() const override
    {
      SetUserAction(new PrimaryGeneratorAction);
      auto* runAction = new SpikeRunAction;
      SetUserAction(runAction);
      auto* eventAction = new EventAction(runAction);
      SetUserAction(eventAction);
      SetUserAction(new SpikeSteppingAction(eventAction));
    }

  private:
    std::unique_ptr<G4GenericMessenger> fMessenger;
};
}  // namespace

int main(int argc, char** argv)
{
  return RunApplication(argc, argv, new SpikeActionInitialization);
}
