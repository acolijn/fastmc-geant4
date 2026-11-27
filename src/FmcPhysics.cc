#include "fastmc/FmcPhysics.hh"

#include "fastmc/FmcMessenger.hh"
#include "fastmc/FmcProcess.hh"

#include "fastmc/FmcOutput.hh"

#include "G4Gamma.hh"
#include "G4StateManager.hh"
#include "G4VStateDependent.hh"
#include "G4ProcessManager.hh"

// Closes the output file when the application ends (state Quit), while the
// file libraries are still alive.
class FmcOutputCloser : public G4VStateDependent
{
  public:
    G4bool Notify(G4ApplicationState requestedState) override
    {
      if (requestedState == G4State_Quit) FmcOutput::Instance().Close();
      return true;
    }
};

FmcPhysics::FmcPhysics() : G4VPhysicsConstructor("fastmc")
{
  fMessenger = std::make_unique<FmcMessenger>();
  fCloser = std::make_unique<FmcOutputCloser>();
}

FmcPhysics::~FmcPhysics() = default;

void FmcPhysics::ConstructParticle() {}

void FmcPhysics::ConstructProcess()
{
  // One process object per thread. It is inactive unless /fastmc/enable is true.
  G4Gamma::Definition()->GetProcessManager()->AddDiscreteProcess(new FmcProcess);
}
