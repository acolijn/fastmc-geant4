#include "fastmc/FmcMessenger.hh"

#include "fastmc/FmcConfig.hh"
#include "fastmc/FmcGammaPhysics.hh"

#include "G4UIcmdWithABool.hh"
#include "G4UIcmdWithAString.hh"
#include "G4UIcommand.hh"
#include "G4UIdirectory.hh"
#include "G4UIparameter.hh"

#include <sstream>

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
}

G4String FmcMessenger::GetCurrentValue(G4UIcommand* command)
{
  const auto& config = FmcConfig::Instance();
  if (command == fEnableCmd.get()) return G4UIcommand::ConvertToString(config.enabled);
  if (command == fXsecCmd.get()) return config.gammaXcom ? "xcom" : "geant4";
  if (command == fComptonGridCmd.get()) return config.comptonPythonGrid ? "python" : "accurate";
  return "";
}
