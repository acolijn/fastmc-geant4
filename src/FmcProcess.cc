#include "fastmc/FmcProcess.hh"

#include "fastmc/FmcConfig.hh"
#include "fastmc/FmcFiducial.hh"
#include "fastmc/FmcGammaPhysics.hh"
#include "fastmc/FmcNeutronPhysics.hh"
#include "fastmc/FmcRayTracer.hh"

#include "G4AutoLock.hh"
#include "G4DynamicParticle.hh"
#include "G4Electron.hh"
#include "G4Event.hh"
#include "G4EventManager.hh"
#include "G4Exception.hh"
#include "G4Gamma.hh"
#include "G4Neutron.hh"
#include "G4Positron.hh"
#include "G4PrimaryParticle.hh"
#include "G4PrimaryVertex.hh"
#include "G4Run.hh"
#include "G4RunManager.hh"
#include "G4PhysicalConstants.hh"
#include "G4Step.hh"
#include "G4SystemOfUnits.hh"
#include "G4Threading.hh"
#include "G4Track.hh"
#include "Randomize.hh"
#include "G4TransportationManager.hh"
#include "G4VProcess.hh"

#include <cfloat>
#include <chrono>
#include <climits>

namespace
{
G4Mutex gBuildMutex = G4MUTEX_INITIALIZER;

G4int CurrentRunId()
{
  const auto* run = G4RunManager::GetRunManager()->GetCurrentRun();
  return run != nullptr ? run->GetRunID() : -1;
}

// Companions for the event of this thread: set at the start of every event.
G4ThreadLocal G4bool gCompanions = false;

G4bool EventHasPrimaryNeutron()
{
  const auto* event = G4EventManager::GetEventManager()->GetConstCurrentEvent();
  if (event == nullptr) return false;
  for (G4int i = 0; i < event->GetNumberOfPrimaryVertex(); ++i) {
    for (const auto* primary = event->GetPrimaryVertex(i)->GetPrimary(); primary != nullptr;
         primary = primary->GetNext()) {
      if (primary->GetParticleDefinition() == G4Neutron::Definition()) return true;
    }
  }
  return false;
}

G4int CurrentEventId()
{
  const auto* event = G4EventManager::GetEventManager()->GetConstCurrentEvent();
  return event != nullptr ? event->GetEventID() : -1;
}
}  // namespace

FmcProcess::FmcProcess(const G4String& name) : G4VRestDiscreteProcess(name, fUserDefined) {}

FmcProcess::~FmcProcess() = default;

G4bool FmcProcess::IsApplicable(const G4ParticleDefinition&)
{
  return true;
}

