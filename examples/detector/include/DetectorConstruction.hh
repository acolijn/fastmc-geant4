#ifndef DETECTOR_DETECTORCONSTRUCTION_HH
#define DETECTOR_DETECTORCONSTRUCTION_HH

#include "G4String.hh"
#include "G4SystemOfUnits.hh"
#include "G4VUserDetectorConstruction.hh"

#include <memory>

class DetectorMessenger;
class G4Material;

/// Dimensions and materials of the parametrised cylindrical detector (liquid xenon or argon).
///
/// Layers from the inside out, all coaxial cylinders. A layer adds its
/// thickness to the radius and to the top and the bottom. Thickness 0 means
/// the layer is absent.
///
///   Target | PTFE | Skin | inner vessel | vacuum gap | outer vessel | water
struct DetectorParameters
{
  G4double targetRadius = 65. * cm;  ///< radius of the target
  G4double targetHeight = 150. * cm;  ///< full height of the target
  G4double targetDensity = 2.953 * g / cm3;
  /// Element of the liquid of target and skin: Xe (material LXe, 165 K) or
  /// Ar (material LAr, 87 K). /detector/targetElement also sets targetDensity
  /// to the default of the element.
  G4String targetElement = "Xe";

  G4double ptfeThickness = 0.;
  G4double skinThickness = 0.;
  G4double innerVesselThickness = 0.;
  G4double vacuumGap = 0.;
  G4double outerVesselThickness = 0.;
  G4double waterThickness = 0.;

  G4String vesselMaterial = "G4_Ti";
};

/// Logical and physical volume names: World, Water, OuterVessel, VacuumGap,
/// InnerVessel, Skin, PTFE, Target. Before release 1.1.0 the target was named
/// LXe and the skin LXeSkin; these names still work in the macros (aliases).
class DetectorConstruction : public G4VUserDetectorConstruction
{
  public:
    DetectorConstruction();
    ~DetectorConstruction() override;

    G4VPhysicalVolume* Construct() override;

    DetectorParameters& Parameters() { return fPar; }
    const DetectorParameters& Parameters() const { return fPar; }

  private:
    G4Material* TargetLiquid() const;

    DetectorParameters fPar;
    std::unique_ptr<DetectorMessenger> fMessenger;
};

#endif
