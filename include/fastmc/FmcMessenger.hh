#ifndef FASTMC_FMCMESSENGER_HH
#define FASTMC_FMCMESSENGER_HH

#include "G4UImessenger.hh"

#include <memory>

class G4UIdirectory;
class G4UIcommand;
class G4UIcmdWithABool;
class G4UIcmdWithADouble;
class G4UIcmdWithAString;
class G4UIcmdWithoutParameter;

/// Macro commands under /fastmc/. They write into FmcConfig.
///
///   /fastmc/enable <bool>                 master switch
///   /fastmc/gamma/xsec geant4|xcom        source of the attenuation coefficients
///   /fastmc/gamma/comptonGrid accurate|python
///   /fastmc/gamma/dump <material> <file>  write attenuation coefficients to CSV
///   /fastmc/physics/sample neutron <process> <material> <E> <unit> <n> <file> [seed]
///                                         final states of a Geant4 neutron process to CSV
///   /fastmc/active/add <logical volume>   active volume by name
///   /fastmc/active/addPattern <pattern>   active volumes by name pattern (* and ?)
///   /fastmc/active/addMaterial <material> active volumes by material
///   /fastmc/active/clear
///   /fastmc/fv/volume <volume name>       fiducial volume = an existing volume
///   /fastmc/fv/cylinder <radius> <height> <x> <y> <z> <unit>   axis along z
///   /fastmc/fv/box <dx> <dy> <dz> <x> <y> <z> <unit>           full lengths
///   /fastmc/output/file <name>            file of the weighted events (.h5, .root or .csv)
///   /fastmc/output/format hdf5|root|csv   overrides the file extension
///   /fastmc/gamma/scatteringFunction <bool>   false = free Klein-Nishina (comparison only)
///   /fastmc/gamma/doppler <bool>          shell binding and Doppler broadening (default false)
///   /fastmc/gamma/rayleigh <bool>         Rayleigh scattering on the photon path (default false)
///   /fastmc/neutron/minEnergy E unit      no kernel call for neutrons below E (default 10 keV)
///   /fastmc/neutron/secondaries <bool>    particles of a forced interaction to Geant4 (default true)
///   /fastmc/neutron/forceElastic <bool>   forced interactions elastic, with weight (default false)
///   /fastmc/followOut none|neutron|all    particle after the last interaction followed by Geant4
///   /fastmc/clusterSites <bool>           sites of kernel events clustered as plain Geant4 deposits
///   /fastmc/companions true|false|auto    other particles of the event veto or add sites
///                                         (default auto: on for events with a primary neutron)
///   /fastmc/companionWindow t unit        time window for companions and followed particles (1 ms)
///   /fastmc/vetoThreshold E unit [volume] energy outside the FV that vetoes, for all or one volume
///   /fastmc/gamma/trackElectrons <bool>   electrons above the threshold followed by Geant4
///   /fastmc/gamma/electronThreshold <E> <unit>   default 200 keV
///   /fastmc/windowMargin <E> <unit>       extra sampling range above Emax with trackElectrons
///   /fastmc/passiveScatters <bool>        kernel also after scatters in passive materials (default true)
///   /fastmc/passiveSecondaries <bool>     also for gammas made by secondaries there (default true)
///   /fastmc/analog/enable <bool>          plain Geant4 reference mode (kernel off)
///   /fastmc/analog/mode gamma|deposits    sites = gamma interactions, or clustered real deposits
///   /fastmc/analog/clusterRadius <r> <unit>
///   /fastmc/window <Emin> <Emax> <unit>   recoil window on the summed deposit in the FV
///   /fastmc/nscatter <n> [<n> ...]        numbers of forced interactions in the FV
class FmcMessenger : public G4UImessenger
{
  public:
    FmcMessenger();
    ~FmcMessenger() override;

    void SetNewValue(G4UIcommand* command, G4String value) override;
    G4String GetCurrentValue(G4UIcommand* command) override;

