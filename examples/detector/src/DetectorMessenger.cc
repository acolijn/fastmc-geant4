#include "DetectorMessenger.hh"

#include "DetectorConstruction.hh"

#include "G4GenericMessenger.hh"

DetectorMessenger::DetectorMessenger(DetectorConstruction* detector)
{
  auto& par = detector->Parameters();
  fMessenger = std::make_unique<G4GenericMessenger>(
    detector, "/detector/", "Dimensions and materials of the cylindrical LXe detector.");

  auto length = [&](const char* name, G4double& value, const char* guidance) {
    auto& cmd = fMessenger->DeclarePropertyWithUnit(name, "cm", value, guidance);
    cmd.SetStates(G4State_PreInit);
  };

  length("lxeRadius", par.lxeRadius, "Radius of the LXe target.");
  length("lxeHeight", par.lxeHeight, "Full height of the LXe target.");
  length("ptfeThickness", par.ptfeThickness, "Thickness of the PTFE layer (0 = absent).");
  length("skinThickness", par.skinThickness, "Thickness of the LXe skin (0 = absent).");
  length("innerVesselThickness", par.innerVesselThickness,
         "Wall thickness of the inner cryostat vessel (0 = absent).");
  length("vacuumGap", par.vacuumGap, "Vacuum gap between the vessels (0 = absent).");
  length("outerVesselThickness", par.outerVesselThickness,
         "Wall thickness of the outer cryostat vessel (0 = absent).");
  length("waterThickness", par.waterThickness, "Thickness of the water layer (0 = absent).");

  fMessenger
    ->DeclarePropertyWithUnit("lxeDensity", "g/cm3", par.lxeDensity, "Density of the liquid xenon.")
    .SetStates(G4State_PreInit);
  fMessenger
    ->DeclareProperty("vesselMaterial", par.vesselMaterial,
                      "NIST material name of the cryostat vessels, for example G4_Ti.")
    .SetStates(G4State_PreInit);
}

DetectorMessenger::~DetectorMessenger() = default;
