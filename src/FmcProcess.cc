#include "fastmc/FmcProcess.hh"

#include "fastmc/FmcConfig.hh"
#include "fastmc/FmcFiducial.hh"
#include "fastmc/FmcGammaPhysics.hh"
#include "fastmc/FmcRayTracer.hh"

#include "G4AutoLock.hh"
#include "G4DynamicParticle.hh"
#include "G4Electron.hh"
#include "G4Event.hh"
#include "G4EventManager.hh"
#include "G4Exception.hh"
#include "G4Gamma.hh"
#include "G4Positron.hh"
#include "G4PhysicalConstants.hh"
#include "G4Step.hh"
#include "G4SystemOfUnits.hh"
#include "G4Threading.hh"
#include "G4Track.hh"
#include "G4TransportationManager.hh"
#include "G4VProcess.hh"

#include <cfloat>

namespace
{
G4Mutex gBuildMutex = G4MUTEX_INITIALIZER;

G4int CurrentEventId()
{
  const auto* event = G4EventManager::GetEventManager()->GetConstCurrentEvent();
  return event != nullptr ? event->GetEventID() : -1;
}
}  // namespace

FmcProcess::FmcProcess(const G4String& name) : G4VRestDiscreteProcess(name, fUserDefined) {}

FmcProcess::~FmcProcess() = default;

G4bool FmcProcess::IsApplicable(const G4ParticleDefinition& particle)
{
  return &particle == G4Gamma::Definition() || &particle == G4Electron::Definition()
         || &particle == G4Positron::Definition();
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
  G4VRestDiscreteProcess::StartTracking(track);
  fRole = Role::None;
  fAtStart = false;
  fDeferredEvent = -1;
  if (!FmcConfig::Instance().enabled) return;

  const auto* info = dynamic_cast<const FmcTrackInfo*>(track->GetUserInformation());
  if (info != nullptr && info->deferredEvent >= 0) {
    // A particle followed for the kernel: collect its deposits, never start the kernel on it.
    fRole = Role::Collected;
    fDeferredEvent = info->deferredEvent;
  }
  else if (track->GetDefinition() == G4Gamma::Definition()) {
    // A walker: the primary, or a gamma made by a walker in a passive material.
    fRole = Role::Walker;
    fAtStart = true;
  }
  else if (info != nullptr && info->hasOrigin && FmcConfig::Instance().passiveScatters
           && FmcConfig::Instance().passiveSecondaries) {
    fRole = Role::Carrier;
  }
}

G4double FmcProcess::PostStepGetPhysicalInteractionLength(const G4Track&, G4double,
                                                          G4ForceCondition* condition)
{
  if (fRole == Role::Walker && fAtStart) {
    // Act before the track moves: a step of zero length with this process only.
    *condition = ExclusivelyForced;
    return 0.;
  }
  // Called after every step, also when another process has stopped the track.
  *condition = fRole == Role::None ? NotForced : StronglyForced;
  return DBL_MAX;
}

G4double FmcProcess::GetMeanFreePath(const G4Track&, G4double, G4ForceCondition*)
{
  return DBL_MAX;
}

G4double FmcProcess::GetMeanLifeTime(const G4Track&, G4ForceCondition*)
{
  return DBL_MAX;
}

G4double FmcProcess::AtRestGetPhysicalInteractionLength(const G4Track&,
                                                        G4ForceCondition* condition)
{
  // Never the process that acts at rest, but called after it for the tracks fastmc follows.
  *condition = (fRole == Role::Collected || fRole == Role::Carrier) ? Forced : NotForced;
  return DBL_MAX;
}

G4VParticleChange* FmcProcess::AtRestDoIt(const G4Track& track, const G4Step& step)
{
  aParticleChange.Initialize(track);
  if (fRole == Role::Collected) {
    Collect(track, step);
  }
  else if (fRole == Role::Carrier) {
    const auto* info = dynamic_cast<const FmcTrackInfo*>(track.GetUserInformation());
    if (info != nullptr && !InActiveVolume(track.GetVolume())) InheritHistory(step, *info);
  }
  return &aParticleChange;
}