void FmcProcess::Initialise()
{
  const auto& config = FmcConfig::Instance();
  fRunId = CurrentRunId();
  FmcOutput::Instance().BuildPhysicsTables(fRunId);
  {
    // The physics tables are shared between threads and built once per run,
    // so that settings changed between two runs take effect. Every thread
    // comes here before its first kernel call of a run.
    G4AutoLock lock(&gBuildMutex);
    auto& physics = FmcGammaPhysics::Instance();
    if (!physics.IsBuilt() || physics.BuiltForRun() != fRunId) {
      physics.Build(config.gammaXcom ? FmcGammaPhysics::Source::Xcom
                                     : FmcGammaPhysics::Source::Geant4);
      physics.SetBuiltForRun(fRunId);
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

  // A new event in this thread: the events of the previous one are complete.
  // Counted here, for every kind of primary, so that rates are per event.
  static G4ThreadLocal G4int lastRun = -1;
  static G4ThreadLocal G4int lastEvent = -1;
  const G4int run = CurrentRunId();
  const G4int event = CurrentEventId();
  if (run != lastRun || event != lastEvent) {
    lastRun = run;
    lastEvent = event;
    FmcOutput::Instance().FlushThread(G4Threading::G4GetThreadId());
    FmcOutput::Instance().CountPrimary("kernel");
    const auto& setting = FmcConfig::Instance().companions;
    gCompanions = setting == "true" || (setting == "auto" && EventHasPrimaryNeutron());
  }

  const auto* definition = track->GetDefinition();
  const auto* info = dynamic_cast<const FmcTrackInfo*>(track->GetUserInformation());
  const bool companions = gCompanions;
  if (info != nullptr && info->probe) {
    fRole = Role::Probe;
  }
  else if (info != nullptr && info->ignored) {
    fRole = Role::Ignored;
  }
  else if (info != nullptr && info->deferredEvent >= 0) {
    // A particle followed for the kernel: collect its deposits, never start the kernel on it.
    fRole = Role::Collected;
    fDeferredEvent = info->deferredEvent;
  }
  else if (definition == G4Gamma::Definition() || definition == G4Neutron::Definition()) {
    // A walker: the primary, or a gamma made by a walker in a passive material.
    fRole = Role::Walker;
    fAtStart = true;
  }
  else if ((definition == G4Electron::Definition() || definition == G4Positron::Definition())
           && info != nullptr && info->hasOrigin && FmcConfig::Instance().passiveScatters
           && FmcConfig::Instance().passiveSecondaries) {
    fRole = Role::Carrier;
  }
  else if (companions && info == nullptr && track->GetUserInformation() == nullptr) {
    // Any other particle of the event (the beta of a decay, an alpha, a
    // nucleus): what it deposits in an active volume is seen with the event.
    fRole = Role::Probe;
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
  *condition = (fRole == Role::None || fRole == Role::Walker) ? NotForced : Forced;
  return DBL_MAX;
}

G4VParticleChange* FmcProcess::AtRestDoIt(const G4Track& track, const G4Step& step)
{
  aParticleChange.Initialize(track);
  if (fRole == Role::Collected) {
    Collect(track, step);
  }
  else if (fRole == Role::Carrier || fRole == Role::Ignored || fRole == Role::Probe) {
    if (!fKernel || fRunId != CurrentRunId()) Initialise();
    const auto* info = dynamic_cast<const FmcTrackInfo*>(track.GetUserInformation());
    RecordCompanion(track, step, info);
    if (fRole == Role::Carrier && info != nullptr && !InActiveVolume(track.GetVolume())) {
      InheritHistory(step, *info);
    }
    else if (info != nullptr) {
      TagIgnored(step, info);
    }
  }
  return &aParticleChange;
}

G4VParticleChange* FmcProcess::PostStepDoIt(const G4Track& track, const G4Step& step)
{
  aParticleChange.Initialize(track);
  if (fRole == Role::None) return &aParticleChange;
  if (!fKernel || fRunId != CurrentRunId()) Initialise();

  if (fRole == Role::Collected) {
    Collect(track, step);
    return &aParticleChange;
  }
  if (fRole == Role::Ignored || fRole == Role::Probe) {
    const auto* tag = dynamic_cast<const FmcTrackInfo*>(track.GetUserInformation());
    RecordCompanion(track, step, tag);
    // A particle of the event without a mark (role Probe, no information)
    // leaves its secondaries unmarked: its gammas start the kernel themselves.
    if (tag != nullptr) TagIgnored(step, tag);
    return &aParticleChange;
  }

  const auto& config = FmcConfig::Instance();
  auto* info = dynamic_cast<FmcTrackInfo*>(track.GetUserInformation());

  if (fRole == Role::Carrier) {
    // Gammas made by this electron or positron in a passive material
    // (bremsstrahlung, annihilation) are walkers.
    // In an active volume the walker it comes from has no events any more:
    // what this particle makes there is not followed.
    RecordCompanion(track, step, info);
    if (!InActiveVolume(step.GetPreStepPoint()->GetPhysicalVolume())) {
      InheritHistory(step, *info);
    }
    else {
      TagIgnored(step, info);
    }
    return &aParticleChange;
  }

  // --- walker ---------------------------------------------------------------
  fNewTracks.clear();

  if (fAtStart) {
    fAtStart = false;
    // The step forced before the track moves has no length. Geant4 gives an
    // exclusively forced step the largest number as length; the next step of
    // other processes (the decay of the neutron) would subtract it.
    aParticleChange.ProposeTrueStepLength(0.);
    const_cast<G4Track&>(track).SetStepLength(0.);
    if (info == nullptr) {
      // A gamma that does not come from a walker: a primary, or a gamma made
      // by any other particle of the event. It starts its own history here.
      if (track.GetUserInformation() != nullptr) {
        // The application has its own information on this track: not followed.
        fRole = Role::None;
        return &aParticleChange;
      }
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
    if (!info->hasOrigin) {
      fRole = Role::None;
      return &aParticleChange;
    }
    static G4ThreadLocal long nextWalker = 0;
    info->walker = nextWalker++;
    info->ownScatters = 0;
    RunKernel(track, info);
    if (!config.passiveScatters) {
      // Pure kernel mode: the walker is not followed.
      EndWalker(track, info);
    }
  }
  else {
    // After a real step of the walker.
    const auto* post = step.GetPostStepPoint();
    const bool alive = track.GetTrackStatus() == fAlive;
    const auto* process = post->GetProcessDefinedStep();
    const bool boundary = post->GetStepStatus() == fGeomBoundary || process == nullptr
                          || process->GetProcessType() == fTransportation;

    if (boundary) {
      // The walker goes on, whatever volume it enters. It may cross an active
      // volume without an interaction (a xenon skin, the corner of the
      // target) and scatter in a passive material behind it: that scatter is a
      // start point like any other. The kernel event made at the last start
      // point holds the case that it interacts in the fiducial volume on this
      // flight; the walker going on is the case that it does not.
    }
    else if (alive && track.GetDefinition() == G4Gamma::Definition()
             && post->GetKineticEnergy() == step.GetPreStepPoint()->GetKineticEnergy()) {
      // Rayleigh scattering: the photon keeps its energy. It is not a start
      // point for the kernel. The kernel event made before already counts the
      // photons that arrive without a Compton scatter, absorption or pair
      // production, whether or not they changed direction on the way (with
      // /fastmc/gamma/rayleigh the kernel follows these changes itself).
    }
    else if (InActiveVolume(step.GetPreStepPoint()->GetPhysicalVolume())) {
      // An interaction inside an active volume ends the walker: outside the
      // fiducial volume it is a veto, inside it is what the kernel events
      // made before stand for. What it made there is not followed (with
      // /fastmc/companions it is, as a deposit of this particle).
      RecordCompanion(track, step, info);
      TagIgnored(step, info, true);
      EndWalker(track, info);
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
      ++info->ownScatters;

      // Particles made in this interaction carry the history: gammas
      // (fluorescence) are walkers, electrons and positrons can make walkers.
      // A neutron made by a neutron walker (inelastic scattering) is the walker
      // going on: it always carries the history.
      const bool neutron = track.GetDefinition() == G4Neutron::Definition();
      if (config.passiveSecondaries) {
        InheritHistory(step, *info);
      }
      else {
        if (neutron) InheritHistory(step, *info, G4Neutron::Definition());
        TagIgnored(step, info);
      }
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

  const bool neutron = track.GetDefinition() == G4Neutron::Definition();
  if (neutron) {
    // Too slow to make a recoil of interest: Geant4 follows it, no kernel event.
    if (energy < config.neutronMinEnergy) return;
    if (!fNeutronPhysics) fNeutronPhysics = std::make_unique<FmcNeutronPhysics>();
    fKernel->SetNeutronPhysics(fNeutronPhysics.get());
    fKernel->SetNeutronOptions(config.neutronSecondaries, config.neutronForceElastic);
  }
  fKernel->SetFollowOut(config.followOut == "all" || (neutron && config.followOut == "neutron"));
  fKernel->SetRayleigh(config.rayleigh);
  fKernel->SetRayleighCut(config.rayleighCut);
  // With electron tracking the deposit can only go down: sample above the window too.
  fKernel->SetWindow(config.windowMin, config.trackElectrons
                                         ? config.windowMax + config.windowMargin
                                         : config.windowMax);

  // Time in the kernel and path statistics (step 0 of the Rayleigh speed-up).
  struct Clock
  {
    FmcKernel& kernel;
    std::chrono::steady_clock::time_point start = std::chrono::steady_clock::now();
    ~Clock()
    {
      FmcOutput::Instance().AddTraceStats(
        kernel.TakeTraceStats(),
        std::chrono::duration<double>(std::chrono::steady_clock::now() - start).count());
    }
  } clock{*fKernel};

  // The first ray is traced once and shared by the runs below (with Rayleigh
  // scattering it is a drawn path: the numbers of interactions then share it).
  // Russian roulette (option): if no event of this start point can weigh more
  // than the threshold, the kernel runs with probability q and its events carry 1/q.
  fKernel->ResetStartPoint();
  const double p1 = fKernel->PrepareFirstRay(neutron, energy, position, track.GetMomentumDirection());
  if (config.roulette) {
    const double bound = track.GetWeight() * p1;
    if (bound < config.rouletteThreshold) {
      if (G4UniformRand() >= config.rouletteSurvival) {
        for (std::size_t i = 0; i < config.nScatter.size(); ++i) output.CountRouletteSkip();
        return;
      }
      fKernel->SetRouletteFactor(1. / config.rouletteSurvival);
    }
  }

  // One weighted event per requested number of interactions. The classes are
  // independent estimates that add up.
  for (int nScatter : config.nScatter) {
    const bool made =
      neutron ? fKernel->RunNeutron(energy, position, track.GetMomentumDirection(),
                                    track.GetWeight(), nScatter, fEvent)
              : fKernel->RunGamma(energy, position, track.GetMomentumDirection(),
                                  track.GetWeight(), nScatter, fEvent);
    output.Count(made, fKernel->TakeIncompleteRays());
    if (!made) continue;

    FmcRecord record;
    record.primary = CurrentEventId();
    record.nScatter = nScatter;
    record.particle = track.GetDefinition()->GetParticleName();  // the particle of the kernel
    record.energy = info->originEnergy;
    record.origin = info->origin;
    record.volume0 = info->originVolume;
    record.material0 = info->originMaterial;
    record.event = &fEvent;
    record.path = &info->path;
    record.depositKernel = fEvent.Deposit();

    // Which particles does Geant4 follow for this event? Electrons and
    // positrons of the gamma sites (option), the particles made in neutron
    // interactions, and the particle that leaves the active volume (follow-out).
    struct Handed
    {
      const G4ParticleDefinition* definition;
      G4ThreeVector direction;
      double energy;
      G4ThreeVector position;
    };
    std::vector<FmcSite> local;
    std::vector<Handed> handed;
    for (const auto& site : fEvent.sites) {
      const bool pair = site.process == FmcSite::Process::Pair;
      if (!neutron && config.trackElectrons
          && (pair || site.electronEnergy > config.electronThreshold)) {
        if (site.electronEnergy > 0.) {
          handed.push_back({G4Electron::Definition(), site.electronDirection, site.electronEnergy,
                            site.position});
        }
        if (pair) {
          handed.push_back({G4Positron::Definition(), site.positronDirection, site.positronEnergy,
                            site.position});
        }
        FmcSite rest = site;
        rest.deposit = site.deposit - site.electronEnergy - site.positronEnergy
                       - (pair ? 2. * electron_mass_c2 : 0.);
        if (rest.deposit > 1. * eV) local.push_back(rest);
      }
      else {
        for (const auto& secondary : site.secondaries) {
          handed.push_back({secondary.definition, secondary.direction, secondary.energy,
                            site.position});
        }
        local.push_back(site);
        local.back().secondaries.clear();
      }
    }
    if (fEvent.hasExit) {
      handed.push_back({fEvent.exitParticle, fEvent.exitDirection, fEvent.exitEnergy,
                        fEvent.exitPosition});
    }
    if (handed.empty() && !gCompanions) {
      // No followed particle: the event keeps its deposit. With electron
      // tracking the kernel samples above the window (margin), and neutrons
      // are not sampled in a window at all: the window as asked.
      const double deposit = fEvent.Deposit();
      if (deposit < config.windowMin || deposit > config.windowMax) continue;
      output.Write(record);
      continue;
    }

    // The event is completed by Geant4: its electrons and positrons become real tracks.
    std::vector<FmcPathStep> pathCopy = info->path;
    record.path = nullptr;  // the stored copy must not point into this track
    const long handle = output.Defer(record, local, G4Threading::G4GetThreadId(), info->walker,
                                     info->ownScatters, track.GetGlobalTime());
    output.SetDeferredPath(handle, pathCopy, !handed.empty());
    for (const auto& item : handed) {
      auto* particle = new G4DynamicParticle(item.definition, item.direction, item.energy);
      auto* secondary = new G4Track(particle, track.GetGlobalTime(), item.position);
      secondary->SetWeight(fEvent.weight);
      auto* tag = new FmcTrackInfo;
      tag->deferredEvent = handle;
      secondary->SetUserInformation(tag);
      fNewTracks.push_back(secondary);
    }
  }
}

bool FmcProcess::InActiveVolume(const G4VPhysicalVolume* physical) const
{
  return physical != nullptr
         && fTracer->Classify(physical->GetLogicalVolume()) == FmcVolumeClass::Active;
}

void FmcProcess::InheritHistory(const G4Step& step, const FmcTrackInfo& info,
                                const G4ParticleDefinition* only) const
{
  const auto* secondaries = step.GetSecondaryInCurrentStep();
  if (secondaries == nullptr) return;
  for (const auto* secondary : *secondaries) {
    if (secondary->GetUserInformation() != nullptr) continue;
    if (only != nullptr && secondary->GetDefinition() != only) continue;
    auto* copy = new FmcTrackInfo(info);
    // The line branches off the walker here.
    if (info.walker >= 0) copy->ancestry.emplace_back(info.walker, info.ownScatters);
    copy->walker = -1;
    copy->ownScatters = 0;
    copy->probe = false;
    const_cast<G4Track*>(secondary)->SetUserInformation(copy);
  }
}

void FmcProcess::TagIgnored(const G4Step& step, const FmcTrackInfo* info, bool afterLastStart) const
{
  const auto* secondaries = step.GetSecondaryInCurrentStep();
  if (secondaries == nullptr) return;
  for (const auto* secondary : *secondaries) {
    if (secondary->GetUserInformation() != nullptr) continue;
    auto* tag = new FmcTrackInfo;
    tag->ignored = true;
    if (info != nullptr) {
      tag->ancestry = info->ancestry;
      // From a walker: branched off at its present number of start points; from
      // a walker that is followed in the active volume: after its last start.
      if (info->walker >= 0) {
        tag->ancestry.emplace_back(info->walker,
                                   (info->probe || afterLastStart) ? INT_MAX : info->ownScatters);
      }
    }
    const_cast<G4Track*>(secondary)->SetUserInformation(tag);
  }
}

void FmcProcess::EndWalker(const G4Track& track, FmcTrackInfo* info)
{
  if (gCompanions && track.GetTrackStatus() == fAlive) {
    // Geant4 follows it on, also through the active volumes. No kernel call
    // any more: its events were made before.
    info->probe = true;
    fRole = Role::Probe;
    return;
  }
  aParticleChange.ProposeTrackStatus(fStopAndKill);
  fRole = Role::None;
}

void FmcProcess::RecordCompanion(const G4Track& track, const G4Step& step,
                                 const FmcTrackInfo* info)
{
  if (!gCompanions) return;
  const double deposit = step.GetTotalEnergyDeposit();
  if (deposit <= 0.) return;
  const auto* physical = step.GetPreStepPoint()->GetPhysicalVolume();
  if (!InActiveVolume(physical)) return;
  FmcOutput::CompanionDeposit record;
  const auto* definition = track.GetDefinition();
  record.position =
    definition->GetPDGCharge() != 0.
      ? 0.5 * (step.GetPreStepPoint()->GetPosition() + step.GetPostStepPoint()->GetPosition())
      : step.GetPostStepPoint()->GetPosition();
  record.deposit = deposit;
  record.nuclearRecoil =
    definition == G4Neutron::Definition() || definition->GetAtomicNumber() > 2;
  record.outside = !fFiducial->Contains(record.position);
  record.time = step.GetPostStepPoint()->GetGlobalTime();
  record.volume = physical->GetLogicalVolume()->GetName();
  if (info != nullptr) {
    record.ancestry = info->ancestry;
    if (info->walker >= 0) record.ancestry.emplace_back(info->walker, INT_MAX);
  }
  FmcOutput::Instance().AddCompanionDeposit(G4Threading::G4GetThreadId(), record);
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
  // A nucleus (or the local deposit on a neutron step) is a nuclear recoil.
  const auto* definition = track.GetDefinition();
  const bool recoil = definition == G4Neutron::Definition() || definition->GetAtomicNumber() > 2;
  FmcOutput::Instance().AddDeposit(fDeferredEvent, position, deposit,
                                   !fFiducial->Contains(position), recoil,
                                   step.GetPostStepPoint()->GetGlobalTime(),
                                   physical->GetLogicalVolume()->GetName());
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
