#ifndef FASTMC_FMCANALOGSCORER_HH
#define FASTMC_FMCANALOGSCORER_HH

#include "fastmc/FmcKernel.hh"
#include "fastmc/FmcRayTracer.hh"

#include <map>
#include <memory>
#include <string>
#include <vector>

class FmcFiducial;
class G4Event;
class G4Step;

/// Plain Geant4 reference: writes the events of an ordinary Geant4 run in the
/// format of the kernel, with weight 1, so that both can be analysed with the
/// same selection. Used to validate the kernel and to measure the gain.
///
/// An event is written if it has energy in the fiducial volume and nothing in
/// an active volume outside it. This is the selection the kernel makes.
/// Fiducial volume and active volumes are those of the /fastmc/ commands.
///
/// Two modes (/fastmc/analog/mode):
///   gamma    : the interactions of the primary gamma are the sites (Compton
///              scatter, photoelectric absorption, pair production), the
///              deposit of a site is the energy lost by the gamma there.
///              Secondary particles are stopped at once. This is the physics
///              of the kernel: every deposit local.
///   deposits : all real energy deposits of the event, of all particles,
///              grouped into sites: deposits closer than the cluster radius
///              (/fastmc/analog/clusterRadius, default 3 mm) form one site.
///
/// The scorer does not hook itself into Geant4. The application calls it from
/// its own actions, one scorer per thread:
///
///   BeginOfEventAction: scorer.BeginOfEvent();
///   UserSteppingAction: scorer.Step(step);
///   EndOfEventAction:   scorer.EndOfEvent(event);
///
/// With a recoil window (/fastmc/window) only events with a summed deposit
/// inside the window are written.
///
/// An event that can no longer pass (deposit in an active volume outside the
/// fiducial volume, or summed deposit above the window) is aborted to save time.
class FmcAnalogScorer
{
  public:
    FmcAnalogScorer();
    ~FmcAnalogScorer();

    /// true if /fastmc/analog/enable is set and the kernel is off.
    static bool IsActive();

    void BeginOfEvent();
    void Step(const G4Step* step);
    void EndOfEvent(const G4Event* event);

    /// Groups deposits into sites: in order of energy, each deposit joins the
    /// first site within the radius (energy-weighted position) or starts one.
    static void Cluster(std::vector<FmcSite>& deposits, double radius);

  private:
    void Initialise();

    std::unique_ptr<FmcFiducial> fFiducial;
    FmcVolumeRules fRules;
    bool fInitialised = false;
    int fRunId = -1;
    bool fOutside = false;  // the event cannot pass any more
    std::map<std::string, double> fOutsideEnergy;  // per volume, outside the fiducial volume
    double fDeposit = 0.;  // summed deposit in the fiducial volume
    FmcEvent fEvent;
};

#endif
