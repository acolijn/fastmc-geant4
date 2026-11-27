#include "fastmc/FmcProcess.hh"

#include "fastmc/FmcConfig.hh"
#include "fastmc/FmcFiducial.hh"
#include "fastmc/FmcGammaPhysics.hh"
#include "fastmc/FmcOutput.hh"
#include "fastmc/FmcRayTracer.hh"

#include "G4AutoLock.hh"
#include "G4Event.hh"
#include "G4EventManager.hh"
#include "G4Exception.hh"
#include "G4Gamma.hh"
#include "G4Track.hh"
#include "G4TransportationManager.hh"

#include <cfloat>

namespace
{
G4Mutex gBuildMutex = G4MUTEX_INITIALIZER;
}

FmcProcess::FmcProcess(const G4String& name) : G4VDiscreteProcess(name, fUserDefined) {}

FmcProcess::~FmcProcess() = default;

G4bool FmcProcess::IsApplicable(const G4ParticleDefinition& particle)
{
  return &particle == G4Gamma::Definition();
}

void FmcProcess::Initialise()
{
  const auto& config = FmcConfig::Instance();
  {
    // The physics tables are shared between threads and built once.
    G4AutoLock lock(&gBuildMutex);
    auto& physics = FmcGammaPhysics::Instance();
    if (!physics.IsBuilt()) {
      physics.Build(config.gammaXcom ? FmcGammaPhysics::Source::Xcom
                                     : FmcGammaPhysics::Source::Geant4);
    }
  }
  const auto* world = G4TransportationManager::GetTransportationManager()
                        ->GetNavigatorForTracking()
                        ->GetWorldVolume();
  fFiducial = FmcFiducial::FromConfig(world);
  if (!fFiducial) {
    G4Exception("FmcProcess::Initialise", "fastmc020", FatalException,
                "fastmc is enabled but no fiducial volume is defined. Use /fastmc/fv/...");
  }
  FmcVolumeRules rules{config.activeNames, config.activePatterns, config.activeMaterials};
  fTracer = std::make_unique<FmcRayTracer>(world, rules, fFiducial.get());
  fKernel = std::make_unique<FmcKernel>(*fTracer, FmcGammaPhysics::Instance());
}

void FmcProcess::StartTracking(G4Track* track)
{
  G4VDiscreteProcess::StartTracking(track);
  // Step 3: the kernel is called for primaries only.
  fPending = FmcConfig::Instance().enabled && track->GetParentID() == 0;
}

G4double FmcProcess::PostStepGetPhysicalInteractionLength(const G4Track&, G4double,
                                                          G4ForceCondition* condition)
{
  if (fPending) {
    // Act before the track moves: a step of zero length with this process only.
    *condition = ExclusivelyForced;
    return 0.;
  }
  *condition = NotForced;
  return DBL_MAX;
}

G4double FmcProcess::GetMeanFreePath(const G4Track&, G4double, G4ForceCondition*)
{
  return DBL_MAX;
}

G4VParticleChange* FmcProcess::PostStepDoIt(const G4Track& track, const G4Step&)
{
  aParticleChange.Initialize(track);
  if (!fPending) return &aParticleChange;
  fPending = false;
  if (!fKernel) Initialise();

  const auto& config = FmcConfig::Instance();
  const G4double energy = track.GetKineticEnergy();
  const G4ThreeVector position = track.GetPosition();
  const auto* event = G4EventManager::GetEventManager()->GetConstCurrentEvent();
  const int eventId = event != nullptr ? event->GetEventID() : -1;
  auto& output = FmcOutput::Instance();

  // One weighted event per requested number of interactions. The classes are
  // independent estimates that add up.
  output.CountPrimary("kernel");
  fKernel->SetWindow(config.windowMin, config.windowMax);
  for (int nScatter : config.nScatter) {
    const bool made = fKernel->RunGamma(energy, position, track.GetMomentumDirection(),
                                        track.GetWeight(), nScatter, fEvent);
    output.Count(made);
    if (made) {
      FmcRecord record;
      record.primary = eventId;
      record.nScatter = nScatter;
      record.energy = energy;
      record.origin = position;
      record.volume0 = track.GetVolume()->GetName();
      record.material0 = track.GetMaterial()->GetName();
      record.event = &fEvent;
      output.Write(record);
    }
  }

  // Pure kernel mode: the Geant4 track is not followed.
  aParticleChange.ProposeTrackStatus(fStopAndKill);
  return &aParticleChange;
}
