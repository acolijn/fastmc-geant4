#include "fastmc/FmcOutput.hh"

#include "fastmc/FmcConfig.hh"

#include "G4AutoLock.hh"
#include "G4SystemOfUnits.hh"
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

void FmcOutput::Count(bool eventMade)
{
  G4AutoLock lock(&gOutputMutex);
  ++fCalls;
  if (eventMade) ++fEvents;
}

void FmcOutput::Write(int eventId, int nScatter, double energy, const G4ThreeVector& origin,
                      const FmcEvent& event)
{
  G4AutoLock lock(&gOutputMutex);
  const G4String& name = FmcConfig::Instance().outputFile;
  if (name.empty()) return;
  if (!fFile.is_open() || name != fName) {
    if (fFile.is_open()) fFile.close();
    fFile.open(name);
    fFile.precision(9);
    fFile << "event,nscatter,site,weight,p1,p2,p3,p4,e0_keV,x0_mm,y0_mm,z0_mm,x_mm,y_mm,z_mm,edep_keV,process\n";
    fName = name;
  }
  int index = 0;
  for (const auto& site : event.sites) {
    fFile << eventId << "," << nScatter << "," << index++ << "," << event.weight << "," << event.p1 << "," << event.p2 << ","
          << event.p3 << "," << event.p4 << "," << energy / keV << "," << origin.x() / mm << ","
          << origin.y() / mm << "," << origin.z() / mm << "," << site.position.x() / mm << ","
          << site.position.y() / mm << "," << site.position.z() / mm << "," << site.deposit / keV
          << "," << (site.process == FmcSite::Process::Compton ? "compt" : "phot") << "\n";
  }
}

void FmcOutput::Close()
{
  G4AutoLock lock(&gOutputMutex);
  if (fFile.is_open()) {
    fFile.close();
    G4cout << "fastmc: " << fCalls << " kernel calls, " << fEvents << " weighted events written to "
           << fName << G4endl;
  }
}
