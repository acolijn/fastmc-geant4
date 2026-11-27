#ifndef FASTMC_FMCPHYSICS_HH
#define FASTMC_FMCPHYSICS_HH

#include "G4VPhysicsConstructor.hh"

#include <memory>

class FmcMessenger;

/// The single entry point of the library for a user application:
///
///   physicsList->RegisterPhysics(new FmcPhysics());
///
/// It creates the /fastmc/ macro commands. From implementation step 6 on it
/// also attaches the fastmc process to gammas and neutrons. It adds no
/// particles and changes no physics.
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
