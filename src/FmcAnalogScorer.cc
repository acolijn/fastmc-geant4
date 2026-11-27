#include "fastmc/FmcAnalogScorer.hh"

#include "fastmc/FmcConfig.hh"
#include "fastmc/FmcFiducial.hh"
#include "fastmc/FmcOutput.hh"

#include "G4Event.hh"
#include "G4EventManager.hh"
#include "G4Exception.hh"
#include "G4LogicalVolume.hh"
#include "G4ParticleDefinition.hh"
#include "G4PrimaryParticle.hh"
#include "G4PrimaryVertex.hh"
#include "G4Step.hh"
#include "G4Track.hh"
#include "G4TransportationManager.hh"
#include "G4VProcess.hh"

#include <algorithm>

FmcAnalogScorer::FmcAnalogScorer() = default;
FmcAnalogScorer::~FmcAnalogScorer() = default;

bool FmcAnalogScorer::IsActive()
{
  const auto& config = FmcConfig::Instance();
  return config.analogEnabled && !config.enabled;
}

void FmcAnalogScorer::Initialise()
{
  const auto& config = FmcConfig::Instance();
  fFiducial = FmcFiducial::FromConfig(G4TransportationManager::GetTransportationManager()
                                        ->GetNavigatorForTracking()
                                        ->GetWorldVolume());
  if (!fFiducial) {
    G4Exception("FmcAnalogScorer::Initialise", "fastmc030", FatalException,
                "No fiducial volume is defined. Use /fastmc/fv/...");
  }
  fRules = {config.activeNames, config.activePatterns, config.activeMaterials};
  fInitialised = true;
}

void FmcAnalogScorer::BeginOfEvent()
{
  if (!fInitialised) Initialise();
  fEvent.Clear();
  fEvent.weight = 1.;
  fOutside = false;
  fDeposit = 0.;
  const auto& config = FmcConfig::Instance();
  FmcOutput::Instance().CountPrimary(config.analogGammaMode ? "analog-gamma" : "analog-deposits");
}

void FmcAnalogScorer::Step(const G4Step* step)
{
  if (fOutside) return;
  const bool gammaMode = FmcConfig::Instance().analogGammaMode;
  auto* track = step->GetTrack();
  FmcSite site;

  if (gammaMode) {
    if (track->GetTrackID() != 1) {
      track->SetTrackStatus(fStopAndKill);
      return;
    }
    const auto* process = step->GetPostStepPoint()->GetProcessDefinedStep();
    if (process == nullptr) return;
    const G4String& name = process->GetProcessName();
    const bool compton = (name == "compt");
    if (!compton && name != "phot" && name != "conv") return;
    site.position = step->GetPostStepPoint()->GetPosition();
    site.deposit = step->GetPreStepPoint()->GetKineticEnergy()
                   - (compton ? step->GetPostStepPoint()->GetKineticEnergy() : 0.);
    site.process = compton ? FmcSite::Process::Compton : FmcSite::Process::Absorption;
  }
  else {
    site.deposit = step->GetTotalEnergyDeposit();
    if (site.deposit <= 0.) return;
    // Charged particles lose energy along the step: middle of the step.
    // Neutral particles deposit at the interaction point (for example the
    // binding energy in a Compton scatter): end of the step.
    site.position = track->GetDefinition()->GetPDGCharge() != 0.
                      ? 0.5 * (step->GetPreStepPoint()->GetPosition()
                               + step->GetPostStepPoint()->GetPosition())
                      : step->GetPostStepPoint()->GetPosition();
  }

  const auto* physical = step->GetPreStepPoint()->GetPhysicalVolume();
  if (physical == nullptr || !fRules.IsActive(physical->GetLogicalVolume())) return;

  if (!fFiducial->Contains(site.position)) {
    // Energy in an active volume outside the fiducial volume: the event is vetoed.
    fOutside = true;
    G4EventManager::GetEventManager()->AbortCurrentEvent();
    return;
  }
  fEvent.sites.push_back(site);

  // With a recoil window, an event above the upper limit can no longer pass.
  fDeposit += site.deposit;
  if (fDeposit > FmcConfig::Instance().windowMax) {
    fOutside = true;
    G4EventManager::GetEventManager()->AbortCurrentEvent();
  }
}

void FmcAnalogScorer::Cluster(double radius)
{
  // Deposits in order of energy; each joins the first site within the radius
  // (energy-weighted position), or starts a new site.
  auto& deposits = fEvent.sites;
  std::sort(deposits.begin(), deposits.end(),
            [](const FmcSite& a, const FmcSite& b) { return a.deposit > b.deposit; });
  std::vector<FmcSite> sites;
  for (const auto& deposit : deposits) {
    bool joined = false;
    for (auto& site : sites) {
      if ((site.position - deposit.position).mag2() < radius * radius) {
        const double sum = site.deposit + deposit.deposit;
        site.position = (site.deposit * site.position + deposit.deposit * deposit.position) / sum;
        site.deposit = sum;
        joined = true;
        break;
      }
    }
    if (!joined) sites.push_back(deposit);
  }
  deposits.swap(sites);
}

void FmcAnalogScorer::EndOfEvent(const G4Event* event)
{
  if (fOutside || fEvent.sites.empty()) return;
  const auto& config = FmcConfig::Instance();
  if (fDeposit < config.windowMin || fDeposit > config.windowMax) return;
  if (!config.analogGammaMode) Cluster(config.analogClusterRadius);

  const auto* vertex = event->GetPrimaryVertex();
  const double energy = vertex->GetPrimary()->GetKineticEnergy();
  FmcRecord record;
  record.primary = event->GetEventID();
  record.nScatter = static_cast<int>(fEvent.sites.size());
  record.particle = vertex->GetPrimary()->GetParticleDefinition()->GetParticleName();
  record.energy = energy;
  record.origin = vertex->GetPosition();
  record.event = &fEvent;
  record.siteLabel = config.analogGammaMode ? nullptr : "edep";
  FmcOutput::Instance().Write(record);
}
