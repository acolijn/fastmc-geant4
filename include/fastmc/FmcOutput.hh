#ifndef FASTMC_FMCOUTPUT_HH
#define FASTMC_FMCOUTPUT_HH

#include "fastmc/FmcKernel.hh"

#include "G4String.hh"
#include "G4ThreeVector.hh"

#include <chrono>
#include <fstream>

/// Temporary output (steps 3 to 5): one line per energy deposit in a CSV
/// file. A weighted event is identified by (event, nscatter) and has one line
/// per site; each weight factor has its own column. Shared between threads
/// (locked). Replaced in step 5o by the tables events, sites and path.
///
/// Columns: event, nscatter, site, weight, p1, p2, p3, p4, e0, x0, y0, z0, x, y, z, edep, process
/// Energies in keV, lengths in mm. process: compt, phot, or edep (clustered
/// real deposits of the plain Geant4 mode).
///
/// Next to the file a text file <name>.meta.json is written when the file is
/// closed, with the number of primaries, which is needed for rates and errors.
class FmcOutput
{
  public:
    static FmcOutput& Instance();

    /// Writes one event. mode: "kernel", "analog-gamma" or "analog-deposits".
    void Write(int eventId, int nScatter, double energy, const G4ThreeVector& origin,
               const FmcEvent& event, const char* siteLabel = nullptr);

    /// One primary processed (with or without event).
    void CountPrimary(const char* mode);
    /// One kernel call.
    void Count(bool eventMade);
    void Close();

  private:
    FmcOutput() = default;
    ~FmcOutput();
    void Ensure();  // open the file named in FmcConfig; caller holds the lock
    void CloseLocked();

    std::ofstream fFile;
    G4String fName;
    G4String fMode;
    long fPrimaries = 0;
    long fCalls = 0;
    long fEvents = 0;
    std::chrono::steady_clock::time_point fStart;
};

#endif
