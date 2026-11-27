#ifndef FASTMC_FMCFIDUCIAL_HH
#define FASTMC_FMCFIDUCIAL_HH

#include "fastmc/FmcRay.hh"

#include "G4RotationMatrix.hh"
#include "G4String.hh"
#include "G4ThreeVector.hh"

#include <memory>
#include <vector>

class G4VPhysicalVolume;
class G4VSolid;

/// The fiducial volume: any G4VSolid with a position and rotation in the
/// world frame. No symmetry or convexity is assumed. The fiducial volume is
/// not a volume of the geometry; it only selects a region of space.
class FmcFiducial
{
  public:
    /// Solid placed in the world frame: a point p of the solid is at
    /// rotation * p + position. The solid is not owned.
    FmcFiducial(const G4VSolid* solid, const G4RotationMatrix& rotation,
                const G4ThreeVector& position);

    /// Solid and placement of an existing volume of the geometry, found by
    /// physical or logical volume name. The volume must be placed exactly once.
    static std::unique_ptr<FmcFiducial> FromVolume(const G4VPhysicalVolume* world,
                                                   const G4String& name);

    /// Fiducial volume described by the macro commands /fastmc/fv/... (FmcConfig).
    /// Returns nullptr if none is defined.
    static std::unique_ptr<FmcFiducial> FromConfig(const G4VPhysicalVolume* world);

    /// Crossings of the fiducial volume along a ray, as distances from the
    /// origin, in order, up to maxDistance. Appended to intervals.
    void Intersect(const G4ThreeVector& origin, const G4ThreeVector& direction,
                   double maxDistance, std::vector<FmcInterval>& intervals) const;

    bool Contains(const G4ThreeVector& point) const;

    const G4VSolid* Solid() const { return fSolid; }
    double Volume() const;

  private:
    const G4VSolid* fSolid;
    G4RotationMatrix fToLocal;  // inverse of the placement rotation
    G4ThreeVector fPosition;
    std::unique_ptr<G4VSolid> fOwned;  // solid built from the macro commands
};

#endif
