#ifndef FASTMC_FMCPHYSICS_HH
#define FASTMC_FMCPHYSICS_HH

#include "G4VPhysicsConstructor.hh"

#include <memory>

class FmcMessenger;

/// The single entry point of the library for a user application:
///
///   physicsList->RegisterPhysics(new FmcPhysics());
///
/// It creates the /fastmc/ macro commands and attaches the fastmc process
/// (FmcProcess) to every particle; it acts on gammas, neutrons, electrons and
/// positrons and only notes the start of an event for the others. It adds no particles and
/// changes no physics: with /fastmc/enable false the process does nothing.
class FmcPhysics : public G4VPhysicsConstructor
{
  public:
    FmcPhysics();
    ~FmcPhysics() override;

    void ConstructParticle() override;
    void ConstructProcess() override;

  private:
    std::unique_ptr<FmcMessenger> fMessenger;
};

#endif
