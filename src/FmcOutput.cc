#include "fastmc/FmcOutput.hh"
#include "fastmc/FmcPhysicsSample.hh"

#include "fastmc/FmcAnalogScorer.hh"
#include "fastmc/FmcConfig.hh"

#include "G4AutoLock.hh"
#include "G4SystemOfUnits.hh"
#include "G4ios.hh"

#include <climits>
#include <cmath>
#include <set>
#include <sstream>

namespace
{
G4Mutex gOutputMutex = G4MUTEX_INITIALIZER;

std::string Number(double value)
{
  std::ostringstream text;
  text.precision(9);
  text << value;
  return text.str();
}

// The settings of the run as macro commands, so that a run can be repeated.
std::map<std::string, std::string> Settings()
{
  const auto& config = FmcConfig::Instance();
  std::map<std::string, std::string> s;
  s["/fastmc/enable"] = config.enabled ? "true" : "false";
  s["/fastmc/gamma/xsec"] = config.gammaXcom ? "xcom" : "geant4";
  s["/fastmc/gamma/comptonGrid"] = config.comptonPythonGrid ? "python" : "accurate";
  s["/fastmc/gamma/scatteringFunction"] = config.scatteringFunction ? "true" : "false";
  s["/fastmc/gamma/doppler"] = config.doppler ? "true" : "false";
  s["/fastmc/gamma/rayleigh"] = config.rayleigh ? "true" : "false";
  s["/fastmc/gamma/rayleighCut"] = Number(config.rayleighCut);
  s["/fastmc/neutron/minEnergy"] = Number(config.neutronMinEnergy / keV) + " keV";
  s["/fastmc/neutron/secondaries"] = config.neutronSecondaries ? "true" : "false";
  s["/fastmc/neutron/forceElastic"] = config.neutronForceElastic ? "true" : "false";
  s["/fastmc/followOut"] = config.followOut;
  s["/fastmc/roulette/use"] = config.roulette ? "true" : "false";
  s["/fastmc/roulette/threshold"] = Number(config.rouletteThreshold);
  s["/fastmc/roulette/survival"] = Number(config.rouletteSurvival);
  s["/fastmc/clusterSites"] = config.clusterSites ? "true" : "false";
  s["/fastmc/companions"] = config.companions;
  s["/fastmc/companionWindow"] = Number(config.companionWindow / ms) + " ms";
  std::string thresholds = Number(config.vetoThreshold / keV) + " keV";
  for (const auto& [volume, value] : config.vetoThresholds) {
    thresholds += "; " + volume + " " + Number(value / keV) + " keV";
  }
  s["/fastmc/vetoThreshold"] = thresholds;
  std::string list;
  for (int n : config.nScatter) list += (list.empty() ? "" : " ") + std::to_string(n);
  s["/fastmc/nscatter"] = list;
  s["/fastmc/window"] = Number(config.windowMin / keV) + " "
                        + (config.windowMax > 1e90 ? "1e99" : Number(config.windowMax / keV))
                        + " keV";
  auto join = [](const std::vector<G4String>& names) {
    std::string text;
    for (const auto& name : names) text += (text.empty() ? "" : " ") + name;
    return text;
  };
  s["/fastmc/active/add"] = join(config.activeNames);
  s["/fastmc/active/addPattern"] = join(config.activePatterns);
  s["/fastmc/active/addMaterial"] = join(config.activeMaterials);
  const std::string centre = Number(config.fvPosition.x() / cm) + " "
                             + Number(config.fvPosition.y() / cm) + " "
                             + Number(config.fvPosition.z() / cm) + " cm";
  switch (config.fvShape) {
    case FmcConfig::FvShape::Volume:
      s["/fastmc/fv/volume"] = config.fvVolume;
      break;
    case FmcConfig::FvShape::Cylinder:
      s["/fastmc/fv/cylinder"] =
        Number(config.fvSize[0] / cm) + " " + Number(config.fvSize[1] / cm) + " " + centre;
      break;
    case FmcConfig::FvShape::Box:
      s["/fastmc/fv/box"] = Number(config.fvSize[0] / cm) + " " + Number(config.fvSize[1] / cm)
                            + " " + Number(config.fvSize[2] / cm) + " " + centre;
      break;
    case FmcConfig::FvShape::None:
      break;
  }
  s["/fastmc/analog/enable"] = config.analogEnabled ? "true" : "false";
  s["/fastmc/analog/mode"] =
    config.analogGammaMode ? "gamma" : (config.analogNeutronMode ? "neutron" : "deposits");
  s["/fastmc/analog/clusterRadius"] = Number(config.analogClusterRadius / mm) + " mm";
  s["/fastmc/gamma/trackElectrons"] = config.trackElectrons ? "true" : "false";
  s["/fastmc/gamma/electronThreshold"] = Number(config.electronThreshold / keV) + " keV";
  s["/fastmc/windowMargin"] = Number(config.windowMargin / keV) + " keV";
  s["/fastmc/passiveScatters"] = config.passiveScatters ? "true" : "false";
  s["/fastmc/passiveSecondaries"] = config.passiveSecondaries ? "true" : "false";
  return s;
}
}  // namespace

