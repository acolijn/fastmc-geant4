#ifndef FASTMC_FMCCONFIG_HH
#define FASTMC_FMCCONFIG_HH

/// Run configuration of the fastmc library.
///
/// The values are set on the master thread through the macro commands of
/// FmcMessenger before the run starts, and are read-only during the run.
#include "G4String.hh"
#include "G4ThreeVector.hh"

#include <vector>

class FmcConfig
{
  public:
    static FmcConfig& Instance();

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
    /// Any other solid: build an FmcFiducial in code.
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

  private:
    FmcConfig() = default;
    FmcConfig(const FmcConfig&) = delete;
    FmcConfig& operator=(const FmcConfig&) = delete;
};

#endif
