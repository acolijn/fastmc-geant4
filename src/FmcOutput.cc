#include "fastmc/FmcOutput.hh"

#include "fastmc/FmcAnalogScorer.hh"
#include "fastmc/FmcConfig.hh"

#include "G4AutoLock.hh"
#include "G4SystemOfUnits.hh"
#include "G4ios.hh"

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
  s["/fastmc/analog/mode"] = config.analogGammaMode ? "gamma" : "deposits";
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
  fEventIndex = 0;
  fStart = std::chrono::steady_clock::now();
}

void FmcOutput::CountPrimary(const char* mode)
{
  G4AutoLock lock(&gOutputMutex);
  Ensure();
  fInfo.mode = mode;
  ++fInfo.primaries;
}

void FmcOutput::Count(bool eventMade)
{
  G4AutoLock lock(&gOutputMutex);
  ++fInfo.kernelCalls;
  if (eventMade) ++fInfo.weightedEvents;
}

void FmcOutput::Write(const FmcRecord& record)
{
  G4AutoLock lock(&gOutputMutex);
  WriteLocked(record);
}

void FmcOutput::WriteLocked(const FmcRecord& record)
{
  Ensure();
  if (!fWriter) return;
  fWriter->Write(fEventIndex++, record);
}

long FmcOutput::Defer(const FmcRecord& record, const std::vector<FmcSite>& localSites, int thread)
{
  G4AutoLock lock(&gOutputMutex);
  const long handle = fNextHandle++;
  auto& deferred = fDeferred[handle];
  deferred.thread = thread;
  deferred.record = record;
  deferred.event = *record.event;
  deferred.sites = localSites;
  return handle;
}

void FmcOutput::SetDeferredPath(long handle, const std::vector<FmcPathStep>& path)
{
  G4AutoLock lock(&gOutputMutex);
  const auto found = fDeferred.find(handle);
  if (found != fDeferred.end()) found->second.path = path;
}

void FmcOutput::AddDeposit(long handle, const G4ThreeVector& position, double deposit, bool veto)
{
  G4AutoLock lock(&gOutputMutex);
  const auto found = fDeferred.find(handle);
  if (found == fDeferred.end()) return;
  if (veto) {
    found->second.veto = true;
    return;
  }
  FmcSite site;
  site.position = position;
  site.deposit = deposit;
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
    if (!deferred.veto) {
      // Sites as a detector sees them: local deposits and Geant4 deposits, clustered.
      deferred.record.depositKernel = deferred.event.Deposit();
      deferred.event.sites = deferred.sites;
      FmcAnalogScorer::Cluster(deferred.event.sites, config.analogClusterRadius);
      const double deposit = deferred.event.Deposit();
      if (deposit >= config.windowMin && deposit <= config.windowMax
          && !deferred.event.sites.empty()) {
        deferred.record.event = &deferred.event;
        deferred.record.path = &deferred.path;
        deferred.record.tracked = true;
        deferred.record.siteLabel = "edep";
        WriteLocked(deferred.record);
      }
    }
    it = fDeferred.erase(it);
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
  fWriter->Close(fInfo);
  fWriter.reset();
  G4cout << "fastmc: " << fInfo.primaries << " primaries, " << fInfo.kernelCalls
         << " kernel calls, " << fEventIndex << " weighted events; file " << fName << G4endl;
}
