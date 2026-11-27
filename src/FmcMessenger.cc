#include "fastmc/FmcMessenger.hh"

#include "fastmc/FmcConfig.hh"

#include "G4UIcmdWithABool.hh"
#include "G4UIdirectory.hh"

FmcMessenger::FmcMessenger()
{
  fDirectory = std::make_unique<G4UIdirectory>("/fastmc/");
  fDirectory->SetGuidance("Accelerated Monte Carlo (fastmc) settings.");

  fEnableCmd = std::make_unique<G4UIcmdWithABool>("/fastmc/enable", this);
  fEnableCmd->SetGuidance("Switch the accelerated simulation on or off.");
  fEnableCmd->SetGuidance("false = plain Geant4.");
  fEnableCmd->SetParameterName("enable", true);
  fEnableCmd->SetDefaultValue(true);
  fEnableCmd->AvailableForStates(G4State_PreInit, G4State_Idle);
}

FmcMessenger::~FmcMessenger() = default;

void FmcMessenger::SetNewValue(G4UIcommand* command, G4String value)
{
  auto& config = FmcConfig::Instance();
  if (command == fEnableCmd.get()) {
    config.enabled = G4UIcmdWithABool::GetNewBoolValue(value);
  }
}

G4String FmcMessenger::GetCurrentValue(G4UIcommand* command)
{
  const auto& config = FmcConfig::Instance();
  if (command == fEnableCmd.get()) {
    return G4UIcommand::ConvertToString(config.enabled);
  }
  return "";
}
