// Doppler study (validation check V3): energy deposit of single Compton
// scatters in liquid xenon, sampled from the Compton model of a Geant4
// electromagnetic physics constructor.
//
//   compton_models <macro> <em>     em = livermore | option4 | penelope | option3 | standard
//
// The Compton process of the physics list is called on a scratch gamma track
// placed in the LXe. The deposit is E - E' of the gamma: everything else
// (electron, fluorescence, Auger electrons) counts as deposited locally, as in
// the fastmc kernel. Writes compton_<em>.csv with the deposit spectrum from 0
// to 50 keV in bins of 0.1 keV.
//
// Number of scatters per energy: environment variable N_SAMPLES (default 2e7).

#include "fastmc/FmcConfig.hh"
#include "fastmc/FmcGammaPhysics.hh"

#include "Actions.hh"
#include "Application.hh"

#include "G4DynamicParticle.hh"
#include "G4Gamma.hh"
#include "G4MaterialCutsCouple.hh"
#include "G4Navigator.hh"
#include "G4ParticleChangeForGamma.hh"
#include "G4ProcessManager.hh"
#include "G4ProcessVector.hh"
#include "G4Step.hh"
#include "G4SystemOfUnits.hh"
#include "G4TouchableHistory.hh"
#include "G4Track.hh"
#include "G4TransportationManager.hh"
#include "G4VEmModel.hh"
#include "G4VEmProcess.hh"
#include "Randomize.hh"

#include <chrono>
#include <cstdlib>
#include <fstream>
#include <string>
#include <vector>

