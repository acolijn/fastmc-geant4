#ifndef DETECTOR_DETECTORCONSTRUCTION_HH
#define DETECTOR_DETECTORCONSTRUCTION_HH

#include "G4String.hh"
#include "G4SystemOfUnits.hh"
#include "G4VUserDetectorConstruction.hh"

#include <memory>

class DetectorMessenger;
class G4Material;

/// Dimensions and materials of the parametrised cylindrical LXe detector.
///
/// Layers from the inside out, all coaxial cylinders. A layer adds its
/// thickness to the radius and to the top and the bottom. Thickness 0 means
/// the layer is absent.
///
///   LXe target | PTFE | LXe skin | inner vessel | vacuum gap | outer vessel | water
struct DetectorParameters
{
  G4double lxeRadius = 65. * cm;  ///< radius of the LXe target
  G4double lxeHeight = 150. * cm;  ///< full height of the LXe target
  G4double lxeDensity = 2.953 * g / cm3;

  G4double ptfeThickness = 0.;
  G4double skinThickness = 0.;
  G4double innerVesselThickness = 0.;
  G4double vacuumGap = 0.;
  G4double outerVesselThickness = 0.;
  G4double waterThickness = 0.;

  G4String vesselMaterial = "G4_Ti";
};

/// Logical and physical volume names: World, Water, OuterVessel, VacuumGap,
/// InnerVessel, LXeSkin, PTFE, LXe.
class DetectorConstruction : public G4VUserDetectorConstruction
{
  public:
    DetectorConstruction();
    ~DetectorConstruction() override;

    G4VPhysicalVolume* Construct() override;

    DetectorParameters& Parameters() { return fPar; }
    const DetectorParameters& Parameters() const { return fPar; }

  private:
    G4Material* LiquidXenon() const;

    DetectorParameters fPar;
    std::unique_ptr<DetectorMessenger> fMessenger;
};

#endif