FmcOutput& FmcOutput::Instance()
{
  static FmcOutput instance;
  return instance;
}

FmcOutput::~FmcOutput()
{
  Close();
}

void FmcOutput::Ensure()
{
  const auto& config = FmcConfig::Instance();
  if (fWriter && config.outputFile == fName) return;
  CloseLocked();
  if (config.outputFile.empty()) return;
  fWriter = FmcVWriter::Create(config.outputFile, config.outputFormat);
  fName = config.outputFile;
  fInfo = FmcRunInfo();
  fTraceStats = FmcTraceStats();
  fKernelSeconds = 0.;
  fEventIndex = 0;
  fStart = std::chrono::steady_clock::now();
}

void FmcOutput::BuildPhysicsTables(int run)
{
  FmcRunPendingSamples();  // requests of /fastmc/physics/sample, in this worker thread
  G4AutoLock lock(&gOutputMutex);
  if (fPhysics.built && fPhysicsRun == run) return;
  fPhysicsRun = run;
  fPhysics.Build();
}

void FmcOutput::CountPrimary(const char* mode)
{
  G4AutoLock lock(&gOutputMutex);
  Ensure();
  fInfo.mode = mode;
  ++fInfo.primaries;
}

void FmcOutput::Count(bool eventMade, long incompleteRays)
{
  G4AutoLock lock(&gOutputMutex);
  ++fInfo.kernelCalls;
  if (eventMade) ++fInfo.weightedEvents;
  fInfo.incompleteRays += incompleteRays;
  // Many incomplete rays mean a geometry problem: the result would be wrong.
  if (fInfo.incompleteRays > 100 && fInfo.incompleteRays * 100 > fInfo.kernelCalls) {
    G4Exception("FmcOutput::Count", "fastmc050", FatalException,
                "More than 1 % of the kernel calls had a ray that did not reach the world "
                "boundary. Check the geometry for overlaps (/geometry/test/run).");
  }
}

void FmcOutput::CountRouletteSkip()
{
  G4AutoLock lock(&gOutputMutex);
  ++fInfo.kernelCalls;
  ++fInfo.rouletteSkipped;
}

void FmcOutput::AddTraceStats(const FmcTraceStats& stats, double kernelSeconds)
{
  G4AutoLock lock(&gOutputMutex);
  for (int i = 0; i < 3; ++i) {
    fTraceStats.paths[i] += stats.paths[i];
    fTraceStats.traces[i] += stats.traces[i];
    fTraceStats.kinks[i] += stats.kinks[i];
    fTraceStats.seconds[i] += stats.seconds[i];
  }
  fKernelSeconds += kernelSeconds;
}

