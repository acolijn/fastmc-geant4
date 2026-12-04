#ifndef DETECTOR_ACTIONS_HH
#define DETECTOR_ACTIONS_HH

#include "fastmc/FmcAnalogScorer.hh"

#include "G4Accumulable.hh"
#include "G4UserEventAction.hh"
#include "G4UserRunAction.hh"
#include "G4UserSteppingAction.hh"
#include "G4VUserActionInitialization.hh"
#include "G4VUserPrimaryGeneratorAction.hh"
#include "globals.hh"

#include <memory>

class G4GeneralParticleSource;

/// Primaries from the general particle source, steered by /gps/ commands.
class PrimaryGeneratorAction : public G4VUserPrimaryGeneratorAction
{
  public:
    PrimaryGeneratorAction();
    ~PrimaryGeneratorAction() override;
    void GeneratePrimaries(G4Event* event) override;

  private:
    std::unique_ptr<G4GeneralParticleSource> fSource;
};

/// Run summary: energy deposited in the volume named "Target".
class RunAction : public G4UserRunAction
{
  public:
    RunAction();
    void BeginOfRunAction(const G4Run* run) override;
    void EndOfRunAction(const G4Run* run) override;
    void AddEvent(G4double edep);

  private:
    G4Accumulable<G4double> fEdepSum{0.};
    G4Accumulable<G4int> fEventsWithDeposit{0};
};

class EventAction : public G4UserEventAction
{
  public:
    explicit EventAction(RunAction* runAction) : fRunAction(runAction) {}
    void BeginOfEventAction(const G4Event*) override
    {
      fEdep = 0.;
      fAnalog = FmcAnalogScorer::IsActive();
      if (fAnalog) fScorer.BeginOfEvent();
    }
    void EndOfEventAction(const G4Event* event) override
    {
      fRunAction->AddEvent(fEdep);
      if (fAnalog) fScorer.EndOfEvent(event);
    }
    void AddEdep(G4double edep) { fEdep += edep; }
    /// Plain Geant4 reference mode of fastmc (/fastmc/analog/enable).
    void Score(const G4Step* step)
    {
      if (fAnalog) fScorer.Step(step);
    }

  private:
    RunAction* fRunAction;
    G4double fEdep = 0.;
    G4bool fAnalog = false;
    FmcAnalogScorer fScorer;
};

class SteppingAction : public G4UserSteppingAction
{
  public:
    explicit SteppingAction(EventAction* eventAction) : fEventAction(eventAction) {}
    void UserSteppingAction(const G4Step* step) override;

  private:
    EventAction* fEventAction;
};

class ActionInitialization : public G4VUserActionInitialization
{
  public:
    void BuildForMaster() const override;
    void Build() const override;
};

#endif
