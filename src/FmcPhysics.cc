#include "fastmc/FmcPhysics.hh"

#include "fastmc/FmcMessenger.hh"
#include "fastmc/FmcProcess.hh"

#include "fastmc/FmcOutput.hh"

#include "G4Electron.hh"
#include "G4Gamma.hh"
#include "G4Positron.hh"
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
  FmcVWriter::InitialiseLibraries();
  // Registers itself with the G4StateManager, which also deletes it.
  new FmcOutputCloser;
}

FmcPhysics::~FmcPhysics() = default;

void FmcPhysics::ConstructParticle() {}

void FmcPhysics::ConstructProcess()
{
  // One process object per thread and particle. It is inactive unless
  // /fastmc/enable is true. It is placed last, so that it sees the complete
  // step of every other process. It acts on gammas, neutrons, electrons and
  // positrons; on the other particles it only notes the start of a new event.
  auto* iterator = GetParticleIterator();
  iterator->reset();
  while ((*iterator)()) {
    auto* particle = iterator->value();
    auto* manager = particle->GetProcessManager();
    if (manager == nullptr || particle->IsShortLived()) continue;
    auto* process = new FmcProcess;
    manager->AddProcess(process, ordDefault, ordInActive, ordDefault);
    manager->SetProcessOrderingToLast(process, idxAtRest);
    manager->SetProcessOrderingToLast(process, idxPostStep);
  }
}