void FmcOutput::Write(const FmcRecord& record)
{
  G4AutoLock lock(&gOutputMutex);
  const auto& config = FmcConfig::Instance();
  if (config.clusterSites && record.event != nullptr && record.event->sites.size() > 1) {
    // Sites as a detector sees them. The process names are kept if no two
    // interactions were merged.
    FmcEvent clustered = *record.event;
    FmcAnalogScorer::Cluster(clustered.sites, config.analogClusterRadius);
    if (clustered.sites.size() != record.event->sites.size()) {
      FmcRecord copy = record;
      copy.event = &clustered;
      copy.siteLabel = "edep";
      WriteLocked(copy);
      return;
    }
  }
  WriteLocked(record);
}

void FmcOutput::WriteLocked(const FmcRecord& record)
{
  Ensure();
  if (!fWriter) return;
  fWriter->Write(fEventIndex++, record);
}

long FmcOutput::Defer(const FmcRecord& record, const std::vector<FmcSite>& localSites, int thread,
                      long walker, int startIndex, double time)
{
  G4AutoLock lock(&gOutputMutex);
  const long handle = fNextHandle++;
  auto& deferred = fDeferred[handle];
  deferred.thread = thread;
  deferred.walker = walker;
  deferred.startIndex = startIndex;
  deferred.time = time;
  deferred.record = record;
  deferred.event = *record.event;
  deferred.sites = localSites;
  deferred.nLocal = localSites.size();
  return handle;
}

void FmcOutput::SetDeferredPath(long handle, const std::vector<FmcPathStep>& path, bool tracked)
{
  G4AutoLock lock(&gOutputMutex);
  const auto found = fDeferred.find(handle);
  if (found == fDeferred.end()) return;
  found->second.path = path;
  found->second.tracked = tracked;
}

void FmcOutput::AddCompanionDeposit(int thread, const CompanionDeposit& deposit)
{
  G4AutoLock lock(&gOutputMutex);
  fCompanions[thread].push_back(deposit);
}

void FmcOutput::AddDeposit(long handle, const G4ThreeVector& position, double deposit, bool veto,
                           bool nuclearRecoil, double time, const std::string& volume)
{
  G4AutoLock lock(&gOutputMutex);
  const auto found = fDeferred.find(handle);
  if (found == fDeferred.end()) return;
  // Only what comes within the time window of the event is seen with it.
  if (std::abs(time - found->second.time) > FmcConfig::Instance().companionWindow) return;
  if (veto) {
    found->second.outside[volume] += deposit;
    return;
  }
  FmcSite site;
  site.position = position;
  site.deposit = deposit;
  site.depositNR = nuclearRecoil ? deposit : 0.;
  found->second.sites.push_back(site);
}