G4VParticleChange* FmcProcess::PostStepDoIt(const G4Track& track, const G4Step& step)
{
  aParticleChange.Initialize(track);
  if (fRole == Role::None) return &aParticleChange;
  if (!fKernel) Initialise();

  if (fRole == Role::Collected) {
    Collect(track, step);
    return &aParticleChange;
  }

  const auto& config = FmcConfig::Instance();
  auto* info = dynamic_cast<FmcTrackInfo*>(track.GetUserInformation());

  if (fRole == Role::Carrier) {
    // Gammas made by this electron or positron in a passive material
    // (bremsstrahlung, annihilation) are walkers.
    if (!InActiveVolume(step.GetPreStepPoint()->GetPhysicalVolume())) InheritHistory(step, *info);
    return &aParticleChange;
  }

  // --- walker ---------------------------------------------------------------
  fNewTracks.clear();

  if (fAtStart) {
    fAtStart = false;
    if (track.GetParentID() == 0) {
      // A new primary: the events of the previous one are complete.
      FmcOutput::Instance().FlushThread(G4Threading::G4GetThreadId());
      FmcOutput::Instance().CountPrimary("kernel");
      if (info == nullptr) {
        auto* created = new FmcTrackInfo;
        created->origin = track.GetPosition();
        created->originEnergy = track.GetKineticEnergy();
        created->originVolume = track.GetVolume()->GetName();
        created->originMaterial = track.GetMaterial()->GetName();
        created->originParticle = track.GetDefinition()->GetParticleName();
        created->hasOrigin = true;
        const_cast<G4Track&>(track).SetUserInformation(created);
        info = created;
      }
    }
    if (info == nullptr || !info->hasOrigin) {
      // A gamma that does not descend from a walker of fastmc: not followed.
      fRole = Role::None;
      return &aParticleChange;
    }
    RunKernel(track, info);
    if (!config.passiveScatters || InActiveVolume(track.GetVolume())) {
      // Pure kernel mode, or a start inside an active volume: the walker is not followed.
      aParticleChange.ProposeTrackStatus(fStopAndKill);
      fRole = Role::None;
    }
  }
  else {
    // After a real step of the walker.
    const auto* post = step.GetPostStepPoint();
    const auto* physical = post->GetPhysicalVolume();
    const bool alive = track.GetTrackStatus() == fAlive;
    const auto* process = post->GetProcessDefinedStep();
    const bool boundary = post->GetStepStatus() == fGeomBoundary || process == nullptr
                          || process->GetProcessType() == fTransportation;

    if (boundary) {
      // The walker lives in passive materials only. Everything it can do in an
      // active volume is already in the kernel events made before.
      if (alive && InActiveVolume(physical)) {
        aParticleChange.ProposeTrackStatus(fStopAndKill);
        fRole = Role::None;
      }
    }
    else if (InActiveVolume(step.GetPreStepPoint()->GetPhysicalVolume())) {
      // An interaction inside an active volume: not a walker any more.
      aParticleChange.ProposeTrackStatus(fStopAndKill);
      fRole = Role::None;
    }
    else if (alive && track.GetDefinition() == G4Gamma::Definition()
             && post->GetKineticEnergy() == step.GetPreStepPoint()->GetKineticEnergy()) {
      // Rayleigh scattering: the photon keeps its energy. It is not a start
      // point for the kernel. The kernel event made before already counts the
      // photons that arrive without a Compton scatter, absorption or pair
      // production, whether or not they changed direction on the way (with
      // /fastmc/gamma/rayleigh the kernel follows these changes itself).
    }
    else {
      // A real interaction in a passive material.
      FmcPathStep scatter;
      scatter.position = post->GetPosition();
      const auto* pre = step.GetPreStepPoint();
      scatter.volume = pre->GetPhysicalVolume()->GetName();
      scatter.material = pre->GetMaterial()->GetName();
      scatter.process = process->GetProcessName();
      scatter.particle = track.GetDefinition()->GetParticleName();
      scatter.energyIn = pre->GetKineticEnergy();
      scatter.energyOut = alive ? post->GetKineticEnergy() : 0.;
      info->path.push_back(scatter);

      // Particles made in this interaction carry the history: gammas
      // (fluorescence) are walkers, electrons and positrons can make walkers.
      if (config.passiveSecondaries) InheritHistory(step, *info);
      if (alive) RunKernel(track, info);
    }
  }

  // Electrons and positrons handed over by the kernel.
  if (!fNewTracks.empty()) {
    aParticleChange.SetSecondaryWeightByProcess(true);
    aParticleChange.SetNumberOfSecondaries(static_cast<G4int>(fNewTracks.size()));
    for (auto* secondary : fNewTracks) aParticleChange.AddSecondary(secondary);
    fNewTracks.clear();
  }
  return &aParticleChange;
}

