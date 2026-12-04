#include "DetectorConstruction.hh"

#include "DetectorMessenger.hh"

#include "fastmc/FmcConfig.hh"

#include "G4Box.hh"
#include "G4Element.hh"
#include "G4Exception.hh"
#include "G4LogicalVolume.hh"
#include "G4Material.hh"
#include "G4NistManager.hh"
#include "G4PVPlacement.hh"
#include "G4PhysicalConstants.hh"
#include "G4Tubs.hh"

#include <algorithm>
#include <vector>

DetectorConstruction::DetectorConstruction()
{
  fMessenger = std::make_unique<DetectorMessenger>(this);
  // Volume names before release 1.1.0, for old macros (with a warning).
  FmcConfig::Instance().AddVolumeAlias("LXe", "Target");
  FmcConfig::Instance().AddVolumeAlias("LXeSkin", "Skin");
}

DetectorConstruction::~DetectorConstruction() = default;

G4Material* DetectorConstruction::TargetLiquid() const
{
  // Natural element (isotopes from the NIST element), so that the neutron
  // high-precision data are used per isotope.
  const bool argon = fPar.targetElement == "Ar";
  if (!argon && fPar.targetElement != "Xe") {
    G4Exception("DetectorConstruction", "detector002", FatalException,
                ("/detector/targetElement " + fPar.targetElement + ": Xe or Ar").c_str());
  }
  const G4String name = argon ? "LAr" : "LXe";
  if (auto* existing = G4Material::GetMaterial(name, false)) return existing;
  auto* element = G4NistManager::Instance()->FindOrBuildElement(argon ? "Ar" : "Xe");
  auto* liquid = new G4Material(name, fPar.targetDensity, 1, kStateLiquid,
                                (argon ? 87. : 165.) * kelvin);
  liquid->AddElement(element, 1);
  return liquid;
}

G4VPhysicalVolume* DetectorConstruction::Construct()
{
  auto* nist = G4NistManager::Instance();
  auto* vacuum = nist->FindOrBuildMaterial("G4_Galactic");
  auto* lxe = TargetLiquid();

  // Layers from the inside out.
  struct Layer
  {
    G4String name;
    G4Material* material;
    G4double thickness;
    G4double radius = 0.;
    G4double halfZ = 0.;
  };
  std::vector<Layer> layers = {
    {"PTFE", nist->FindOrBuildMaterial("G4_TEFLON"), fPar.ptfeThickness},
    {"Skin", lxe, fPar.skinThickness},
    {"InnerVessel", nist->FindOrBuildMaterial(fPar.vesselMaterial), fPar.innerVesselThickness},
    {"VacuumGap", vacuum, fPar.vacuumGap},
    {"OuterVessel", nist->FindOrBuildMaterial(fPar.vesselMaterial), fPar.outerVesselThickness},
    {"Water", nist->FindOrBuildMaterial("G4_WATER"), fPar.waterThickness},
  };

  G4double radius = fPar.targetRadius;
  G4double halfZ = 0.5 * fPar.targetHeight;
  for (auto& layer : layers) {
    radius += layer.thickness;
    halfZ += layer.thickness;
    layer.radius = radius;
    layer.halfZ = halfZ;
  }

  // World: vacuum box with a margin around the outermost layer.
  const G4double margin = 50. * cm;
  const G4double worldXY = radius + margin;
  const G4double worldZ = halfZ + margin;
  auto* worldSolid = new G4Box("World", worldXY, worldXY, worldZ);
  auto* worldLogical = new G4LogicalVolume(worldSolid, vacuum, "World");
  auto* worldPhysical =
    new G4PVPlacement(nullptr, {}, worldLogical, "World", nullptr, false, 0, true);

  // Nested cylinders, outermost first, each placed in the previous one.
  G4LogicalVolume* mother = worldLogical;
  for (auto it = layers.rbegin(); it != layers.rend(); ++it) {
    if (it->thickness <= 0.) continue;
    auto* solid = new G4Tubs(it->name, 0., it->radius, it->halfZ, 0., twopi);
    auto* logical = new G4LogicalVolume(solid, it->material, it->name);
    new G4PVPlacement(nullptr, {}, logical, it->name, mother, false, 0, true);
    mother = logical;
  }

  auto* targetSolid = new G4Tubs("Target", 0., fPar.targetRadius, 0.5 * fPar.targetHeight, 0., twopi);
  auto* targetLogical = new G4LogicalVolume(targetSolid, lxe, "Target");
  new G4PVPlacement(nullptr, {}, targetLogical, "Target", mother, false, 0, true);

  return worldPhysical;
}
