#include "fastmc/FmcMessenger.hh"

#include "fastmc/FmcConfig.hh"
#include "fastmc/FmcGammaPhysics.hh"
#include "fastmc/FmcPhysicsSample.hh"

#include "G4Threading.hh"

#include "G4UIcmdWithABool.hh"
#include "G4UIcmdWithADouble.hh"
#include "G4UIcmdWithAString.hh"
#include "G4UIcmdWithoutParameter.hh"
#include "G4UIcommand.hh"
#include "G4UIdirectory.hh"
#include "G4UIparameter.hh"

#include <initializer_list>
#include <memory>
#include <sstream>
#include <vector>

namespace
{
std::unique_ptr<G4UIcmdWithAString> StringCommand(const char* path, G4UImessenger* messenger,
                                                  const char* guidance, const char* parameter)
{
  auto command = std::make_unique<G4UIcmdWithAString>(path, messenger);
  command->SetGuidance(guidance);
  command->SetParameterName(parameter, false);
  command->AvailableForStates(G4State_PreInit, G4State_Idle);
  return command;
}

// Command with n lengths followed by a unit.
std::unique_ptr<G4UIcommand> LengthsCommand(const char* path, G4UImessenger* messenger,
                                            const char* guidance,
                                            std::initializer_list<const char*> names)
{
  auto command = std::make_unique<G4UIcommand>(path, messenger);
  command->SetGuidance(guidance);
  for (const char* name : names) command->SetParameter(new G4UIparameter(name, 'd', false));
  auto* unit = new G4UIparameter("unit", 's', true);
  unit->SetDefaultValue("mm");
  command->SetParameter(unit);
  command->AvailableForStates(G4State_PreInit, G4State_Idle);
  return command;
}

// Reads n numbers and a unit; returns the numbers in internal units.
std::vector<double> ReadLengths(const G4String& value, int n)
{
  std::istringstream arguments(value);
  std::vector<double> lengths(n, 0.);
  for (auto& length : lengths) arguments >> length;
  G4String unit = "mm";
  arguments >> unit;
  const double scale = G4UIcommand::ValueOf(unit);
  for (auto& length : lengths) length *= scale;
  return lengths;
}
}  // namespace