void FmcProcess::RunKernel(const G4Track& track, const FmcTrackInfo* info)
{
  const auto& config = FmcConfig::Instance();
  const G4double energy = track.GetKineticEnergy();
  const G4ThreeVector position = track.GetPosition();
  auto& output = FmcOutput::Instance();

  fKernel->SetRayleigh(config.rayleigh);
  // With electron tracking the deposit can only go down: sample above the window too.
  fKernel->SetWindow(config.windowMin, config.trackElectrons
                                         ? config.windowMax + config.windowMargin
                                         : config.windowMax);

  // One weighted event per requested number of interactions. The classes are
  // independent estimates that add up.
  for (int nScatter : config.nScatter) {
    const bool made = fKernel->RunGamma(energy, position, track.GetMomentumDirection(),
                                        track.GetWeight(), nScatter, fEvent);
    output.Count(made);
    if (!made) continue;

    FmcRecord record;
    record.primary = CurrentEventId();
    record.nScatter = nScatter;
    record.particle = info->originParticle;
    record.energy = info->originEnergy;
    record.origin = info->origin;
    record.volume0 = info->originVolume;
    record.material0 = info->originMaterial;
    record.event = &fEvent;
    record.path = &info->path;
    record.depositKernel = fEvent.Deposit();

    // Which sites have a particle for Geant4?
    std::vector<FmcSite> local;
    std::vector<const FmcSite*> handed;
    if (config.trackElectrons) {
      for (const auto& site : fEvent.sites) {
        const bool pair = site.process == FmcSite::Process::Pair;
        if (pair || site.electronEnergy > config.electronThreshold) {
          handed.push_back(&site);
          FmcSite rest = site;
          rest.deposit = site.deposit - site.electronEnergy - site.positronEnergy
                         - (pair ? 2. * electron_mass_c2 : 0.);
          if (rest.deposit > 1. * eV) local.push_back(rest);
        }
        else {
          local.push_back(site);
        }
      }
    }
    if (handed.empty()) {
      output.Write(record);
      continue;
    }

    // The event is completed by Geant4: its electrons and positrons become real tracks.
    std::vector<FmcPathStep> pathCopy = info->path;
    record.path = nullptr;  // the stored copy must not point into this track
    const long handle = output.Defer(record, local, G4Threading::G4GetThreadId());
    output.SetDeferredPath(handle, pathCopy);
    auto add = [&](const G4ParticleDefinition* definition, const G4ThreeVector& direction,
                   double kinetic, const G4ThreeVector& where) {
      auto* particle = new G4DynamicParticle(definition, direction, kinetic);
      auto* secondary = new G4Track(particle, track.GetGlobalTime(), where);
      secondary->SetWeight(fEvent.weight);
      auto* tag = new FmcTrackInfo;
      tag->deferredEvent = handle;
      secondary->SetUserInformation(tag);
      fNewTracks.push_back(secondary);
    };
    for (const auto* site : handed) {
      if (site->electronEnergy > 0.) {
        add(G4Electron::Definition(), site->electronDirection, site->electronEnergy,
            site->position);
      }
      if (site->process == FmcSite::Process::Pair) {
        add(G4Positron::Definition(), site->positronDirection, site->positronEnergy,
            site->position);
      }
    }
  }
}

bool FmcProcess::InActiveVolume(const G4VPhysicalVolume* physical) const
{
  return physical != nullptr
         && fTracer->Classify(physical->GetLogicalVolume()) == FmcVolumeClass::Active;
}

void FmcProcess::InheritHistory(const G4Step& step, const FmcTrackInfo& info) const
{
  const auto* secondaries = step.GetSecondaryInCurrentStep();
  if (secondaries == nullptr) return;
  for (const auto* secondary : *secondaries) {
    if (secondary->GetUserInformation() != nullptr) continue;
    const_cast<G4Track*>(secondary)->SetUserInformation(new FmcTrackInfo(info));
  }
}

void FmcProcess::Collect(const G4Track& track, const G4Step& step)
{
  TagSecondaries(step, fDeferredEvent);
  const double deposit = step.GetTotalEnergyDeposit();
  if (deposit <= 0.) return;
  const auto* physical = step.GetPreStepPoint()->GetPhysicalVolume();
  if (!InActiveVolume(physical)) return;  // energy in a passive material is not seen
  const G4ThreeVector position =
    track.GetDefinition()->GetPDGCharge() != 0.
      ? 0.5 * (step.GetPreStepPoint()->GetPosition() + step.GetPostStepPoint()->GetPosition())
      : step.GetPostStepPoint()->GetPosition();
  // Energy in an active volume outside the fiducial volume vetoes the event.
  FmcOutput::Instance().AddDeposit(fDeferredEvent, position, deposit,
                                   !fFiducial->Contains(position));
}

void FmcProcess::TagSecondaries(const G4Step& step, long deferredEvent) const
{
  const auto* secondaries = step.GetSecondaryInCurrentStep();
  if (secondaries == nullptr) return;
  for (const auto* secondary : *secondaries) {
    if (secondary->GetUserInformation() != nullptr) continue;
    auto* tag = new FmcTrackInfo;
    tag->deferredEvent = deferredEvent;
    const_cast<G4Track*>(secondary)->SetUserInformation(tag);
  }
}
