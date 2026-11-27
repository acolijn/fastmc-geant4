#ifndef FASTMC_FMCOUTPUT_HH
#define FASTMC_FMCOUTPUT_HH

#include "fastmc/FmcKernel.hh"

#include "G4String.hh"
#include "G4ThreeVector.hh"

#include <fstream>

/// Minimal output of step 3: one line per weighted event in a CSV file, with
/// each weight factor in its own column. Shared between threads (locked).
/// Replaced in step 5 by the tables events, sites and path.
///
/// Columns: event, weight, p1, p2, p3, p4, e0, x0, y0, z0, x, y, z, edep, process
/// Energies in keV, lengths in mm. process: compt or phot.
class FmcOutput
{
  public:
    static FmcOutput& Instance();

    /// Writes one event. Opens the file named in FmcConfig at the first call.
    void Write(int eventId, double energy, const G4ThreeVector& origin, const FmcEvent& event);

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