  private:
    std::unique_ptr<G4UIdirectory> fDirectory;
    std::unique_ptr<G4UIdirectory> fGammaDirectory;
    std::unique_ptr<G4UIcmdWithABool> fEnableCmd;
    std::unique_ptr<G4UIcmdWithAString> fXsecCmd;
    std::unique_ptr<G4UIcmdWithAString> fComptonGridCmd;
    std::unique_ptr<G4UIcommand> fDumpCmd;
    std::unique_ptr<G4UIdirectory> fPhysicsDirectory;
    std::unique_ptr<G4UIcommand> fSampleCmd;
    std::unique_ptr<G4UIdirectory> fActiveDirectory;
    std::unique_ptr<G4UIcmdWithAString> fActiveAddCmd;
    std::unique_ptr<G4UIcmdWithAString> fActivePatternCmd;
    std::unique_ptr<G4UIcmdWithAString> fActiveMaterialCmd;
    std::unique_ptr<G4UIcmdWithoutParameter> fActiveClearCmd;
    std::unique_ptr<G4UIdirectory> fFvDirectory;
    std::unique_ptr<G4UIcmdWithAString> fFvVolumeCmd;
    std::unique_ptr<G4UIcommand> fFvCylinderCmd;
    std::unique_ptr<G4UIcommand> fFvBoxCmd;
    std::unique_ptr<G4UIdirectory> fOutputDirectory;
    std::unique_ptr<G4UIcmdWithAString> fOutputFileCmd;
    std::unique_ptr<G4UIcmdWithAString> fOutputFormatCmd;
    std::unique_ptr<G4UIcommand> fWindowCmd;
    std::unique_ptr<G4UIcmdWithABool> fScatteringFunctionCmd;
    std::unique_ptr<G4UIcmdWithABool> fDopplerCmd;
    std::unique_ptr<G4UIcmdWithABool> fRayleighCmd;
    std::unique_ptr<G4UIcmdWithADouble> fRayleighCutCmd;
    std::unique_ptr<G4UIcmdWithABool> fNeutronSecondariesCmd;
    std::unique_ptr<G4UIcmdWithAString> fCompanionsCmd;
    std::unique_ptr<G4UIcmdWithABool> fClusterSitesCmd;
    std::unique_ptr<G4UIcommand> fCompanionWindowCmd;
    std::unique_ptr<G4UIcmdWithAString> fVetoThresholdCmd;
    std::unique_ptr<G4UIcmdWithABool> fNeutronForceElasticCmd;
    std::unique_ptr<G4UIcommand> fNeutronMinEnergyCmd;
    std::unique_ptr<G4UIcmdWithAString> fFollowOutCmd;
    std::unique_ptr<G4UIcmdWithABool> fPassiveScattersCmd;
    std::unique_ptr<G4UIcmdWithABool> fPassiveSecondariesCmd;
    std::unique_ptr<G4UIcmdWithABool> fTrackElectronsCmd;
    std::unique_ptr<G4UIcommand> fElectronThresholdCmd;
    std::unique_ptr<G4UIcommand> fWindowMarginCmd;
    std::unique_ptr<G4UIcmdWithABool> fRouletteCmd;
    std::unique_ptr<G4UIcmdWithADouble> fRouletteThresholdCmd;
    std::unique_ptr<G4UIcmdWithADouble> fRouletteSurvivalCmd;
    std::unique_ptr<G4UIdirectory> fAnalogDirectory;
    std::unique_ptr<G4UIdirectory> fRouletteDirectory;
    std::unique_ptr<G4UIcmdWithABool> fAnalogEnableCmd;
    std::unique_ptr<G4UIcmdWithAString> fAnalogModeCmd;
    std::unique_ptr<G4UIcommand> fAnalogRadiusCmd;
    std::unique_ptr<G4UIcmdWithAString> fNScatterCmd;
};

#endif
