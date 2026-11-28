#ifndef FASTMC_FMCRAY_HH
#define FASTMC_FMCRAY_HH

#include "G4ThreeVector.hh"

#include <algorithm>
#include <vector>

class G4LogicalVolume;
class G4Material;

/// Class of a volume for the kernel. The fiducial volume is not a volume
/// class: it is a solid of its own (FmcFiducial) that overlaps the volumes.
enum class FmcVolumeClass { Passive, Active };

/// One piece of a ray with a single material.
/// begin and end are path lengths from the ray origin.
struct FmcSegment
{
  double begin = 0.;
  double end = 0.;
  const G4Material* material = nullptr;
  const G4LogicalVolume* volume = nullptr;
  FmcVolumeClass volumeClass = FmcVolumeClass::Passive;
  bool fiducial = false;  ///< the whole segment lies inside the fiducial volume

  double Length() const { return end - begin; }
};

/// One crossing of the fiducial volume: distances from the ray origin.
struct FmcInterval
{
  double begin = 0.;
  double end = 0.;

  double Length() const { return end - begin; }
};

/// One straight part of a ray that changes direction (Rayleigh scattering).
struct FmcLeg
{
  double begin = 0.;  ///< path length from the ray origin at which the leg starts
  G4ThreeVector origin;
  G4ThreeVector direction;
};

/// A ray through the geometry, from its origin to the world boundary.
/// Straight as made by the ray tracer. The kernel can turn it into a broken
/// line (legs); all distances are then path lengths along the line.
///
/// segments: consecutive pieces, split at volume boundaries and at the surface
/// of the fiducial volume, so that each piece has one material and lies either
/// fully inside or fully outside the fiducial volume.
/// fiducial: the crossings of the fiducial volume in order. More than one for
/// a fiducial volume that is not convex.
struct FmcRay
{
  G4ThreeVector origin;
  G4ThreeVector direction;
  std::vector<FmcSegment> segments;
  std::vector<FmcInterval> fiducial;
  std::vector<FmcLeg> legs;  ///< empty for a straight ray
  bool complete = true;  ///< false if the navigator did not reach the world boundary

  double Length() const { return segments.empty() ? 0. : segments.back().end; }

  double FiducialLength() const
  {
    double sum = 0.;
    for (const auto& interval : fiducial) sum += interval.Length();
    return sum;
  }

  G4ThreeVector PointAt(double distance) const
  {
    if (legs.empty()) return origin + distance * direction;
    const auto& leg = LegAt(distance);
    return leg.origin + (distance - leg.begin) * leg.direction;
  }

  G4ThreeVector DirectionAt(double distance) const
  {
    return legs.empty() ? direction : LegAt(distance).direction;
  }

  /// Number of changes of direction before the path length distance.
  int KinksBefore(double distance) const
  {
    int count = 0;
    for (std::size_t i = 1; i < legs.size(); ++i) {
      if (legs[i].begin <= distance) ++count;
    }
    return count;
  }

  const FmcLeg& LegAt(double distance) const
  {
    std::size_t i = legs.size() - 1;
    while (i > 0 && legs[i].begin > distance) --i;
    return legs[i];
  }

  /// Optical depth between the distances from and to.
  /// mu(material) gives the attenuation coefficient (1/length).
  /// onlyActive: count segments in active volumes only (escape weight p4).
  template <class Mu>
  double OpticalDepth(Mu&& mu, double from, double to, bool onlyActive = false) const
  {
    double tau = 0.;
    for (const auto& segment : segments) {
      if (segment.end <= from) continue;
      if (segment.begin >= to) break;
      if (onlyActive && segment.volumeClass != FmcVolumeClass::Active) continue;
      const double length = std::min(segment.end, to) - std::max(segment.begin, from);
      if (length > 0.) tau += mu(segment.material) * length;
    }
    return tau;
  }

  /// Optical depth inside the fiducial volume between the distances from and to.
  template <class Mu>
  double FiducialOpticalDepth(Mu&& mu, double from, double to) const
  {
    double tau = 0.;
    for (const auto& segment : segments) {
      if (!segment.fiducial || segment.end <= from) continue;
      if (segment.begin >= to) break;
      const double length = std::min(segment.end, to) - std::max(segment.begin, from);
      if (length > 0.) tau += mu(segment.material) * length;
    }
    return tau;
  }
};

#endif
