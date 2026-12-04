#include "DetectorMessenger.hh"

#include "DetectorConstruction.hh"

#include "G4Exception.hh"
#include "G4GenericMessenger.hh"

namespace
{
void Deprecated(const char* oldName, const char* newName)
{
  G4ExceptionDescription message;
  message << "/detector/" << oldName << " is an old name; use /detector/" << newName << ".";
  G4Exception("DetectorMessenger", "detector001", JustWarning, message);
}
}  // namespace

DetectorMessenger::DetectorMessenger(DetectorConstruction* detector) : fDetector(detector)
{
  auto& par = detector->Parameters();
  fMessenger = std::make_unique<G4GenericMessenger>(
    this, "/detector/", "Dimensions and materials of the cylindrical detector.");

  auto length = [&](const char* name, G4double& value, const char* guidance) {
    auto& cmd = fMessenger->DeclarePropertyWithUnit(name, "cm", value, guidance);
    cmd.SetStates(G4State_PreInit);
  };

  length("targetRadius", par.targetRadius, "Radius of the target (volume Target).");
  length("targetHeight", par.targetHeight, "Full height of the target.");
  length("ptfeThickness", par.ptfeThickness, "Thickness of the PTFE layer (0 = absent).");
  length("skinThickness", par.skinThickness, "Thickness of the liquid skin around the PTFE (volume Skin; 0 = absent).");
  length("innerVesselThickness", par.innerVesselThickness,
         "Wall thickness of the inner cryostat vessel (0 = absent).");
  length("vacuumGap", par.vacuumGap, "Vacuum gap between the vessels (0 = absent).");
  length("outerVesselThickness", par.outerVesselThickness,
         "Wall thickness of the outer cryostat vessel (0 = absent).");
  length("waterThickness", par.waterThickness, "Thickness of the water layer (0 = absent).");

  fMessenger
    ->DeclarePropertyWithUnit("targetDensity", "g/cm3", par.targetDensity, "Density of the liquid of target and skin.")
    .SetStates(G4State_PreInit);
  fMessenger
    ->DeclareProperty("vesselMaterial", par.vesselMaterial,
                      "NIST material name of the cryostat vessels, for example G4_Ti.")
    .SetStates(G4State_PreInit);

  fMessenger
    ->DeclareMethod("targetElement", &DetectorMessenger::SetTargetElement,
                    "Element of the liquid of target and skin: Xe (LXe) or Ar (LAr). Also sets "
                    "targetDensity to the default of the element (2.953 or 1.396 g/cm3); give "
                    "targetDensity after this command to change it.")
    .SetCandidates("Xe Ar")
    .SetStates(G4State_PreInit);

  // Names before release 1.1.0.
  fMessenger
    ->DeclareMethodWithUnit("lxeRadius", "cm", &DetectorMessenger::SetLxeRadius,
                            "Old name of targetRadius.")
    .SetStates(G4State_PreInit);
  fMessenger
    ->DeclareMethodWithUnit("lxeHeight", "cm", &DetectorMessenger::SetLxeHeight,
                            "Old name of targetHeight.")
    .SetStates(G4State_PreInit);
  fMessenger
    ->DeclareMethodWithUnit("lxeDensity", "g/cm3", &DetectorMessenger::SetLxeDensity,
                            "Old name of targetDensity.")
    .SetStates(G4State_PreInit);
}

void DetectorMessenger::SetTargetElement(const G4String& element)
{
  auto& par = fDetector->Parameters();
  par.targetElement = element;
  par.targetDensity = (element == "Ar" ? 1.396 : 2.953) * g / cm3;
}

void DetectorMessenger::SetLxeRadius(G4double value)
{
  Deprecated("lxeRadius", "targetRadius");
  fDetector->Parameters().targetRadius = value;
}

void DetectorMessenger::SetLxeHeight(G4double value)
{
  Deprecated("lxeHeight", "targetHeight");
  fDetector->Parameters().targetHeight = value;
}

void DetectorMessenger::SetLxeDensity(G4double value)
{
  Deprecated("lxeDensity", "targetDensity");
  fDetector->Parameters().targetDensity = value;
}

DetectorMessenger::~DetectorMessenger() = default;
