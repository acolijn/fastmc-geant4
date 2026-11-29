#include "fastmc/FmcAnalogScorer.hh"

#include "fastmc/FmcConfig.hh"
#include "fastmc/FmcFiducial.hh"
#include "fastmc/FmcOutput.hh"

#include "G4EmParameters.hh"
#include "G4Event.hh"
#include "G4Run.hh"
#include "G4RunManager.hh"
#include "G4EventManager.hh"
#include "G4Exception.hh"
#include "G4LogicalVolume.hh"
#include "G4Neutron.hh"
#include "G4VUserTrackInformation.hh"
#include "G4ParticleDefinition.hh"
#include "G4PrimaryParticle.hh"
#include "G4PrimaryVertex.hh"
#include "G4Step.hh"
#include "G4Track.hh"
#include "G4TransportationManager.hh"
#include "G4VProcess.hh"

#include <algorithm>

namespace
{
// Mark of the neutron that the neutron mode follows after inelastic scattering.
class FmcFollowed : public G4VUserTrackInformation
{};
}  // namespace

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
  if (config.analogGammaMode && G4EmParameters::Instance()->GeneralProcessActive()) {
    G4Exception("FmcAnalogScorer::Initialise", "fastmc031", FatalException,
                "The general gamma process is active: the interactions of the gamma cannot be "
                "told apart. Give /process/em/UseGeneralProcess false before /run/initialize.");
  }
  fInitialised = true;
}

void FmcAnalogScorer::BeginOfEvent()
{
  const auto* run = G4RunManager::GetRunManager()->GetCurrentRun();
  const int runId = run != nullptr ? run->GetRunID() : -1;
  if (!fInitialised || runId != fRunId) {
    Initialise();
    fRunId = runId;
    FmcOutput::Instance().BuildPhysicsTables(runId);
  }
  fEvent.Clear();
  fEvent.weight = 1.;
  fOutside = false;
  fOutsideEnergy.clear();
  fDeposit = 0.;
  const auto& config = FmcConfig::Instance();
  FmcOutput::Instance().CountPrimary(
    config.analogGammaMode ? "analog-gamma"
                           : (config.analogNeutronMode ? "analog-neutron" : "analog-deposits"));
}

void FmcAnalogScorer::Step(const G4Step* step)
{
  if (fOutside) return;
  const bool gammaMode = FmcConfig::Instance().analogGammaMode;
  auto* track = step->GetTrack();
  FmcSite site;

  if (FmcConfig::Instance().analogNeutronMode) {
    // Sites are the interactions of the primary neutron. After inelastic
    // scattering the neutron is a new track: it is marked and followed on.
    // Every other particle is stopped; the energy of nuclei and light ions
    // made in the interaction is the deposit of the site, as in the kernel.
    const bool followed =
      track->GetTrackID() == 1
      || dynamic_cast<const FmcFollowed*>(track->GetUserInformation()) != nullptr;
    if (!followed) {
      track->SetTrackStatus(fStopAndKill);
      return;
    }
    const auto* process = step->GetPostStepPoint()->GetProcessDefinedStep();
    if (process == nullptr || process->GetProcessType() != fHadronic) return;
    site.position = step->GetPostStepPoint()->GetPosition();
    site.process = FmcSite::Process::Other;
    site.name = process->GetProcessName();
    site.deposit = step->GetTotalEnergyDeposit();
    site.depositNR = site.deposit;
    bool neutronOut = track->GetTrackStatus() == fAlive;
    if (const auto* secondaries = step->GetSecondaryInCurrentStep()) {
      for (const auto* secondary : *secondaries) {
        const auto* definition = secondary->GetDefinition();
        if (definition == G4Neutron::Definition() && !neutronOut) {
          neutronOut = true;
          const_cast<G4Track*>(secondary)->SetUserInformation(new FmcFollowed);
        }
        else if (definition->GetAtomicNumber() > 0 && definition->GetPDGCharge() != 0.) {
          site.deposit += secondary->GetKineticEnergy();
          if (definition->GetAtomicNumber() > 2) site.depositNR += secondary->GetKineticEnergy();
        }
      }
    }
  }
  else if (gammaMode) {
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
    // A nucleus, or the local deposit on a neutron step, is a nuclear recoil.
    const auto* definition = track->GetDefinition();
    if (definition == G4Neutron::Definition() || definition->GetAtomicNumber() > 2) {
      site.depositNR = site.deposit;
    }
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
    // Energy in an active volume outside the fiducial volume vetoes the event,
    // if the sum in that volume is above the threshold (/fastmc/vetoThreshold).
    const auto& config = FmcConfig::Instance();
    const std::string volume = physical->GetLogicalVolume()->GetName();
    const auto threshold = config.vetoThresholds.find(volume);
    const double limit =
      threshold != config.vetoThresholds.end() ? threshold->second : config.vetoThreshold;
    fOutsideEnergy[volume] += site.deposit;
    if (fOutsideEnergy[volume] > limit) {
      fOutside = true;
      G4EventManager::GetEventManager()->AbortCurrentEvent();
    }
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

void FmcAnalogScorer::Cluster(std::vector<FmcSite>& deposits, double radius)
{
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
        site.depositNR += deposit.depositNR;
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
  if (!config.analogGammaMode && !config.analogNeutronMode) {
    Cluster(fEvent.sites, config.analogClusterRadius);
  }

  const auto* vertex = event->GetPrimaryVertex();
  const double energy = vertex->GetPrimary()->GetKineticEnergy();
  FmcRecord record;
  record.primary = event->GetEventID();
  record.nScatter = static_cast<int>(fEvent.sites.size());
  record.particle = vertex->GetPrimary()->GetParticleDefinition()->GetParticleName();
  record.energy = energy;
  record.origin = vertex->GetPosition();
  record.event = &fEvent;
  record.siteLabel = (config.analogGammaMode || config.analogNeutronMode) ? nullptr : "edep";
  FmcOutput::Instance().Write(record);
}
