#include "Application.hh"

#include "DetectorConstruction.hh"

#include "fastmc/FmcPhysics.hh"

#include "G4EmLivermorePhysics.hh"
#include "G4EmPenelopePhysics.hh"
#include "G4EmStandardPhysics.hh"
#include "G4EmStandardPhysics_option3.hh"
#include "G4EmStandardPhysics_option4.hh"
#include "G4RunManagerFactory.hh"
#include "G4UIExecutive.hh"
#include "G4UImanager.hh"
#include "Shielding.hh"

#include <memory>
#include <string>

int RunApplication(int argc, char** argv, G4VUserActionInitialization* actions)
{
  std::unique_ptr<G4UIExecutive> ui;
  if (argc == 1) ui = std::make_unique<G4UIExecutive>(argc, argv, "tcsh");

  std::unique_ptr<G4RunManager> runManager(
    G4RunManagerFactory::CreateRunManager(G4RunManagerType::Default));

  runManager->SetUserInitialization(new DetectorConstruction);

  // Neutrons: high-precision data (Shielding). Gammas: Livermore models, which
  // include the scattering function in Compton scattering.
  auto* physicsList = new Shielding(0);
  const std::string em = argc > 2 ? argv[2] : "livermore";
  if (em == "livermore") {
    physicsList->ReplacePhysics(new G4EmLivermorePhysics(0));
  }
  else if (em == "option4") {
    physicsList->ReplacePhysics(new G4EmStandardPhysics_option4(0));
  }
  else if (em == "penelope") {
    physicsList->ReplacePhysics(new G4EmPenelopePhysics(0));
  }
  else if (em == "option3") {
    physicsList->ReplacePhysics(new G4EmStandardPhysics_option3(0));
  }
  else if (em == "standard") {
    physicsList->ReplacePhysics(new G4EmStandardPhysics(0));
  }
  else {
    G4cerr << "Unknown electromagnetic physics '" << em
           << "'. Choose livermore, option4, penelope, option3 or standard." << G4endl;
    return 1;
  }
  physicsList->RegisterPhysics(new FmcPhysics);
  runManager->SetUserInitialization(physicsList);

  runManager->SetUserInitialization(actions);

  auto* uiManager = G4UImanager::GetUIpointer();
  // Presets and macros are found relative to the example source directory.
  uiManager->ApplyCommand(std::string("/control/macroPath ") + DETECTOR_SOURCE_DIR);

  G4int status = 0;
  if (ui) {
    ui->SessionStart();
  }
  else {
    status = uiManager->ApplyCommand(std::string("/control/execute ") + argv[1]);
  }
  return status == 0 ? 0 : 1;
}