FmcMessenger::FmcMessenger()
{
  fDirectory = std::make_unique<G4UIdirectory>("/fastmc/");
  fDirectory->SetGuidance("Accelerated Monte Carlo (fastmc) settings.");

  fGammaDirectory = std::make_unique<G4UIdirectory>("/fastmc/gamma/");
  fGammaDirectory->SetGuidance("Gamma physics of the kernel.");

  fEnableCmd = std::make_unique<G4UIcmdWithABool>("/fastmc/enable", this);
  fEnableCmd->SetGuidance("Switch the accelerated simulation on or off.");
  fEnableCmd->SetGuidance("false = plain Geant4.");
  fEnableCmd->SetParameterName("enable", true);
  fEnableCmd->SetDefaultValue(true);
  fEnableCmd->AvailableForStates(G4State_PreInit, G4State_Idle);

  fXsecCmd = std::make_unique<G4UIcmdWithAString>("/fastmc/gamma/xsec", this);
  fXsecCmd->SetGuidance("Source of the gamma attenuation coefficients.");
  fXsecCmd->SetGuidance("geant4: the physics list in use (default).");
  fXsecCmd->SetGuidance("xcom: NIST XCOM table, as in the Python code (xenon only).");
  fXsecCmd->SetParameterName("source", false);
  fXsecCmd->SetCandidates("geant4 xcom");
  fXsecCmd->AvailableForStates(G4State_PreInit, G4State_Idle);

  fComptonGridCmd = std::make_unique<G4UIcmdWithAString>("/fastmc/gamma/comptonGrid", this);
  fComptonGridCmd->SetGuidance("Angular grid of the Compton cumulative distribution.");
  fComptonGridCmd->SetGuidance("accurate: logarithmic in 1 - cos(theta) (default).");
  fComptonGridCmd->SetGuidance("python: 10001 points uniform in cos(theta), as in the Python code.");
  fComptonGridCmd->SetParameterName("grid", false);
  fComptonGridCmd->SetCandidates("accurate python");
  fComptonGridCmd->AvailableForStates(G4State_PreInit, G4State_Idle);

  fDumpCmd = std::make_unique<G4UIcommand>("/fastmc/gamma/dump", this);
  fDumpCmd->SetGuidance("Write the attenuation coefficients of a material to a CSV file.");
  fDumpCmd->SetParameter(new G4UIparameter("material", 's', false));
  fDumpCmd->SetParameter(new G4UIparameter("file", 's', false));
  fDumpCmd->AvailableForStates(G4State_Idle);

  fPhysicsDirectory = std::make_unique<G4UIdirectory>("/fastmc/physics/");
  fPhysicsDirectory->SetGuidance("Physics of Geant4 for figures; does not change a run.");
  fSampleCmd = std::make_unique<G4UIcommand>("/fastmc/physics/sample", this);
  fSampleCmd->SetGuidance("Sample final states of a Geant4 neutron process to a CSV file "
                          "(own random engine; the run is not touched). Done at the start of the next run "
                          "with the kernel or the analog scorer on, for example: "
                          "/fastmc/analog/enable true, /gps/particle geantino, /run/beamOn 1.");
  for (const char* name : {"particle", "process", "material"}) {
    fSampleCmd->SetParameter(new G4UIparameter(name, 's', false));
  }
  fSampleCmd->SetParameter(new G4UIparameter("energy", 'd', false));
  fSampleCmd->SetParameter(new G4UIparameter("unit", 's', false));
  fSampleCmd->SetParameter(new G4UIparameter("n", 'i', false));
  fSampleCmd->SetParameter(new G4UIparameter("file", 's', false));
  auto* seed = new G4UIparameter("seed", 'i', true);
  seed->SetDefaultValue(20261130);
  fSampleCmd->SetParameter(seed);
  fSampleCmd->AvailableForStates(G4State_Idle);

  fActiveDirectory = std::make_unique<G4UIdirectory>("/fastmc/active/");
  fActiveDirectory->SetGuidance("Active volumes. All other volumes are passive.");
  fActiveAddCmd = StringCommand("/fastmc/active/add", this,
                                "Class a logical volume as active, by name.", "volume");
  fActivePatternCmd =
    StringCommand("/fastmc/active/addPattern", this,
                  "Class logical volumes as active by name pattern (wildcards * and ?).",
                  "pattern");
  fActiveMaterialCmd = StringCommand("/fastmc/active/addMaterial", this,
                                     "Class all volumes of a material as active.", "material");
  fActiveClearCmd = std::make_unique<G4UIcmdWithoutParameter>("/fastmc/active/clear", this);
  fActiveClearCmd->SetGuidance("Remove all active volume rules.");
  fActiveClearCmd->AvailableForStates(G4State_PreInit, G4State_Idle);

  fFvDirectory = std::make_unique<G4UIdirectory>("/fastmc/fv/");
  fFvDirectory->SetGuidance("Fiducial volume: a cylinder, a box, or any solid through /fastmc/fv/volume.");
  fFvVolumeCmd =
    StringCommand("/fastmc/fv/volume", this,
                  "Fiducial volume = solid and placement of an existing volume (placed once).",
                  "volume");
  fFvCylinderCmd = LengthsCommand("/fastmc/fv/cylinder", this,
                                  "Cylinder along z: radius, full height, centre x y z, unit.",
                                  {"radius", "height", "x", "y", "z"});
  fFvBoxCmd = LengthsCommand("/fastmc/fv/box", this,
                             "Box: full lengths in x y z, centre x y z, unit.",
                             {"dx", "dy", "dz", "x", "y", "z"});

  fOutputDirectory = std::make_unique<G4UIdirectory>("/fastmc/output/");
  fOutputDirectory->SetGuidance("Output of the weighted events.");
  fOutputFileCmd = StringCommand("/fastmc/output/file", this,
                                 "File for the weighted events. Format from the extension: "
                                 ".h5 (HDF5), .root (ROOT), other (CSV).",
                                 "file");
  fOutputFormatCmd = StringCommand("/fastmc/output/format", this,
                                   "File format, overrides the extension.", "format");
  fOutputFormatCmd->SetCandidates("hdf5 root csv");

  fWindowCmd = std::make_unique<G4UIcommand>("/fastmc/window", this);
  fWindowCmd->SetGuidance("Recoil window on the summed energy deposit in the fiducial volume.");
  fWindowCmd->SetGuidance("Gammas are sampled inside the window only, with weight p3.");
  fWindowCmd->SetParameter(new G4UIparameter("Emin", 'd', false));
  fWindowCmd->SetParameter(new G4UIparameter("Emax", 'd', false));
  auto* energyUnit = new G4UIparameter("unit", 's', true);
  energyUnit->SetDefaultValue("keV");
  fWindowCmd->SetParameter(energyUnit);
  fWindowCmd->AvailableForStates(G4State_PreInit, G4State_Idle);

  fScatteringFunctionCmd =
    std::make_unique<G4UIcmdWithABool>("/fastmc/gamma/scatteringFunction", this);
  fScatteringFunctionCmd->SetGuidance("false: free Klein-Nishina cross-section without S(x).");
  fScatteringFunctionCmd->SetGuidance("Only for comparison with Geant4 models without S(x).");
  fScatteringFunctionCmd->SetParameterName("use", false);
  fScatteringFunctionCmd->AvailableForStates(G4State_PreInit, G4State_Idle);

  fDopplerCmd = std::make_unique<G4UIcmdWithABool>("/fastmc/gamma/doppler", this);
  fDopplerCmd->SetGuidance("Shell binding and Doppler broadening in Compton scattering.");
  fDopplerCmd->SetGuidance("false (default): deposit fixed by the angle, the method of the paper.");
  fDopplerCmd->SetParameterName("use", true);
  fDopplerCmd->SetDefaultValue(true);
  fDopplerCmd->AvailableForStates(G4State_PreInit, G4State_Idle);

  fRayleighCutCmd = std::make_unique<G4UIcmdWithADouble>("/fastmc/gamma/rayleighCut", this);
  fRayleighCutCmd->SetGuidance("With /fastmc/gamma/rayleigh: no more Rayleigh scatters are drawn on a");
  fRayleighCutCmd->SetGuidance("photon path once the optical depth of the other processes in active");
  fRayleighCutCmd->SetGuidance("volumes passes this value; the path goes on straight. Changes the result");
  fRayleighCutCmd->SetGuidance("by at most exp(-cut) per kernel call. Default 50; 0 = no cut.");
  fRayleighCutCmd->SetParameterName("tau", false);
  fRayleighCutCmd->SetRange("tau >= 0");
  fRayleighCutCmd->AvailableForStates(G4State_PreInit, G4State_Idle);

  fRayleighCmd = std::make_unique<G4UIcmdWithABool>("/fastmc/gamma/rayleigh", this);
  fRayleighCmd->SetGuidance("Rayleigh scattering followed on the photon path of the kernel.");
  fRayleighCmd->SetGuidance("false (default): no Rayleigh scattering, the method of the paper.");
  fRayleighCmd->SetParameterName("use", true);
  fRayleighCmd->SetDefaultValue(true);
  fRayleighCmd->AvailableForStates(G4State_PreInit, G4State_Idle);

  fTrackElectronsCmd = std::make_unique<G4UIcmdWithABool>("/fastmc/gamma/trackElectrons", this);
  fTrackElectronsCmd->SetGuidance("Hand electrons above the threshold, and all positrons, made at");
  fTrackElectronsCmd->SetGuidance("the forced interactions to Geant4 (bremsstrahlung, annihilation).");
  fTrackElectronsCmd->SetGuidance("false (default): every deposit local, the method of the paper.");
  fTrackElectronsCmd->SetParameterName("use", true);
  fTrackElectronsCmd->SetDefaultValue(true);
  fTrackElectronsCmd->AvailableForStates(G4State_PreInit, G4State_Idle);
  auto energyCommand = [this](const char* path, const char* guidance) {
    auto command = std::make_unique<G4UIcommand>(path, this);
    command->SetGuidance(guidance);
    command->SetParameter(new G4UIparameter("energy", 'd', false));
    auto* unit = new G4UIparameter("unit", 's', true);
    unit->SetDefaultValue("keV");
    command->SetParameter(unit);
    command->AvailableForStates(G4State_PreInit, G4State_Idle);
    return command;
  };
  fElectronThresholdCmd = energyCommand("/fastmc/gamma/electronThreshold",
                                        "Kinetic energy above which an electron is followed.");
  fWindowMarginCmd = energyCommand("/fastmc/windowMargin",
                                   "With trackElectrons: the kernel samples up to Emax + margin.");

  fRouletteDirectory = std::make_unique<G4UIdirectory>("/fastmc/roulette/");
  fRouletteDirectory->SetGuidance("Russian roulette on kernel calls.");
  fRouletteCmd = std::make_unique<G4UIcmdWithABool>("/fastmc/roulette/use", this);
  fRouletteCmd->SetGuidance("Russian roulette on kernel calls from start points whose events");
  fRouletteCmd->SetGuidance("can only have a small weight (walker weight x p1 below the threshold).");
  fRouletteCmd->SetGuidance("Such a start point is kept with probability q, its events get 1/q (pRoulette).");
  fRouletteCmd->SetGuidance("false (default): every start point runs the kernel.");
  fRouletteCmd->SetParameterName("use", true);
  fRouletteCmd->SetDefaultValue(true);
  fRouletteCmd->AvailableForStates(G4State_PreInit, G4State_Idle);

  fRouletteThresholdCmd =
    std::make_unique<G4UIcmdWithADouble>("/fastmc/roulette/threshold", this);
  fRouletteThresholdCmd->SetGuidance("Upper bound of the event weight below which the roulette is played.");
  fRouletteThresholdCmd->SetParameterName("weight", false);
  fRouletteThresholdCmd->SetRange("weight >= 0");
  fRouletteThresholdCmd->AvailableForStates(G4State_PreInit, G4State_Idle);

  fRouletteSurvivalCmd = std::make_unique<G4UIcmdWithADouble>("/fastmc/roulette/survival", this);
  fRouletteSurvivalCmd->SetGuidance("Probability q that a start point below the threshold is kept.");
  fRouletteSurvivalCmd->SetParameterName("q", false);
  fRouletteSurvivalCmd->SetRange("q > 0 && q <= 1");
  fRouletteSurvivalCmd->AvailableForStates(G4State_PreInit, G4State_Idle);

  fPassiveScattersCmd = std::make_unique<G4UIcmdWithABool>("/fastmc/passiveScatters", this);
  fPassiveScattersCmd->SetGuidance("true (default): the particle is followed by Geant4 through the");
  fPassiveScattersCmd->SetGuidance("passive materials and the kernel is started after every scatter there.");
  fPassiveScattersCmd->SetGuidance("false: kernel at the emission point only (pure kernel mode).");
  fPassiveScattersCmd->SetParameterName("use", true);
  fPassiveScattersCmd->SetDefaultValue(true);
  fPassiveScattersCmd->AvailableForStates(G4State_PreInit, G4State_Idle);
  fPassiveSecondariesCmd = std::make_unique<G4UIcmdWithABool>("/fastmc/passiveSecondaries", this);
  fPassiveSecondariesCmd->SetGuidance("true (default): gammas made in passive materials by secondary");
  fPassiveSecondariesCmd->SetGuidance("particles (fluorescence, bremsstrahlung, annihilation) start the kernel too.");
  fPassiveSecondariesCmd->SetParameterName("use", true);
  fPassiveSecondariesCmd->SetDefaultValue(true);
  fPassiveSecondariesCmd->AvailableForStates(G4State_PreInit, G4State_Idle);

  fAnalogDirectory = std::make_unique<G4UIdirectory>("/fastmc/analog/");
  fAnalogDirectory->SetGuidance("Plain Geant4 reference mode, output in the format of the kernel.");
  fAnalogEnableCmd = std::make_unique<G4UIcmdWithABool>("/fastmc/analog/enable", this);
  fAnalogEnableCmd->SetGuidance("Write the events of a plain Geant4 run (needs /fastmc/enable false).");
  fAnalogEnableCmd->SetParameterName("enable", true);
  fAnalogEnableCmd->SetDefaultValue(true);
  fAnalogEnableCmd->AvailableForStates(G4State_PreInit, G4State_Idle);
  fAnalogModeCmd = StringCommand("/fastmc/analog/mode", this,
                                 "gamma: sites are the interactions of the primary gamma. "
                                 "deposits: real energy deposits, clustered.",
                                 "mode");
  fAnalogModeCmd->SetCandidates("gamma deposits neutron");

  fNeutronSecondariesCmd =
    std::make_unique<G4UIcmdWithABool>("/fastmc/neutron/secondaries", this);
  fNeutronSecondariesCmd->SetGuidance(
    "Gammas, electrons and further neutrons of a forced neutron interaction are followed by "
    "Geant4. false: dropped.");
  fNeutronSecondariesCmd->SetParameterName("use", true);
  fNeutronSecondariesCmd->SetDefaultValue(true);
  fNeutronSecondariesCmd->AvailableForStates(G4State_PreInit, G4State_Idle);

  fNeutronForceElasticCmd =
    std::make_unique<G4UIcmdWithABool>("/fastmc/neutron/forceElastic", this);
  fNeutronForceElasticCmd->SetGuidance(
    "Every forced neutron interaction is elastic; the elastic fraction is the weight p3.");
  fNeutronForceElasticCmd->SetParameterName("use", true);
  fNeutronForceElasticCmd->SetDefaultValue(true);
  fNeutronForceElasticCmd->AvailableForStates(G4State_PreInit, G4State_Idle);

  fNeutronMinEnergyCmd = LengthsCommand("/fastmc/neutron/minEnergy", this,
                                        "No kernel call for a neutron below this energy.",
                                        {"energy"});
  fFollowOutCmd = StringCommand("/fastmc/followOut", this,
                                "Particle after the last forced interaction followed by Geant4 "
                                "from the exit of the active volume: none, neutron, all.",
                                "which");
  fFollowOutCmd->SetCandidates("none neutron all");

  fCompanionsCmd = StringCommand(
    "/fastmc/companions", this,
    "Every particle of the event is followed by Geant4 into the active volumes; its deposits "
    "veto the kernel events of the other particles or are added to them as sites. "
    "true, false, or auto: on for events whose primary particles include a neutron.",
    "use");
  fCompanionsCmd->SetCandidates("true false auto");
  fClusterSitesCmd = std::make_unique<G4UIcmdWithABool>("/fastmc/clusterSites", this);
  fClusterSitesCmd->SetGuidance(
    "Cluster the sites of every kernel event with /fastmc/analog/clusterRadius.");
  fClusterSitesCmd->SetParameterName("use", true);
  fClusterSitesCmd->SetDefaultValue(true);
  fClusterSitesCmd->AvailableForStates(G4State_PreInit, G4State_Idle);
  fCompanionWindowCmd = LengthsCommand("/fastmc/companionWindow", this,
                                       "Deposits of followed particles count for an event only "
                                       "within this time of it.",
                                       {"time"});
  fVetoThresholdCmd = StringCommand("/fastmc/vetoThreshold", this,
                                    "Energy in an active volume outside the fiducial volume "
                                    "that vetoes an event: E unit [logical volume name].",
                                    "value");
  fAnalogRadiusCmd = LengthsCommand("/fastmc/analog/clusterRadius", this,
                                    "Deposits closer than this radius form one site.", {"radius"});

  fNScatterCmd = StringCommand("/fastmc/nscatter", this,
                               "Numbers of forced interactions in the fiducial volume, for "
                               "example: 1 2 3. One weighted event per number and start point.",
                               "list");
}

