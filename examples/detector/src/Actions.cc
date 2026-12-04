#include "Actions.hh"

#include "G4AccumulableManager.hh"
#include "G4Event.hh"
#include "G4GeneralParticleSource.hh"
#include "G4LogicalVolume.hh"
#include "G4Run.hh"
#include "G4Step.hh"
#include "G4SystemOfUnits.hh"
#include "G4VPhysicalVolume.hh"

#include <iomanip>

// --- primaries ---------------------------------------------------------------

PrimaryGeneratorAction::PrimaryGeneratorAction()
{
  fSource = std::make_unique<G4GeneralParticleSource>();
}

PrimaryGeneratorAction::~PrimaryGeneratorAction() = default;

void PrimaryGeneratorAction::GeneratePrimaries(G4Event* event)
{
  fSource->GeneratePrimaryVertex(event);
}

// --- run ---------------------------------------------------------------------

RunAction::RunAction()
{
  auto* manager = G4AccumulableManager::Instance();
  manager->Register(fEdepSum);
  manager->Register(fEventsWithDeposit);
}

void RunAction::BeginOfRunAction(const G4Run*)
{
  G4AccumulableManager::Instance()->Reset();
}

void RunAction::EndOfRunAction(const G4Run* run)
{
  G4AccumulableManager::Instance()->Merge();
  if (!IsMaster()) return;

  const G4int nEvents = run->GetNumberOfEvent();
  if (nEvents == 0) return;

  G4cout << "\n--- run summary ---------------------------------------------\n"
         << " events                         : " << nEvents << "\n"
         << " events with deposit in target  : " << fEventsWithDeposit.GetValue() << "\n"
         << std::setprecision(12)
         << " summed deposit in target       : " << fEdepSum.GetValue() / keV << " keV\n"
         << std::setprecision(6)
         << " mean deposit per event        : " << fEdepSum.GetValue() / nEvents / keV << " keV\n"
         << "--------------------------------------------------------------\n"
         << G4endl;
}

void RunAction::AddEvent(G4double edep)
{
  fEdepSum += edep;
  if (edep > 0.) fEventsWithDeposit += 1;
}

// --- stepping ----------------------------------------------------------------

void SteppingAction::UserSteppingAction(const G4Step* step)
{
  fEventAction->Score(step);
  const G4double edep = step->GetTotalEnergyDeposit();
  if (edep <= 0.) return;
  const auto* volume = step->GetPreStepPoint()->GetTouchableHandle()->GetVolume();
  if (volume != nullptr && volume->GetLogicalVolume()->GetName() == "Target") {
    fEventAction->AddEdep(edep);
  }
}

// --- initialisation ----------------------------------------------------------

void ActionInitialization::BuildForMaster() const
{
  SetUserAction(new RunAction);
}

void ActionInitialization::Build() const
{
  SetUserAction(new PrimaryGeneratorAction);
  auto* runAction = new RunAction;
  SetUserAction(runAction);
  auto* eventAction = new EventAction(runAction);
  SetUserAction(eventAction);
  SetUserAction(new SteppingAction(eventAction));
}
