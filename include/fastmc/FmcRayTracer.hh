#ifndef FASTMC_FMCRAYTRACER_HH
#define FASTMC_FMCRAYTRACER_HH

#include "fastmc/FmcRay.hh"

#include "G4String.hh"
#include "G4ThreeVector.hh"
#include "G4TouchableHandle.hh"

#include <cfloat>
#include <memory>
#include <unordered_map>
#include <vector>

class FmcFiducial;
class G4LogicalVolume;
class G4Navigator;
class G4VPhysicalVolume;

/// Rules that class a logical volume as active. Everything else is passive.
/// A volume is active if its name is in names, or matches one of the patterns
/// (wildcards * and ?), or if its material name is in materials.
struct FmcVolumeRules
{
  std::vector<G4String> names;
  std::vector<G4String> patterns;
  std::vector<G4String> materials;

  bool IsActive(const G4LogicalVolume* volume) const;

  /// Wildcard match: * for any text, ? for one character.
  static bool Match(const char* pattern, const char* text);
};

/// Traces straight rays through any Geant4 geometry.
///
/// Uses a G4Navigator of its own, independent of the navigator for tracking,
/// so it can be called at any time during a run. One object per thread: the
/// object is not thread-safe, different objects are independent.
///
/// No assumption is made on the geometry or on the fiducial volume.
class FmcRayTracer
{
  public:
    /// world: top volume of a closed geometry; nullptr = the tracking world.
    /// rules: which volumes are active. fiducial: may be nullptr; not owned.
    explicit FmcRayTracer(const G4VPhysicalVolume* world = nullptr,
                          const FmcVolumeRules& rules = {},
                          const FmcFiducial* fiducial = nullptr);
    ~FmcRayTracer();

    /// Trace from origin along direction (unit vector) to the world boundary,
    /// or to maxDistance. The ray is overwritten; reuse one object to avoid
    /// memory allocation per ray.
    void Trace(const G4ThreeVector& origin, const G4ThreeVector& direction, FmcRay& ray,
               double maxDistance = DBL_MAX);

    FmcVolumeClass Classify(const G4LogicalVolume* volume);

    /// Touchable of the point, for a scratch track there (neutron final states).
    G4TouchableHandle TouchableAt(const G4ThreeVector& point, const G4ThreeVector& direction);

    const FmcFiducial* Fiducial() const { return fFiducial; }

  private:
    void SplitAtFiducial(FmcRay& ray);

    std::unique_ptr<G4Navigator> fNavigator;
    FmcVolumeRules fRules;
    const FmcFiducial* fFiducial;
    std::unordered_map<const G4LogicalVolume*, FmcVolumeClass> fClasses;
    std::vector<FmcSegment> fScratch;
};

#endif
