#include "fastmc/FmcPhysics.hh"

#include "fastmc/FmcMessenger.hh"
#include "fastmc/FmcProcess.hh"

#include "G4Gamma.hh"
#include "G4ProcessManager.hh"

FmcPhysics::FmcPhysics() : G4VPhysicsConstructor("fastmc")
{
  fMessenger = std::make_unique<FmcMessenger>();
}

FmcPhysics::~FmcPhysics() = default;

void FmcPhysics::ConstructParticle() {}

void FmcPhysics::ConstructProcess()
{
  // One process object per thread. It is inactive unless /fastmc/enable is true.
  G4Gamma::Definition()->GetProcessManager()->AddDiscreteProcess(new FmcProcess);
}