FmcMessenger::~FmcMessenger() = default;

void FmcMessenger::SetNewValue(G4UIcommand* command, G4String value)
{
  auto& config = FmcConfig::Instance();
  if (command == fEnableCmd.get()) {
    config.enabled = G4UIcmdWithABool::GetNewBoolValue(value);
  }
  else if (command == fXsecCmd.get()) {
    config.gammaXcom = (value == "xcom");
  }
  else if (command == fComptonGridCmd.get()) {
    config.comptonPythonGrid = (value == "python");
  }
  else if (command == fDumpCmd.get()) {
    std::istringstream arguments(value);
    G4String material, file;
    arguments >> material >> file;
    auto& physics = FmcGammaPhysics::Instance();
    physics.Build(config.gammaXcom ? FmcGammaPhysics::Source::Xcom
                                   : FmcGammaPhysics::Source::Geant4);
    physics.Dump(material, file);
  }
  else if (command == fSampleCmd.get()) {
    std::istringstream arguments(value);
    G4String particle, process, material, unit, file;
    double energy = 0.;
    long n = 0, seed = 20261130;
    arguments >> particle >> process >> material >> energy >> unit >> n >> file >> seed;
    if (particle != "neutron") {
      G4Exception("FmcMessenger", "fastmc092", JustWarning,
                  "/fastmc/physics/sample: only neutron for now");
    }
    else {
      FmcRequestSample(process, material, energy * G4UIcommand::ValueOf(unit), n, file, seed);
      G4cout << "/fastmc/physics/sample: done at the start of the next run" << G4endl;
    }
  }
  else if (command == fActiveAddCmd.get()) {
    config.activeNames.push_back(config.ResolveVolumeName(value));
  }
  else if (command == fActivePatternCmd.get()) {
    config.activePatterns.push_back(value);
  }
  else if (command == fActiveMaterialCmd.get()) {
    config.activeMaterials.push_back(value);
  }
  else if (command == fActiveClearCmd.get()) {
    config.activeNames.clear();
    config.activePatterns.clear();
    config.activeMaterials.clear();
  }
  else if (command == fWindowCmd.get()) {
    const auto v = ReadLengths(value, 2);  // two numbers and a unit
    config.windowMin = v[0];
    config.windowMax = v[1];
  }
  else if (command == fScatteringFunctionCmd.get()) {
    config.scatteringFunction = G4UIcmdWithABool::GetNewBoolValue(value);
  }
  else if (command == fRouletteCmd.get()) {
    config.roulette = G4UIcmdWithABool::GetNewBoolValue(value);
  }
  else if (command == fRouletteThresholdCmd.get()) {
    config.rouletteThreshold = G4UIcmdWithADouble::GetNewDoubleValue(value);
  }
  else if (command == fRouletteSurvivalCmd.get()) {
    config.rouletteSurvival = G4UIcmdWithADouble::GetNewDoubleValue(value);
  }
  else if (command == fRayleighCutCmd.get()) {
    config.rayleighCut = G4UIcmdWithADouble::GetNewDoubleValue(value);
  }
  else if (command == fRayleighCmd.get()) {
    config.rayleigh = G4UIcmdWithABool::GetNewBoolValue(value);
  }
  else if (command == fDopplerCmd.get()) {
    config.doppler = G4UIcmdWithABool::GetNewBoolValue(value);
  }
  else if (command == fTrackElectronsCmd.get()) {
    config.trackElectrons = G4UIcmdWithABool::GetNewBoolValue(value);
  }
  else if (command == fElectronThresholdCmd.get()) {
    config.electronThreshold = ReadLengths(value, 1)[0];
  }
  else if (command == fWindowMarginCmd.get()) {
    config.windowMargin = ReadLengths(value, 1)[0];
  }
  else if (command == fPassiveScattersCmd.get()) {
    config.passiveScatters = G4UIcmdWithABool::GetNewBoolValue(value);
  }
  else if (command == fPassiveSecondariesCmd.get()) {
    config.passiveSecondaries = G4UIcmdWithABool::GetNewBoolValue(value);
  }
  else if (command == fAnalogEnableCmd.get()) {
    config.analogEnabled = G4UIcmdWithABool::GetNewBoolValue(value);
  }
  else if (command == fAnalogModeCmd.get()) {
    config.analogGammaMode = (value == "gamma");
    config.analogNeutronMode = (value == "neutron");
  }
  else if (command == fNeutronSecondariesCmd.get()) {
    config.neutronSecondaries = G4UIcmdWithABool::GetNewBoolValue(value);
  }
  else if (command == fNeutronForceElasticCmd.get()) {
    config.neutronForceElastic = G4UIcmdWithABool::GetNewBoolValue(value);
  }
  else if (command == fNeutronMinEnergyCmd.get()) {
    config.neutronMinEnergy = ReadLengths(value, 1)[0];
  }
  else if (command == fFollowOutCmd.get()) {
    config.followOut = value;
  }
  else if (command == fClusterSitesCmd.get()) {
    config.clusterSites = G4UIcmdWithABool::GetNewBoolValue(value);
  }
  else if (command == fCompanionsCmd.get()) {
    config.companions = value;
  }
  else if (command == fCompanionWindowCmd.get()) {
    config.companionWindow = ReadLengths(value, 1)[0];
  }
  else if (command == fVetoThresholdCmd.get()) {
    std::istringstream arguments(value);
    double energy = 0.;
    G4String unit = "keV", volume;
    arguments >> energy >> unit >> volume;
    energy *= G4UIcommand::ValueOf(unit);
    if (volume.empty()) {
      config.vetoThreshold = energy;
    }
    else {
      config.vetoThresholds[config.ResolveVolumeName(volume)] = energy;
    }
  }
  else if (command == fAnalogRadiusCmd.get()) {
    config.analogClusterRadius = ReadLengths(value, 1)[0];
  }
  else if (command == fNScatterCmd.get()) {
    std::istringstream arguments(value);
    std::vector<int> list;
    for (int n = 0; arguments >> n;) {
      if (n > 0) list.push_back(n);
    }
    if (!list.empty()) config.nScatter = list;
  }
  else if (command == fOutputFileCmd.get()) {
    config.outputFile = value;
  }
  else if (command == fOutputFormatCmd.get()) {
    config.outputFormat = value;
  }
  else if (command == fFvVolumeCmd.get()) {
    config.fvShape = FmcConfig::FvShape::Volume;
    config.fvVolume = config.ResolveVolumeName(value);
  }
  else if (command == fFvCylinderCmd.get()) {
    const auto v = ReadLengths(value, 5);
    config.fvShape = FmcConfig::FvShape::Cylinder;
    config.fvSize[0] = v[0];
    config.fvSize[1] = v[1];
    config.fvSize[2] = 0.;
    config.fvPosition = G4ThreeVector(v[2], v[3], v[4]);
  }
  else if (command == fFvBoxCmd.get()) {
    const auto v = ReadLengths(value, 6);
    config.fvShape = FmcConfig::FvShape::Box;
    config.fvSize[0] = v[0];
    config.fvSize[1] = v[1];
    config.fvSize[2] = v[2];
    config.fvPosition = G4ThreeVector(v[3], v[4], v[5]);
  }
}

G4String FmcMessenger::GetCurrentValue(G4UIcommand* command)
{
  const auto& config = FmcConfig::Instance();
  if (command == fEnableCmd.get()) return G4UIcommand::ConvertToString(config.enabled);
  if (command == fXsecCmd.get()) return config.gammaXcom ? "xcom" : "geant4";
  if (command == fComptonGridCmd.get()) return config.comptonPythonGrid ? "python" : "accurate";
  return "";
}
