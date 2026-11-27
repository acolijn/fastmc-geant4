// Plain Geant4 reference for the kernel (study "large fiducial volume").
//
// Records the interactions of the primary gamma in plain Geant4 and writes the
// events that the kernel also makes: all interactions of the gamma in active
// volumes lie inside the fiducial volume. One event has n sites, n = number of
// interactions (Compton scatter, photoelectric absorption, pair production);
// the deposit of a site is the energy lost by the gamma there, as in the
// kernel. Rayleigh scatters are not counted as interactions.
//
// Fiducial volume, active volumes and file name are taken from the /fastmc/
// macro commands; /fastmc/enable must be false. Output in the CSV format of
// the kernel, with weight 1. Secondary particles are stopped at once: only the
// primary gamma is used. Single thread.
//
//   geant4_truth <macro> [em]

#include "Actions.hh"
#include "Application.hh"

#include "fastmc/FmcConfig.hh"
#include "fastmc/FmcFiducial.hh"
#include "fastmc/FmcRayTracer.hh"

#include "G4Event.hh"
#include "G4LogicalVolume.hh"
#include "G4Step.hh"
#include "G4SystemOfUnits.hh"
#include "G4Track.hh"
#include "G4TransportationManager.hh"
#include "G4VProcess.hh"

#include <fstream>
#include <memory>
#include <vector>

namespace
{
struct Site
{
  G4ThreeVector position;
  G4double deposit;
  G4String process;
};

class TruthEventAction : public EventAction
{
  public:
    using EventAction::EventAction;

    void BeginOfEventAction(const G4Event* event) override
    {
      EventAction::BeginOfEventAction(event);
      fSites.clear();
      fOutside = false;
    }

    void EndOfEventAction(const G4Event* event) override
    {
      EventAction::EndOfEventAction(event);
      if (fOutside || fSites.empty()) return;
      if (!fFile.is_open()) {
        fFile.open(FmcConfig::Instance().outputFile);
        fFile.precision(9);
        fFile << "event,nscatter,site,weight,p1,p2,p3,p4,e0_keV,x0_mm,y0_mm,z0_mm,x_mm,y_mm,z_mm,"
                 "edep_keV,process\n";
      }
      const auto* vertex = event->GetPrimaryVertex();
      const G4double energy = vertex->GetPrimary()->GetKineticEnergy();
      int index = 0;
      for (const auto& site : fSites) {
        fFile << event->GetEventID() << "," << fSites.size() << "," << index++ << ",1,1,1,1,1,"
              << energy / keV << "," << vertex->GetX0() / mm << "," << vertex->GetY0() / mm << ","
              << vertex->GetZ0() / mm << "," << site.position.x() / mm << ","
              << site.position.y() / mm << "," << site.position.z() / mm << ","
              << site.deposit / keV << "," << site.process << "\n";
      }
    }

    std::vector<Site> fSites;
    G4bool fOutside = false;  // an interaction in an active volume outside the fiducial volume

  private:
    std::ofstream fFile;
};

class TruthSteppingAction : public G4UserSteppingAction
{
  public:
    explicit TruthSteppingAction(TruthEventAction* eventAction) : fEventAction(eventAction) {}

    void UserSteppingAction(const G4Step* step) override
    {
      auto* track = step->GetTrack();
      if (track->GetTrackID() != 1) {
        track->SetTrackStatus(fStopAndKill);
        return;
      }
      const auto* process = step->GetPostStepPoint()->GetProcessDefinedStep();
      if (process == nullptr) return;
      const G4String& name = process->GetProcessName();
      if (name != "compt" && name != "phot" && name != "conv") return;

      if (!fFiducial) {
        const auto& config = FmcConfig::Instance();
        fFiducial = FmcFiducial::FromConfig(G4TransportationManager::GetTransportationManager()
                                              ->GetNavigatorForTracking()
                                              ->GetWorldVolume());
        fRules = {config.activeNames, config.activePatterns, config.activeMaterials};
      }
      const auto* volume = step->GetPreStepPoint()->GetPhysicalVolume()->GetLogicalVolume();
      if (!fRules.IsActive(volume)) return;

      const G4ThreeVector position = step->GetPostStepPoint()->GetPosition();
      if (!fFiducial->Contains(position)) {
        fEventAction->fOutside = true;
        track->SetTrackStatus(fStopAndKill);
        return;
      }
      const G4double deposit = step->GetPreStepPoint()->GetKineticEnergy()
                               - (name == "compt" ? step->GetPostStepPoint()->GetKineticEnergy() : 0.);
      fEventAction->fSites.push_back({position, deposit, name});
    }

  private:
    TruthEventAction* fEventAction;
    std::unique_ptr<FmcFiducial> fFiducial;
    FmcVolumeRules fRules;
};

class TruthActionInitialization : public G4VUserActionInitialization
{
  public:
    void BuildForMaster() const override { SetUserAction(new RunAction); }
    void Build() const override
    {
      SetUserAction(new PrimaryGeneratorAction);
      auto* runAction = new RunAction;
      SetUserAction(runAction);
      auto* eventAction = new TruthEventAction(runAction);
      SetUserAction(eventAction);
      SetUserAction(new TruthSteppingAction(eventAction));
    }
};
}  // namespace

int main(int argc, char** argv)
{
  return RunApplication(argc, argv, new TruthActionInitialization);
}
