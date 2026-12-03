#ifndef FASTMC_FMCOUTPUT_HH
#define FASTMC_FMCOUTPUT_HH

#include "fastmc/FmcKernel.hh"
#include "fastmc/FmcPhysicsTables.hh"

#include "G4String.hh"
#include "G4ThreeVector.hh"

#include <chrono>
#include <map>
#include <memory>
#include <string>
#include <vector>

/// One scatter of the walker on the way to the fiducial volume (table path).
struct FmcPathStep
{
  G4ThreeVector position;
  std::string volume;
  std::string material;
  std::string process;
  std::string particle;
  double energyIn = 0.;
  double energyOut = 0.;
};

/// Everything that is written for one weighted event.
struct FmcRecord
{
  int primary = -1;  ///< Geant4 event number of the primary
  int nScatter = 0;  ///< number of forced interactions (kernel) or of sites (plain Geant4)
  std::string particle = "gamma";
  double energy = 0.;  ///< energy of the primary
  G4ThreeVector origin;  ///< start point of the primary
  std::string volume0;  ///< volume and material where the primary started
  std::string material0;
  const FmcEvent* event = nullptr;  ///< weight, weight factors, sites
  const char* siteLabel = nullptr;  ///< overrides the process name of the sites
  const std::vector<FmcPathStep>* path = nullptr;  ///< scatters before the kernel start
  bool tracked = false;  ///< sites from Geant4 tracking of the electrons (step 5c)
  double depositKernel = 0.;  ///< summed deposit as made by the kernel, before tracking
};

/// Settings and counters of a run, stored with the events.
struct FmcRunInfo
{
  std::string mode;
  long primaries = 0;
  long kernelCalls = 0;
  long weightedEvents = 0;
  long incompleteRays = 0;  ///< kernel calls without event: a ray did not reach the world boundary
  long rouletteSkipped = 0;  ///< kernel calls skipped by the Russian roulette (option)
  double wallSeconds = 0.;
  std::map<std::string, std::string> settings;  ///< macro command -> value
  const FmcPhysicsTables* physics = nullptr;  ///< cross-sections of Geant4, if built
};

/// A file format for the weighted events. Three tables, linked by the index
/// of the weighted event:
///
///   events : event, primary, nscatter, weight, p1, p2, p3, p4, particle, e0,
///            x0, y0, z0, volume0, material0, npassive, nsites, tracked, edep_kernel,
///            nrayleigh
///   sites  : event, site, x, y, z, edep, process
///   path   : event, step, x, y, z, volume, material, process, particle, e_in, e_out
///
/// Energies in keV, lengths in mm.
class FmcVWriter
{
  public:
    virtual ~FmcVWriter() = default;
    virtual void Write(long eventIndex, const FmcRecord& record) = 0;
    /// Called once, before the file is closed.
    virtual void Close(const FmcRunInfo& info) = 0;

    /// Writer for a file name: .h5 / .hdf5 (HDF5), .root (ROOT), other (CSV).
    /// format, if not empty, overrides the extension: hdf5, root or csv.
    static std::unique_ptr<FmcVWriter> Create(const std::string& fileName,
                                              const std::string& format);

    /// Called once at the start of the application. Initialises ROOT if the
    /// library was built with it: otherwise ROOT initialises itself while the
    /// program exits, which can abort.
    static void InitialiseLibraries();
};

/// The output of the library: weighted events to one file, from all threads
/// (locked). The file is named by /fastmc/output/file, the format follows
/// from the extension or from /fastmc/output/format.
class FmcOutput
{
  public:
    static FmcOutput& Instance();

    void Write(const FmcRecord& record);

    /// Step 5c. An event whose electrons are followed by Geant4 is kept until
    /// they are done: Defer() stores it and returns its handle; AddDeposit()
    /// adds a real energy deposit (veto: energy in an active volume outside
    /// the fiducial volume); FlushThread() writes the events of a thread, at
    /// the start of its next primary. Close() writes all.
    /// walker, startIndex and time identify the kernel call for the companions.
    long Defer(const FmcRecord& record, const std::vector<FmcSite>& localSites, int thread,
               long walker = -1, int startIndex = 0, double time = 0.);

    /// Companions. A deposit in an active volume by a particle that Geant4
    /// follows for the whole event. ancestry: the walkers it descends from,
    /// each with the number of start points that walker had when the line
    /// branched off (the largest number for the walker itself after its last
    /// start). The deposit belongs to the kernel event of walker w, start
    /// index k, as a companion unless its ancestry holds (w, b) with b > k:
    /// then it is another fate of the same particle, which the kernel event
    /// replaces.
    struct CompanionDeposit
    {
      G4ThreeVector position;
      double deposit = 0.;
      bool nuclearRecoil = false;
      bool outside = false;  ///< outside the fiducial volume
      double time = 0.;
      std::string volume;
      std::vector<std::pair<long, int>> ancestry;
    };
    void AddCompanionDeposit(int thread, const CompanionDeposit& deposit);
    void SetDeferredPath(long handle, const std::vector<FmcPathStep>& path, bool tracked = true);
    void AddDeposit(long handle, const G4ThreeVector& position, double deposit, bool veto,
                    bool nuclearRecoil = false, double time = 0.,
                    const std::string& volume = std::string());
    void FlushThread(int thread);

    /// Builds the tables of the Geant4 cross-sections for the output, once
    /// per run. Called by every thread at its first use in a run; only the
    /// first call of a run does the work (about a second).
    void BuildPhysicsTables(int run);

    /// One primary processed (with or without event). mode: kernel,
    /// analog-gamma or analog-deposits.
    void CountPrimary(const char* mode);
    /// One kernel call.
    void Count(bool eventMade, long incompleteRays = 0);
    /// A kernel call skipped by the Russian roulette (counted as a call without event).
    void CountRouletteSkip();
    /// Path statistics of the gamma kernel and the time spent in kernel calls;
    /// printed at the end of the run.
    void AddTraceStats(const FmcTraceStats& stats, double kernelSeconds);
    void Close();

  private:
    FmcOutput() = default;
    ~FmcOutput();
    void Ensure();  // open the file named in FmcConfig; caller holds the lock
    void CloseLocked();
    void WriteLocked(const FmcRecord& record);

    struct Deferred
    {
      int thread;
      FmcRecord record;  // its event pointer is set when the event is written
      FmcEvent event;
      std::vector<FmcSite> sites;  // local deposits, then the deposits from Geant4
      std::vector<FmcPathStep> path;
      std::size_t nLocal = 0;  // number of local sites; more means deposits from Geant4
      bool tracked = false;  // particles of the event were handed to Geant4
      long walker = -1;
      int startIndex = 0;
      double time = 0.;
      std::map<std::string, double> outside;  // energy outside the fiducial volume, per volume
    };
    std::map<int, std::vector<CompanionDeposit>> fCompanions;  // per thread, of the current event
    FmcPhysicsTables fPhysics;
    int fPhysicsRun = -2;
    std::map<long, Deferred> fDeferred;
    long fNextHandle = 0;

    std::unique_ptr<FmcVWriter> fWriter;
    G4String fName;
    FmcRunInfo fInfo;
    FmcTraceStats fTraceStats;
    double fKernelSeconds = 0.;
    long fEventIndex = 0;
    std::chrono::steady_clock::time_point fStart;
};

#endif