void FmcOutput::FlushThread(int thread)
{
  G4AutoLock lock(&gOutputMutex);
  const auto& config = FmcConfig::Instance();
  for (auto it = fDeferred.begin(); it != fDeferred.end();) {
    auto& deferred = it->second;
    if (thread >= -1 && deferred.thread != thread) {
      ++it;
      continue;
    }
    // Companions: deposits of the other particles of the event.
    // Walkers (particles with kernel events of their own) other than this one
    // that leave sites in the fiducial volume: their kernel events hold the
    // same configuration of sites, so each of the m events counts 1/m.
    std::set<long> others;
    if (deferred.walker >= 0) {
      const auto companions = fCompanions.find(deferred.thread);
      if (companions != fCompanions.end()) {
        for (const auto& deposit : companions->second) {
          bool sameParticle = false;
          for (const auto& [walker, branch] : deposit.ancestry) {
            if (walker == deferred.walker && branch > deferred.startIndex) sameParticle = true;
          }
          if (sameParticle) continue;
          if (std::abs(deposit.time - deferred.time) > config.companionWindow) continue;
          if (deposit.outside) {
            deferred.outside[deposit.volume] += deposit.deposit;
          }
          else {
            FmcSite site;
            site.position = deposit.position;
            site.deposit = deposit.deposit;
            site.depositNR = deposit.nuclearRecoil ? deposit.deposit : 0.;
            deferred.sites.push_back(site);
            // Made by walker w itself after its last start point (or by what it
            // made then): w has a kernel event with the same sites.
            if (!deposit.ancestry.empty() && deposit.ancestry.back().second == INT_MAX
                && deposit.ancestry.back().first != deferred.walker) {
              others.insert(deposit.ancestry.back().first);
            }
          }
        }
      }
    }
    // Veto: energy in an active volume outside the fiducial volume above the threshold.
    bool veto = false;
    for (const auto& [volume, energy] : deferred.outside) {
      const auto threshold = config.vetoThresholds.find(volume);
      const double limit =
        threshold != config.vetoThresholds.end() ? threshold->second : config.vetoThreshold;
      if (energy > limit) veto = true;
    }
    if (!veto && !others.empty()) {
      deferred.event.pm = 1. / static_cast<double>(others.size() + 1);
      deferred.event.weight *= deferred.event.pm;
    }
    if (!veto) {
      const bool fromGeant4 = deferred.tracked || deferred.sites.size() != deferred.nLocal;
      if (fromGeant4) {
        // Sites as a detector sees them: local deposits and Geant4 deposits, clustered.
        deferred.record.depositKernel = deferred.event.Deposit();
        deferred.event.sites = deferred.sites;
        FmcAnalogScorer::Cluster(deferred.event.sites, config.analogClusterRadius);
        deferred.record.siteLabel = "edep";
      }
      else if (config.clusterSites && deferred.event.sites.size() > 1) {
        // As the kernel made it (kept only for the companions), clustered on request.
        const std::size_t before = deferred.event.sites.size();
        FmcAnalogScorer::Cluster(deferred.event.sites, config.analogClusterRadius);
        if (deferred.event.sites.size() != before) deferred.record.siteLabel = "edep";
      }
      const double deposit = deferred.event.Deposit();
      if (deposit >= config.windowMin && deposit <= config.windowMax
          && !deferred.event.sites.empty()) {
        deferred.record.event = &deferred.event;
        deferred.record.path = &deferred.path;
        deferred.record.tracked = fromGeant4;
        WriteLocked(deferred.record);
      }
    }
    it = fDeferred.erase(it);
  }
  // The companion deposits of the finished event(s).
  if (thread >= -1) {
    fCompanions.erase(thread);
  }
  else {
    fCompanions.clear();
  }
}

void FmcOutput::Close()
{
  FlushThread(-2);  // all threads
  G4AutoLock lock(&gOutputMutex);
  CloseLocked();
}

void FmcOutput::CloseLocked()
{
  if (!fWriter) return;
  fInfo.wallSeconds =
    std::chrono::duration<double>(std::chrono::steady_clock::now() - fStart).count();
  fInfo.settings = Settings();
  fInfo.physics = fPhysics.built ? &fPhysics : nullptr;
  fWriter->Close(fInfo);
  fWriter.reset();
  if (fKernelSeconds > 0.) {
    static const char* names[3] = {"first ray", "between sites", "after last site"};
    G4cout << "fastmc: kernel time " << fKernelSeconds << " s of " << fInfo.wallSeconds
           << " s wall" << G4endl;
    for (int i = 0; i < 3; ++i) {
      G4cout << "fastmc: paths " << names[i] << ": " << fTraceStats.paths[i] << " paths, "
             << fTraceStats.traces[i] << " traces, " << fTraceStats.kinks[i] << " kinks, "
             << fTraceStats.seconds[i] << " s" << G4endl;
    }
  }
  G4cout << "fastmc: " << fInfo.primaries << " primaries, " << fInfo.kernelCalls
         << " kernel calls, " << fEventIndex << " weighted events; file " << fName << G4endl;
  if (fInfo.incompleteRays > 0) {
    G4cout << "fastmc: WARNING " << fInfo.incompleteRays
           << " kernel calls gave no event because a ray did not reach the world boundary "
              "(geometry overlap or tangent surface)." << G4endl;
  }
}