namespace
{
std::string gEm = "livermore";

void SampleModel()
{
  auto* processes = G4Gamma::Definition()->GetProcessManager()->GetProcessList();
  G4VEmProcess* compton = nullptr;
  G4cout << "DOPPLER STUDY: gamma processes:";
  for (std::size_t i = 0; i < processes->size(); ++i) {
    G4cout << " " << (*processes)[i]->GetProcessName();
    if ((*processes)[i]->GetProcessName() == "compt") {
      compton = dynamic_cast<G4VEmProcess*>((*processes)[i]);
    }
  }
  G4cout << G4endl;
  if (compton == nullptr) {
    G4cout << "DOPPLER STUDY: no process 'compt' found" << G4endl;
    return;
  }

  const char* env = std::getenv("N_SAMPLES");
  const long nSamples = env != nullptr ? static_cast<long>(std::atof(env)) : 20000000L;

  const G4ThreeVector position(0., 0., 0.);
  const G4ThreeVector direction(0., 0., 1.);
  G4Navigator navigator;
  navigator.SetWorldVolume(G4TransportationManager::GetTransportationManager()
                             ->GetNavigatorForTracking()
                             ->GetWorldVolume());
  auto* volume = navigator.LocateGlobalPointAndSetup(position, &direction, false, false);
  G4TouchableHandle touchable = navigator.CreateTouchableHistory();
  const auto* couple = volume->GetLogicalVolume()->GetMaterialCutsCouple();

  const int nBins = 500;
  const double binWidth = 0.1 * keV;

  // The same spectra from the fastmc sampler with shell binding and Doppler broadening.
  FmcConfig::Instance().doppler = true;
  auto& physics = FmcGammaPhysics::Instance();
  physics.Build(FmcGammaPhysics::Source::Geant4);
  const int Z = couple->GetMaterial()->GetElement(0)->GetZasInt();
  std::ofstream outFastmc("compton_fastmc_doppler.csv");
  outFastmc << "# fastmc: Klein-Nishina x S(x), then shell binding and Doppler broadening\n"
            << "# deposit of one Compton scatter; n = scatters sampled\n"
            << "energy_MeV,model,n,bin_low_keV,bin_high_keV,count\n";

  std::ofstream out("compton_" + gEm + ".csv");
  out << "# em " << gEm << ", material " << couple->GetMaterial()->GetName() << "\n"
      << "# deposit = E - E' of the gamma in one Compton scatter; n = scatters sampled\n"
      << "energy_MeV,model,n,bin_low_keV,bin_high_keV,count\n";

  for (G4double energy : {0.2 * MeV, 1.0 * MeV, 2.6 * MeV}) {
    const G4String model =
      compton->SelectModelForMaterial(energy, couple->GetIndex())->GetName();
    std::vector<long> counts(nBins, 0);
    long nNoScatter = 0;

    const auto start = std::chrono::steady_clock::now();
    for (long i = 0; i < nSamples; ++i) {
      auto* particle = new G4DynamicParticle(G4Gamma::Definition(), direction, energy);
      auto* track = new G4Track(particle, 0., position);
      track->SetTouchableHandle(touchable);
      track->SetNextTouchableHandle(touchable);
      track->SetTrackStatus(fAlive);
      auto* step = new G4Step;
      step->InitializeStep(track);
      track->SetStep(step);

      // As in normal tracking: the interaction length call selects the material
      // and the model, then the interaction is sampled.
      G4ForceCondition condition = NotForced;
      compton->StartTracking(track);
      compton->PostStepGetPhysicalInteractionLength(*track, 0., &condition);
      auto* change = static_cast<G4ParticleChangeForGamma*>(compton->PostStepDoIt(*track, *step));

      const G4double deposit = energy - change->GetProposedKineticEnergy();
      if (deposit <= 0.) {
        ++nNoScatter;
      }
      else {
        const int bin = static_cast<int>(deposit / binWidth);
        if (bin < nBins) ++counts[bin];
      }
      for (G4int j = 0; j < change->GetNumberOfSecondaries(); ++j) delete change->GetSecondary(j);
      change->Clear();
      delete step;
      delete track;
    }
    const double seconds =
      std::chrono::duration<double>(std::chrono::steady_clock::now() - start).count();

    std::vector<long> countsFastmc(nBins, 0);
    for (long i = 0; i < nSamples; ++i) {
      const double t = physics.Compton(Z).SampleOneMinusCos(energy / MeV, 0., energy / MeV,
                                                            G4UniformRand(), G4UniformRand());
      const int bin = static_cast<int>(physics.Doppler()->Deposit(Z, energy, t) / binWidth);
      if (bin >= 0 && bin < nBins) ++countsFastmc[bin];
    }
    for (int bin = 0; bin < nBins; ++bin) {
      outFastmc << energy / MeV << ",fastmc-doppler," << nSamples << "," << bin * 0.1 << ","
                << (bin + 1) * 0.1 << "," << countsFastmc[bin] << "\n";
    }

    for (int bin = 0; bin < nBins; ++bin) {
      out << energy / MeV << "," << model << "," << nSamples << "," << bin * 0.1 << ","
          << (bin + 1) * 0.1 << "," << counts[bin] << "\n";
    }
    G4cout << "DOPPLER STUDY: " << gEm << " E = " << energy / MeV << " MeV, model " << model
           << ", " << nSamples << " scatters, " << nNoScatter << " without deposit, "
           << seconds / nSamples * 1e6 << " microseconds per scatter" << G4endl;
  }
}

class StudySteppingAction : public SteppingAction
{
  public:
    using SteppingAction::SteppingAction;
    void UserSteppingAction(const G4Step*) override
    {
      static G4ThreadLocal bool done = false;
      if (done) return;
      done = true;
      SampleModel();
    }
};

class StudyActionInitialization : public G4VUserActionInitialization
{
  public:
    void BuildForMaster() const override { SetUserAction(new RunAction); }
    void Build() const override
    {
      SetUserAction(new PrimaryGeneratorAction);
      auto* runAction = new RunAction;
      SetUserAction(runAction);
      auto* eventAction = new EventAction(runAction);
      SetUserAction(eventAction);
      SetUserAction(new StudySteppingAction(eventAction));
    }
};
}  // namespace

int main(int argc, char** argv)
{
  if (argc > 2) gEm = argv[2];
  return RunApplication(argc, argv, new StudyActionInitialization);
}
