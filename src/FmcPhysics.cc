#include "fastmc/FmcPhysics.hh"

#include "fastmc/FmcMessenger.hh"

FmcPhysics::FmcPhysics() : G4VPhysicsConstructor("fastmc")
{
  fMessenger = std::make_unique<FmcMessenger>();
}

FmcPhysics::~FmcPhysics() = default;

void FmcPhysics::ConstructParticle() {}

void FmcPhysics::ConstructProcess() {}
