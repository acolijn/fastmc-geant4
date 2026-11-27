#ifndef FASTMC_FMCPHYSICS_HH
#define FASTMC_FMCPHYSICS_HH

#include "G4VPhysicsConstructor.hh"

#include <memory>

class FmcMessenger;
class FmcOutputCloser;

/// The single entry point of the library for a user application:
///
///   physicsList->RegisterPhysics(new FmcPhysics());
///
/// It creates the /fastmc/ macro commands and attaches the fastmc process
/// (FmcProcess) to gammas; neutrons follow in step 7. It adds no particles and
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
    std::unique_ptr<FmcOutputCloser> fCloser;
};

#endif
