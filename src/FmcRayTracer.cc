#include "fastmc/FmcRayTracer.hh"

#include "fastmc/FmcFiducial.hh"

#include "G4LogicalVolume.hh"
#include "G4Material.hh"
#include "G4Navigator.hh"
#include "G4TouchableHistory.hh"
#include "G4TransportationManager.hh"
#include "G4VPhysicalVolume.hh"

#include <algorithm>

bool FmcVolumeRules::Match(const char* pattern, const char* text)
{
  for (; *pattern != '\0'; ++pattern, ++text) {
    if (*pattern == '*') {
      while (*pattern == '*') ++pattern;
      if (*pattern == '\0') return true;
      for (; *text != '\0'; ++text) {
        if (Match(pattern, text)) return true;
      }
      return false;
    }
    if (*text == '\0') return false;
    if (*pattern != '?' && *pattern != *text) return false;
  }
  return *text == '\0';
}

bool FmcVolumeRules::IsActive(const G4LogicalVolume* volume) const
{
  const G4String& name = volume->GetName();
  if (std::find(names.begin(), names.end(), name) != names.end()) return true;
  for (const auto& pattern : patterns) {
    if (Match(pattern.c_str(), name.c_str())) return true;
  }
  if (const auto* material = volume->GetMaterial()) {
    if (std::find(materials.begin(), materials.end(), material->GetName()) != materials.end()) {
      return true;
    }
  }
  return false;
}

FmcRayTracer::FmcRayTracer(const G4VPhysicalVolume* world, const FmcVolumeRules& rules,
                           const FmcFiducial* fiducial)
  : fNavigator(std::make_unique<G4Navigator>()), fRules(rules), fFiducial(fiducial)
{
  if (world == nullptr) {
    world = G4TransportationManager::GetTransportationManager()
              ->GetNavigatorForTracking()
              ->GetWorldVolume();
  }
  fNavigator->SetWorldVolume(const_cast<G4VPhysicalVolume*>(world));
}

FmcRayTracer::~FmcRayTracer() = default;

FmcVolumeClass FmcRayTracer::Classify(const G4LogicalVolume* volume)
{
  const auto found = fClasses.find(volume);
  if (found != fClasses.end()) return found->second;
  const auto volumeClass =
    fRules.IsActive(volume) ? FmcVolumeClass::Active : FmcVolumeClass::Passive;
  fClasses.emplace(volume, volumeClass);
  return volumeClass;
}

G4TouchableHandle FmcRayTracer::TouchableAt(const G4ThreeVector& point,
                                            const G4ThreeVector& direction)
{
  fNavigator->LocateGlobalPointAndSetup(point, &direction, false, false);
  return G4TouchableHandle(fNavigator->CreateTouchableHistory());
}

void FmcRayTracer::Trace(const G4ThreeVector& origin, const G4ThreeVector& direction,
                         FmcRay& ray, double maxDistance)
{
  ray.origin = origin;
  ray.direction = direction;
  ray.segments.clear();
  ray.fiducial.clear();
  ray.legs.clear();
  ray.complete = true;

  // A pile-up of steps of zero length means the navigator is stuck.
  const int maxZeroSteps = 100;
  const int maxSteps = 100000;

  G4ThreeVector point = origin;
  double distance = 0.;
  int zeroSteps = 0;
  int steps = 0;
  auto* physical = fNavigator->LocateGlobalPointAndSetup(point, &direction, false, false);
  while (physical != nullptr && distance < maxDistance) {
    G4double safety = 0.;
    const G4double step = fNavigator->ComputeStep(point, direction, kInfinity, safety);
    if (step == kInfinity) {
      ray.complete = false;
      break;
    }
    if (step > 0.) {
      zeroSteps = 0;
      const auto* logical = physical->GetLogicalVolume();
      const double end = std::min(distance + step, maxDistance);
      if (!ray.segments.empty() && ray.segments.back().volume == logical) {
        ray.segments.back().end = end;
      }
      else {
        FmcSegment segment;
        segment.begin = distance;
        segment.end = end;
        segment.material = logical->GetMaterial();
        segment.volume = logical;
        segment.volumeClass = Classify(logical);
        ray.segments.push_back(segment);
      }
    }
    else if (++zeroSteps > maxZeroSteps) {
      ray.complete = false;
      break;
    }
    if (++steps > maxSteps) {
      ray.complete = false;
      break;
    }
    distance += step;
    point = origin + distance * direction;
    fNavigator->SetGeometricallyLimitedStep();
    physical = fNavigator->LocateGlobalPointAndSetup(point, &direction, true, false);
  }

  if (fFiducial != nullptr && !ray.segments.empty()) {
    fFiducial->Intersect(origin, direction, ray.Length(), ray.fiducial);
    if (!ray.fiducial.empty()) SplitAtFiducial(ray);
  }
}

void FmcRayTracer::SplitAtFiducial(FmcRay& ray)
{
  auto& out = fScratch;
  out.clear();
  std::size_t next = 0;  // first interval that may still overlap
  for (const auto& segment : ray.segments) {
    double position = segment.begin;
    while (position < segment.end) {
      while (next < ray.fiducial.size() && ray.fiducial[next].end <= position) ++next;
      FmcSegment piece = segment;
      piece.begin = position;
      if (next == ray.fiducial.size() || ray.fiducial[next].begin >= segment.end) {
        piece.end = segment.end;
        piece.fiducial = false;
      }
      else if (ray.fiducial[next].begin > position) {
        piece.end = ray.fiducial[next].begin;
        piece.fiducial = false;
      }
      else {
        piece.end = std::min(segment.end, ray.fiducial[next].end);
        piece.fiducial = true;
      }
      out.push_back(piece);
      position = piece.end;
    }
  }
  ray.segments.swap(out);
}
