#include "fastmc/FmcFiducial.hh"

#include "fastmc/FmcConfig.hh"

#include "G4AutoLock.hh"
#include "G4Box.hh"
#include "G4Exception.hh"
#include "G4GeometryTolerance.hh"
#include "G4LogicalVolume.hh"
#include "G4PhysicalConstants.hh"
#include "G4Tubs.hh"
#include "G4VPhysicalVolume.hh"
#include "G4VSolid.hh"

#include <algorithm>
#include <map>
#include <sstream>

namespace
{
G4Mutex gSolidMutex = G4MUTEX_INITIALIZER;

// Solids made from the macro commands, one per description, shared between
// the threads and kept until the end of the program. Creating a solid
// registers it in the solid store of Geant4, which must not be done from
// several threads at once.
const G4VSolid* SharedSolid(FmcConfig::FvShape shape, const double size[3])
{
  G4AutoLock lock(&gSolidMutex);
  static std::map<std::string, G4VSolid*> solids;
  std::ostringstream key;
  key.precision(17);
  key << static_cast<int>(shape) << " " << size[0] << " " << size[1] << " " << size[2];
  auto& solid = solids[key.str()];
  if (solid == nullptr) {
    if (shape == FmcConfig::FvShape::Cylinder) {
      solid = new G4Tubs("FmcFiducial", 0., size[0], 0.5 * size[1], 0., twopi);
    }
    else {
      solid = new G4Box("FmcFiducial", 0.5 * size[0], 0.5 * size[1], 0.5 * size[2]);
    }
  }
  return solid;
}

struct Placement
{
  const G4VSolid* solid = nullptr;
  G4RotationMatrix rotation;
  G4ThreeVector position;
};

// All placements of volumes with the given physical or logical name, with
// their position and rotation in the world frame.
void FindPlacements(const G4VPhysicalVolume* physical, const G4RotationMatrix& rotation,
                    const G4ThreeVector& position, const G4String& name,
                    std::vector<Placement>& found)
{
  const auto* logical = physical->GetLogicalVolume();
  if (physical->GetName() == name || logical->GetName() == name) {
    found.push_back({logical->GetSolid(), rotation, position});
  }
  for (std::size_t i = 0; i < logical->GetNoDaughters(); ++i) {
    const auto* daughter = logical->GetDaughter(i);
    // A point p of the daughter is at R p + t in the frame of its mother.
    const G4RotationMatrix daughterRotation = rotation * daughter->GetObjectRotationValue();
    const G4ThreeVector daughterPosition = rotation * daughter->GetObjectTranslation() + position;
    FindPlacements(daughter, daughterRotation, daughterPosition, name, found);
  }
}
}  // namespace

FmcFiducial::FmcFiducial(const G4VSolid* solid, const G4RotationMatrix& rotation,
                         const G4ThreeVector& position)
  : fSolid(solid), fToLocal(rotation.inverse()), fPosition(position)
{}

std::unique_ptr<FmcFiducial> FmcFiducial::FromVolume(const G4VPhysicalVolume* world,
                                                     const G4String& name)
{
  std::vector<Placement> found;
  FindPlacements(world, G4RotationMatrix(), G4ThreeVector(), name, found);
  if (found.size() != 1) {
    G4ExceptionDescription message;
    message << "Fiducial volume '" << name << "': " << found.size()
            << " placements found, exactly one is needed.";
    G4Exception("FmcFiducial::FromVolume", "fastmc005", FatalException, message);
    return nullptr;
  }
  return std::make_unique<FmcFiducial>(found[0].solid, found[0].rotation, found[0].position);
}

std::unique_ptr<FmcFiducial> FmcFiducial::FromConfig(const G4VPhysicalVolume* world)
{
  const auto& config = FmcConfig::Instance();
  switch (config.fvShape) {
    case FmcConfig::FvShape::Volume:
      return FromVolume(world, config.fvVolume);
    case FmcConfig::FvShape::Cylinder:
    case FmcConfig::FvShape::Box:
      return std::make_unique<FmcFiducial>(SharedSolid(config.fvShape, config.fvSize),
                                           G4RotationMatrix(), config.fvPosition);
    case FmcConfig::FvShape::None:
      break;
  }
  return nullptr;
}

bool FmcFiducial::Contains(const G4ThreeVector& point) const
{
  return fSolid->Inside(fToLocal * (point - fPosition)) != kOutside;
}

double FmcFiducial::Volume() const
{
  return const_cast<G4VSolid*>(fSolid)->GetCubicVolume();
}

void FmcFiducial::Intersect(const G4ThreeVector& origin, const G4ThreeVector& direction,
                            double maxDistance, std::vector<FmcInterval>& intervals) const
{
  static const double tolerance =
    G4GeometryTolerance::GetInstance()->GetSurfaceTolerance();
  const int maxCrossings = 1000;

  const G4ThreeVector localOrigin = fToLocal * (origin - fPosition);
  const G4ThreeVector localDirection = fToLocal * direction;

  // Start inside or outside. On the surface: inside if the ray points inwards.
  G4ThreeVector point = localOrigin;
  bool inside = false;
  switch (fSolid->Inside(point)) {
    case kInside:
      inside = true;
      break;
    case kSurface:
      inside = fSolid->SurfaceNormal(point).dot(localDirection) < 0.;
      break;
    case kOutside:
      break;
  }

  double distance = 0.;
  for (int crossing = 0; crossing < maxCrossings && distance < maxDistance; ++crossing) {
    if (inside) {
      const double step = fSolid->DistanceToOut(point, localDirection);
      const double end = std::min(distance + step, maxDistance);
      // Crossings shorter than the surface tolerance (tangent rays) are dropped.
      if (end - distance > tolerance) {
        if (!intervals.empty() && distance - intervals.back().end <= tolerance) {
          intervals.back().end = end;
        }
        else {
          intervals.push_back({distance, end});
        }
      }
      distance += step;
    }
    else {
      const double step = fSolid->DistanceToIn(point, localDirection);
      if (step == kInfinity) break;
      distance += step;
    }
    inside = !inside;
    point = localOrigin + distance * localDirection;
  }
}
