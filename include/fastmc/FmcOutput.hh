#ifndef FASTMC_FMCOUTPUT_HH
#define FASTMC_FMCOUTPUT_HH

#include "fastmc/FmcKernel.hh"

#include "G4String.hh"
#include "G4ThreeVector.hh"

#include <fstream>

/// Minimal output of steps 3 and 4: one line per energy deposit in a CSV file.
/// A weighted event is identified by (event, nscatter) and has one line per
/// site; each weight factor has its own column. Shared between threads (locked).
/// Replaced in step 5 by the tables events, sites and path.
///
/// Columns: event, nscatter, site, weight, p1, p2, p3, p4, e0, x0, y0, z0, x, y, z, edep, process
/// Energies in keV, lengths in mm. process: compt or phot.
class FmcOutput
{
  public:
    static FmcOutput& Instance();

    /// Writes one event. Opens the file named in FmcConfig at the first call.
    void Write(int eventId, int nScatter, double energy, const G4ThreeVector& origin, const FmcEvent& event);

    /// Number of kernel calls and of weighted events since the start.
    void Count(bool eventMade);
    void Close();

  private:
    FmcOutput() = default;
    ~FmcOutput();

    std::ofstream fFile;
    G4String fName;
    long fCalls = 0;
    long fEvents = 0;
};

#endif
