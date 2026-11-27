#include "fastmc/FmcOutput.hh"

#include "fastmc/FmcConfig.hh"

#include "G4AutoLock.hh"
#include "G4SystemOfUnits.hh"
#include "G4Threading.hh"
#include "G4ios.hh"

namespace
{
G4Mutex gOutputMutex = G4MUTEX_INITIALIZER;
}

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
  const G4String& name = FmcConfig::Instance().outputFile;
  if (fFile.is_open() && name == fName) return;
  CloseLocked();
  if (name.empty()) return;
  fFile.open(name);
  fFile.precision(9);
  fFile << "event,nscatter,site,weight,p1,p2,p3,p4,e0_keV,x0_mm,y0_mm,z0_mm,x_mm,y_mm,z_mm,"
           "edep_keV,process\n";
  fName = name;
  fPrimaries = fCalls = fEvents = 0;
  fStart = std::chrono::steady_clock::now();
}

void FmcOutput::CountPrimary(const char* mode)
{
  G4AutoLock lock(&gOutputMutex);
  Ensure();
  fMode = mode;
  ++fPrimaries;
}

void FmcOutput::Count(bool eventMade)
{
  G4AutoLock lock(&gOutputMutex);
  ++fCalls;
  if (eventMade) ++fEvents;
}

void FmcOutput::Write(int eventId, int nScatter, double energy, const G4ThreeVector& origin,
                      const FmcEvent& event, const char* siteLabel)
{
  G4AutoLock lock(&gOutputMutex);
  Ensure();
  if (!fFile.is_open()) return;
  int index = 0;
  for (const auto& site : event.sites) {
    fFile << eventId << "," << nScatter << "," << index++ << "," << event.weight << ","
          << event.p1 << "," << event.p2 << "," << event.p3 << "," << event.p4 << ","
          << energy / keV << "," << origin.x() / mm << "," << origin.y() / mm << ","
          << origin.z() / mm << "," << site.position.x() / mm << "," << site.position.y() / mm
          << "," << site.position.z() / mm << "," << site.deposit / keV << ","
          << (siteLabel != nullptr
                ? siteLabel
                : (site.process == FmcSite::Process::Compton ? "compt" : "phot"))
          << "\n";
  }
}

void FmcOutput::Close()
{
  G4AutoLock lock(&gOutputMutex);
  CloseLocked();
}

void FmcOutput::CloseLocked()
{
  if (!fFile.is_open()) return;
  fFile.close();
  const double seconds =
    std::chrono::duration<double>(std::chrono::steady_clock::now() - fStart).count();
  const auto& config = FmcConfig::Instance();
  std::ofstream meta(fName + ".meta.json");
  meta.precision(9);
  meta << "{\n"
       << " \"mode\": \"" << fMode << "\",\n"
       << " \"primaries\": " << fPrimaries << ",\n"
       << " \"kernel_calls\": " << fCalls << ",\n"
       << " \"weighted_events\": " << fEvents << ",\n"
       << " \"wall_seconds\": " << seconds << ",\n"
       << " \"window_keV\": [" << config.windowMin / keV << ", "
       << (config.windowMax > 1e90 ? -1. : config.windowMax / keV) << "],\n"
       << " \"nscatter\": [";
  for (std::size_t i = 0; i < config.nScatter.size(); ++i) {
    meta << (i > 0 ? ", " : "") << config.nScatter[i];
  }
  meta << "],\n"
       << " \"gamma_xsec\": \"" << (config.gammaXcom ? "xcom" : "geant4") << "\",\n"
       << " \"compton_grid\": \"" << (config.comptonPythonGrid ? "python" : "accurate") << "\",\n"
       << " \"scattering_function\": " << (config.scatteringFunction ? "true" : "false") << ",\n"
       << " \"analog_cluster_radius_mm\": " << config.analogClusterRadius / mm << "\n"
       << "}\n";
  G4cout << "fastmc: " << fPrimaries << " primaries, " << fCalls << " kernel calls, " << fEvents
         << " weighted events; file " << fName << G4endl;
}
