#ifndef FASTMC_FMCCONFIG_HH
#define FASTMC_FMCCONFIG_HH

/// Run configuration of the fastmc library.
///
/// The values are set on the master thread through the macro commands of
/// FmcMessenger before the run starts, and are read-only during the run.
#include "G4String.hh"
#include "G4SystemOfUnits.hh"
#include "G4ThreeVector.hh"

#include <map>
#include <string>
#include <vector>

class FmcConfig
{
  public:
    static FmcConfig& Instance();

    /// Old names of volumes, for macros written before a geometry renamed
    /// them, for example AddVolumeAlias("LXe", "Target"). The commands that
    /// take a volume name (/fastmc/active/add, /fastmc/fv/volume,
    /// /fastmc/veto/threshold) translate an old name, with a warning.
    void AddVolumeAlias(const G4String& oldName, const G4String& newName);
    /// The name itself, or its new name if it is an old one (with a warning).
    G4String ResolveVolumeName(const G4String& name) const;
    std::map<G4String, G4String> volumeAliases;

    /// Master switch. false = plain Geant4, the library does nothing.
    bool enabled = false;

    /// Attenuation coefficients from the NIST XCOM table instead of Geant4,
    /// where a table exists. For comparison with the Python code.
    bool gammaXcom = false;

    /// Compton cumulative distribution on the angular grid of the Python code
    /// (10001 points uniform in cos theta) instead of the accurate grid.
    /// For comparison with the Python code only.
    bool comptonPythonGrid = false;

    /// false: Compton scattering with the free Klein-Nishina cross-section,
    /// without the scattering function S(x). Only for comparison with Geant4
    /// models that have no scattering function.
    bool scatteringFunction = true;

    /// Plain Geant4 reference mode (FmcAnalogScorer), used when enabled is false.
    bool analogEnabled = false;
    bool analogGammaMode = true;  ///< true: gamma interactions; false: real deposits, clustered
    double analogClusterRadius = 3.;  ///< mm

    /// Active volumes: by logical volume name, by name pattern (wildcards
    /// * and ?), by material name. Everything else is passive.
    std::vector<G4String> activeNames;
    std::vector<G4String> activePatterns;
    std::vector<G4String> activeMaterials;

    /// Fiducial volume. Volume: solid and placement of an existing volume.
    /// Cylinder (axis along z): fvSize = radius, full height.
    /// Box: fvSize = full lengths in x, y, z. fvPosition = centre, world frame.
    /// Any other solid: place it as a volume (for example a daughter of the target material) and use Volume.
    enum class FvShape { None, Volume, Cylinder, Box };
    FvShape fvShape = FvShape::None;
    G4String fvVolume;
    double fvSize[3] = {0., 0., 0.};
    G4ThreeVector fvPosition;

    /// Recoil window on the summed deposit in the fiducial volume (gammas).
    double windowMin = 0.;
    double windowMax = 1e99;  ///< no upper limit

    /// Numbers of forced interactions in the fiducial volume. The kernel makes
    /// one weighted event per entry from every start point.
    std::vector<int> nScatter = {1};

    /// Output file of the weighted events. Empty = no output. The format
    /// follows from the extension (.h5, .root, other = CSV) unless outputFormat
    /// is set to hdf5, root or csv.
    G4String outputFile = "fastmc_events.h5";
    G4String outputFormat;

    /// Shell binding and Doppler broadening in Compton scattering (step 5a).
    bool doppler = false;

    /// Rayleigh scattering followed on the photon path of the kernel.
    bool rayleigh = false;
    /// With rayleigh: optical depth (other processes, active volumes) after
    /// which no more Rayleigh scatters are drawn on a path. 0 = no cut.
    double rayleighCut = 50.;

    /// Neutrons. Below neutronMinEnergy the kernel is not called for a neutron
    /// (it cannot make a recoil of interest); Geant4 still follows it.
    double neutronMinEnergy = 10. * CLHEP::keV;
    /// Gammas, electrons and further neutrons of a forced neutron interaction
    /// are handed to Geant4. false: they are dropped (matched comparisons).
    bool neutronSecondaries = true;
    /// Every forced interaction is elastic, with the elastic fraction as weight p3.
    bool neutronForceElastic = false;

    /// Follow-out: the particle after the last forced interaction is followed
    /// by Geant4 from the point where it leaves the active volume; a later
    /// deposit in an active volume vetoes the event or adds a site.
    /// none, neutron (default), all.
    G4String followOut = "neutron";

    /// Plain Geant4 reference: sites are the interactions of the primary neutron.
    bool analogNeutronMode = false;

    /// Companions: every particle of the event is also followed by Geant4
    /// into the active volumes. What it deposits there vetoes the kernel
    /// events of the other particles of the event (outside the fiducial
    /// volume) or is added to them as a site (inside), if it comes within
    /// companionWindow of the event.
    /// true, false, or auto (default): on for events whose primary particles
    /// include a neutron, off otherwise. A neutron makes gammas in the passive
    /// materials that veto its own events; without the option the neutron
    /// rate is 15 to 20 % too high in a shielded detector.
    G4String companions = "auto";
    double companionWindow = 1. * CLHEP::ms;

    /// Energy in an active volume outside the fiducial volume vetoes an event
    /// if the sum in that volume is above the threshold. Applies to the
    /// deposits of particles followed by Geant4. Default for all volumes, and
    /// values per logical volume name.
    double vetoThreshold = 0.;
    std::map<std::string, double> vetoThresholds;

    /// The sites of every kernel event are clustered with analogClusterRadius,
    /// as the deposits of plain Geant4 are: two interactions closer than the
    /// radius are one site. Default false: one site per forced interaction.
    /// Events with deposits from Geant4 are always clustered.
    bool clusterSites = false;

    /// Electrons above electronThreshold (and all positrons) made at the forced
    /// interactions are handed to Geant4 as real tracks (step 5c). With the
    /// option on, the kernel samples up to windowMax + windowMargin.
    bool trackElectrons = false;
    double electronThreshold = 0.2;  ///< MeV
    double windowMargin = 0.;

    /// Kernel also started after scatters of the walker in passive materials (step 6).
    bool passiveScatters = true;
    /// With passiveScatters: gammas made by secondary particles of the walker
    /// in passive materials (fluorescence, bremsstrahlung, annihilation) also
    /// start the kernel.
    bool passiveSecondaries = true;

    /// Russian roulette on kernel calls (option, default off). The first ray
    /// of a start point gives the upper bound walker weight x p1 of the
    /// weight of its events. Below rouletteThreshold the kernel runs with
    /// probability rouletteSurvival (q) and its events get the factor 1/q
    /// (pRoulette); otherwise no events are made from that start point.
    bool roulette = false;
    double rouletteThreshold = 1e-12;
    double rouletteSurvival = 0.1;

  private:
    FmcConfig() = default;
    FmcConfig(const FmcConfig&) = delete;
    FmcConfig& operator=(const FmcConfig&) = delete;
};

#endif
