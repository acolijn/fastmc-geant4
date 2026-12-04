// Step 2 test: FmcRayTracer and FmcFiducial.
//
//   test_raytracer paper        bare LXe cylinder of the paper, cylinder FV
//   test_raytracer layers       all layers of the example detector, volume classes
//   test_raytracer asymmetric   geometry without any symmetry; box FV, FV that
//                               is not convex, FV taken from a placed volume
//
// No run manager: the geometry is built and closed, and the ray tracer is
// called directly. Every check is against a calculation that does not use the
// Geant4 navigator or solids. Exit code 0 = all checks passed.

#include "DetectorConstruction.hh"

#include "fastmc/FmcConfig.hh"
#include "fastmc/FmcFiducial.hh"
#include "fastmc/FmcMessenger.hh"
#include "fastmc/FmcRayTracer.hh"

#include "G4Box.hh"
#include "G4GeometryManager.hh"
#include "G4LogicalVolume.hh"
#include "G4Material.hh"
#include "G4NistManager.hh"
#include "G4PVPlacement.hh"
#include "G4PhysicalConstants.hh"
#include "G4RotationMatrix.hh"
#include "G4SubtractionSolid.hh"
#include "G4SystemOfUnits.hh"
#include "G4Torus.hh"
#include "G4Trd.hh"
#include "G4UImanager.hh"
#include "G4Tubs.hh"

#include <algorithm>
#include <chrono>
#include <cmath>
#include <functional>
#include <iostream>
#include <map>
#include <random>
#include <string>
#include <vector>

namespace
{
int gFailures = 0;

void Check(bool ok, const std::string& what)
{
  std::cout << (ok ? "  pass  " : "  FAIL  ") << what << std::endl;
  if (!ok) ++gFailures;
}

std::mt19937_64 gRandom(20261127);

double Uniform(double low, double high)
{
  return std::uniform_real_distribution<double>(low, high)(gRandom);
}

G4ThreeVector Isotropic()
{
  const double cosTheta = Uniform(-1., 1.);
  const double sinTheta = std::sqrt(1. - cosTheta * cosTheta);
  const double phi = Uniform(0., twopi);
  return {sinTheta * std::cos(phi), sinTheta * std::sin(phi), cosTheta};
}

// Forward part [t0, t1] of a ray inside a cylinder around the z axis. false = no crossing.
bool CylinderRange(const G4ThreeVector& p, const G4ThreeVector& d, double radius, double halfZ,
                   double& t0, double& t1)
{
  t0 = 0.;
  t1 = 1e99;
  if (std::abs(d.z()) < 1e-14) {
    if (std::abs(p.z()) >= halfZ) return false;
  }
  else {
    double ta = (-halfZ - p.z()) / d.z();
    double tb = (halfZ - p.z()) / d.z();
    if (ta > tb) std::swap(ta, tb);
    t0 = std::max(t0, ta);
    t1 = std::min(t1, tb);
  }
  const double a = d.x() * d.x() + d.y() * d.y();
  const double b = 2. * (p.x() * d.x() + p.y() * d.y());
  const double c = p.x() * p.x() + p.y() * p.y() - radius * radius;
  if (a < 1e-28) {
    if (c >= 0.) return false;
  }
  else {
    const double disc = b * b - 4. * a * c;
    if (disc <= 0.) return false;
    const double s = std::sqrt(disc);
    t0 = std::max(t0, (-b - s) / (2. * a));
    t1 = std::min(t1, (-b + s) / (2. * a));
  }
  return t1 > t0;
}

double CylinderChord(const G4ThreeVector& p, const G4ThreeVector& d, double radius, double halfZ)
{
  double t0, t1;
  return CylinderRange(p, d, radius, halfZ, t0, t1) ? t1 - t0 : 0.;
}

// Distance from a point inside a box around the origin to its surface.
double BoxExit(const G4ThreeVector& p, const G4ThreeVector& d, const G4ThreeVector& half)
{
  double t = 1e99;
  for (int i = 0; i < 3; ++i) {
    if (d[i] > 0.) t = std::min(t, (half[i] - p[i]) / d[i]);
    if (d[i] < 0.) t = std::min(t, (-half[i] - p[i]) / d[i]);
  }
  return t;
}

// Segments are consecutive, start at 0 and have positive length.
bool Contiguous(const FmcRay& ray)
{
  double position = 0.;
  for (const auto& segment : ray.segments) {
    if (std::abs(segment.begin - position) > 1e-9 || segment.end <= segment.begin) return false;
    position = segment.end;
  }
  return true;
}

double LengthIn(const FmcRay& ray, const std::string& volume)
{
  double sum = 0.;
  for (const auto& segment : ray.segments) {
    if (segment.volume->GetName() == volume) sum += segment.Length();
  }
  return sum;
}

double FlaggedLength(const FmcRay& ray)
{
  double sum = 0.;
  for (const auto& segment : ray.segments) {
    if (segment.fiducial) sum += segment.Length();
  }
  return sum;
}

G4VPhysicalVolume* Close(G4VPhysicalVolume* world)
{
  G4GeometryManager::GetInstance()->CloseGeometry(true, false, world);
  return world;
}

// ---------------------------------------------------------------------------
void TestPaper()
{
  std::cout << "paper geometry: LXe cylinder R = 65 cm, h = 150 cm; FV R = 57 cm, h = 134 cm"
            << std::endl;
  DetectorConstruction detector;
  auto* world = Close(detector.Construct());
  const auto& par = detector.Parameters();
  const double radius = par.targetRadius, halfZ = 0.5 * par.targetHeight;
  const double fvRadius = 57. * cm, fvHalfZ = 67. * cm;
  const G4ThreeVector worldHalf(radius + 50. * cm, radius + 50. * cm, halfZ + 50. * cm);

  G4Tubs fvSolid("FV", 0., fvRadius, fvHalfZ, 0., twopi);
  FmcFiducial fiducial(&fvSolid, G4RotationMatrix(), G4ThreeVector());
  FmcVolumeRules rules;
  rules.names = {"Target"};
  FmcRayTracer tracer(world, rules, &fiducial);
  FmcRay ray;

  const int nRays = 100000;
  double maxLxe = 0., maxFv = 0., maxWorld = 0., maxFlag = 0., maxEntry = 0.;
  long notContiguous = 0, incomplete = 0, manyIntervals = 0, segments = 0;
  double seconds = 0.;
  for (int i = 0; i < nRays; ++i) {
    // Half of the rays start inside the LXe, half anywhere in the world.
    G4ThreeVector p;
    if (i % 2 == 0) {
      const double r = radius * std::sqrt(Uniform(0., 1.)), phi = Uniform(0., twopi);
      p = {r * std::cos(phi), r * std::sin(phi), Uniform(-halfZ, halfZ)};
    }
    else {
      p = {Uniform(-1., 1.) * worldHalf.x(), Uniform(-1., 1.) * worldHalf.y(),
           Uniform(-1., 1.) * worldHalf.z()};
    }
    const G4ThreeVector d = Isotropic();
    const auto t0 = std::chrono::steady_clock::now();
    tracer.Trace(p, d, ray);
    seconds += std::chrono::duration<double>(std::chrono::steady_clock::now() - t0).count();

    segments += ray.segments.size();
    if (!ray.complete) ++incomplete;
    if (!Contiguous(ray)) ++notContiguous;
    if (ray.fiducial.size() > 1) ++manyIntervals;
    maxLxe = std::max(maxLxe, std::abs(LengthIn(ray, "Target") - CylinderChord(p, d, radius, halfZ)));
    double a, b;
    const bool crosses = CylinderRange(p, d, fvRadius, fvHalfZ, a, b);
    maxFv = std::max(maxFv, std::abs(ray.FiducialLength() - (crosses ? b - a : 0.)));
    if (crosses && ray.fiducial.size() == 1) {
      maxEntry = std::max(maxEntry, std::abs(ray.fiducial[0].begin - a));
    }
    maxFlag = std::max(maxFlag, std::abs(FlaggedLength(ray) - ray.FiducialLength()));
    maxWorld = std::max(maxWorld, std::abs(ray.Length() - BoxExit(p, d, worldHalf)));
  }
  std::cout << "  " << nRays << " rays, " << double(segments) / nRays << " segments per ray, "
            << seconds / nRays * 1e6 << " microseconds per ray\n"
            << "  largest differences (micrometre): LXe path " << maxLxe / um << ", FV path "
            << maxFv / um << ", FV entry " << maxEntry / um << ", world exit " << maxWorld / um
            << std::endl;
  Check(incomplete == 0, "all rays reach the world boundary");
  Check(notContiguous == 0, "segments are consecutive without gaps");
  Check(maxLxe < 1. * um, "path length in LXe agrees with the analytic chord to 1 micrometre");
  Check(maxFv < 1. * um, "path length in the FV agrees with the analytic chord to 1 micrometre");
  Check(maxEntry < 1. * um, "entry distance of the FV agrees to 1 micrometre");
  Check(maxWorld < 1. * um, "ray length agrees with the distance to the world boundary");
  Check(maxFlag < 1e-6 * um, "segments flagged as fiducial add up to the FV intervals");
  Check(manyIntervals == 0, "convex FV: never more than one interval");

  // Special rays.
  auto lxe = [&](const G4ThreeVector& p, const G4ThreeVector& d) {
    tracer.Trace(p, d, ray);
    return LengthIn(ray, "Target");
  };
  Check(std::abs(lxe({radius, 0., 0.}, {-1., 0., 0.}) - 2. * radius) < 1. * um && ray.complete,
        "start on the LXe surface, inwards: full diameter");
  Check(lxe({radius, 0., 0.}, {1., 0., 0.}) < 1. * um && ray.complete,
        "start on the LXe surface, outwards: no LXe");
  Check(std::abs(lxe({0., 0., halfZ}, {0., 0., -1.}) - 2. * halfZ) < 1. * um && ray.complete,
        "start on the top face, along the axis: full height");
  Check(lxe({radius, -2. * radius, 0.}, {0., 1., 0.}) < 1. * um && ray.complete,
        "ray tangent to the LXe cylinder: no crash, no LXe");
  tracer.Trace({fvRadius, -2. * radius, 0.}, {0., 1., 0.}, ray);
  Check(ray.complete && ray.FiducialLength() < 1. * um && Contiguous(ray),
        "ray tangent to the FV: no interval of finite length");
  tracer.Trace({fvRadius, 0., 0.}, {-1., 0., 0.}, ray);
  Check(ray.fiducial.size() == 1 && ray.fiducial[0].begin == 0.
          && std::abs(ray.FiducialLength() - 2. * fvRadius) < 1. * um,
        "start on the FV surface, inwards: interval starts at 0");
  tracer.Trace({fvRadius, 0., 0.}, {1., 0., 0.}, ray);
  Check(ray.fiducial.empty(), "start on the FV surface, outwards: no interval");
  tracer.Trace({0., 0., 0.}, {0., 0., 1.}, ray);
  Check(ray.fiducial.size() == 1 && std::abs(ray.fiducial[0].end - fvHalfZ) < 1. * um
          && ray.segments.size() == 3 && ray.segments[0].fiducial && !ray.segments[1].fiducial
          && ray.segments[1].volume->GetName() == "Target",
        "start inside the FV: segments FV-target, target outside FV, world");
  tracer.Trace({0., 0., 10. * worldHalf.z()}, {0., 0., -1.}, ray);
  Check(ray.segments.empty() && ray.fiducial.empty(), "start outside the world: empty ray");
  tracer.Trace({0., 0., 0.}, {1., 0., 0.}, ray, 10. * cm);
  Check(std::abs(ray.Length() - 10. * cm) < 1e-9 && std::abs(ray.FiducialLength() - 10. * cm) < 1e-9,
        "maximum distance is respected");

  // Optical depth with a constant coefficient per material.
  tracer.Trace({-(radius + 20. * cm), 0., 0.}, {1., 0., 0.}, ray);
  auto mu = [](const G4Material* material) { return material->GetName() == "LXe" ? 2. : 0.5; };
  const double all = ray.OpticalDepth(mu, 0., ray.Length());
  const double active = ray.OpticalDepth(mu, 0., ray.Length(), true);
  const double inFv = ray.FiducialOpticalDepth(mu, 0., ray.Length());
  const double part = ray.OpticalDepth(mu, 19. * cm, 21. * cm);
  Check(std::abs(all - (0.5 * (ray.Length() - 2. * radius) + 2. * 2. * radius)) < 1e-6,
        "optical depth over the whole ray");
  Check(std::abs(active - 2. * 2. * radius) < 1e-6, "optical depth in active volumes only");
  Check(std::abs(inFv - 2. * 2. * fvRadius) < 1e-6, "optical depth inside the FV");
  Check(std::abs(part - (0.5 * 1. * cm + 2. * 1. * cm)) < 1e-6,
        "optical depth between two distances across a boundary");

  // Fiducial volume and active volumes from the macro commands.
  FmcMessenger messenger;
  auto* ui = G4UImanager::GetUIpointer();
  auto& config = FmcConfig::Instance();
  ui->ApplyCommand("/fastmc/fv/cylinder 57 134 0 0 0 cm");
  ui->ApplyCommand("/fastmc/active/add Target");
  ui->ApplyCommand("/fastmc/active/addMaterial G4_WATER");
  FmcVolumeRules fromMacro{config.activeNames, config.activePatterns, config.activeMaterials};
  {
    auto fromConfig = FmcFiducial::FromConfig(world);
    FmcRayTracer macroTracer(world, fromMacro, fromConfig.get());
    macroTracer.Trace({-(radius + 20. * cm), 0., 0.}, {1., 0., 0.}, ray);
    Check(std::abs(ray.FiducialLength() - 2. * fvRadius) < 1. * um
            && std::abs(ray.fiducial[0].begin - (20. * cm + radius - fvRadius)) < 1. * um
            && std::abs(ray.OpticalDepth(mu, 0., ray.Length(), true) - 2. * 2. * radius) < 1e-6,
          "/fastmc/fv/cylinder and /fastmc/active/add");
  }
  ui->ApplyCommand("/fastmc/fv/box 20 30 40 10 5 -5 cm");
  {
    auto fromConfig = FmcFiducial::FromConfig(world);
    FmcRayTracer macroTracer(world, fromMacro, fromConfig.get());
    macroTracer.Trace({-(radius + 20. * cm), 5. * cm, 0.}, {1., 0., 0.}, ray);
    Check(ray.fiducial.size() == 1 && std::abs(ray.FiducialLength() - 20. * cm) < 1. * um
            && std::abs(ray.fiducial[0].begin - (radius + 20. * cm)) < 1. * um,
          "/fastmc/fv/box, off centre");
    macroTracer.Trace({10. * cm, 5. * cm, -halfZ}, {0., 0., 1.}, ray);
    Check(std::abs(ray.FiducialLength() - 40. * cm) < 1. * um
            && std::abs(ray.fiducial[0].begin - (halfZ - 25. * cm)) < 1. * um,
          "/fastmc/fv/box, along z");
  }
  ui->ApplyCommand("/fastmc/fv/volume Target");
  {
    auto fromConfig = FmcFiducial::FromConfig(world);
    FmcRayTracer macroTracer(world, fromMacro, fromConfig.get());
    macroTracer.Trace({-(radius + 20. * cm), 0., 0.}, {1., 0., 0.}, ray);
    Check(std::abs(ray.FiducialLength() - 2. * radius) < 1. * um, "/fastmc/fv/volume Target");
  }
  ui->ApplyCommand("/fastmc/active/clear");
  Check(config.activeNames.empty() && config.activeMaterials.empty(), "/fastmc/active/clear");
}

// ---------------------------------------------------------------------------
void TestLayers()
{
  std::cout << "example detector with all layers" << std::endl;
  DetectorConstruction detector;
  auto& par = detector.Parameters();
  par.ptfeThickness = 0.3 * cm;
  par.skinThickness = 4. * cm;
  par.innerVesselThickness = 0.7 * cm;
  par.vacuumGap = 6. * cm;
  par.outerVesselThickness = 0.9 * cm;
  par.waterThickness = 80. * cm;
  auto* world = Close(detector.Construct());

  // Layers from the outside in: name, outer radius, outer half height.
  struct Layer
  {
    std::string name;
    double radius, halfZ;
  };
  std::vector<Layer> layers;
  double radius = par.targetRadius, halfZ = 0.5 * par.targetHeight;
  layers.push_back({"Target", radius, halfZ});
  const std::vector<std::pair<std::string, double>> shells = {
    {"PTFE", par.ptfeThickness},
    {"Skin", par.skinThickness},
    {"InnerVessel", par.innerVesselThickness},
    {"VacuumGap", par.vacuumGap},
    {"OuterVessel", par.outerVesselThickness},
    {"Water", par.waterThickness}};
  for (const auto& [name, thickness] : shells) {
    radius += thickness;
    halfZ += thickness;
    layers.push_back({name, radius, halfZ});
  }

  FmcVolumeRules rules;
  rules.patterns = {"Targ*", "Sk?n"};  // Target and Skin
  FmcRayTracer tracer(world, rules, nullptr);
  FmcRay ray;

  // Ray along x through the centre: order and lengths of the segments.
  const double x0 = -(radius + 20. * cm);
  tracer.Trace({x0, 0., 0.}, {1., 0., 0.}, ray);
  std::vector<std::string> expectedNames = {"World"};
  std::vector<double> expectedLengths = {20. * cm};
  for (auto it = shells.rbegin(); it != shells.rend(); ++it) {
    expectedNames.push_back(it->first);
    expectedLengths.push_back(it->second);
  }
  expectedNames.push_back("Target");
  expectedLengths.push_back(2. * par.targetRadius);
  for (const auto& [name, thickness] : shells) {
    expectedNames.push_back(name);
    expectedLengths.push_back(thickness);
  }
  expectedNames.push_back("World");
  expectedLengths.push_back(50. * cm);  // world margin
  bool order = ray.segments.size() == expectedNames.size();
  double maxDiff = 0.;
  for (std::size_t i = 0; order && i < expectedNames.size(); ++i) {
    order = ray.segments[i].volume->GetName() == expectedNames[i];
    maxDiff = std::max(maxDiff, std::abs(ray.segments[i].Length() - expectedLengths[i]));
  }
  std::cout << "  central ray:";
  for (const auto& segment : ray.segments) {
    std::cout << " " << segment.volume->GetName() << "(" << segment.Length() / cm << ")";
  }
  std::cout << " cm" << std::endl;
  Check(order, "central ray: 15 segments in the expected order");
  Check(maxDiff < 1. * um, "central ray: segment lengths equal the layer thicknesses");
  bool classes = true, materials = true;
  for (const auto& segment : ray.segments) {
    const auto& name = segment.volume->GetName();
    const bool active = (name == "Target" || name == "Skin");
    classes = classes && (segment.volumeClass == FmcVolumeClass::Active) == active;
    materials = materials && segment.material == segment.volume->GetMaterial();
  }
  Check(classes, "name patterns Targ* and Sk?n: Target and Skin active, all others passive");
  Check(materials, "each segment carries the material of its volume");

  FmcVolumeRules byMaterial;
  byMaterial.materials = {"LXe"};
  FmcRayTracer tracerByMaterial(world, byMaterial, nullptr);
  Check(tracerByMaterial.Classify(ray.segments[7].volume) == FmcVolumeClass::Active
          && tracerByMaterial.Classify(ray.segments[2].volume) == FmcVolumeClass::Passive
          && tracerByMaterial.Classify(ray.segments[5].volume) == FmcVolumeClass::Active,
        "rule by material LXe: Target and Skin active, vessel passive");
  Check(FmcVolumeRules::Match("LXe*", "LXeSkin") && !FmcVolumeRules::Match("LXe?", "LXe")
          && FmcVolumeRules::Match("*Vessel", "InnerVessel")
          && !FmcVolumeRules::Match("*Vessel", "VesselGap") && FmcVolumeRules::Match("a*b*c", "aXbYc"),
        "wildcard matching");

  // Random rays: path per layer = chord of its cylinder minus chord of the next one inside.
  const int nRays = 100000;
  const G4ThreeVector worldHalf(radius + 50. * cm, radius + 50. * cm, halfZ + 50. * cm);
  double maxLayer = 0., maxSum = 0., seconds = 0.;
  long bad = 0, segments = 0;
  std::map<std::string, double> sums;
  for (int i = 0; i < nRays; ++i) {
    const G4ThreeVector p(Uniform(-1., 1.) * worldHalf.x(), Uniform(-1., 1.) * worldHalf.y(),
                          Uniform(-1., 1.) * worldHalf.z());
    const G4ThreeVector d = Isotropic();
    const auto t0 = std::chrono::steady_clock::now();
    tracer.Trace(p, d, ray);
    seconds += std::chrono::duration<double>(std::chrono::steady_clock::now() - t0).count();
    segments += ray.segments.size();
    if (!ray.complete || !Contiguous(ray)) ++bad;
    sums.clear();
    for (const auto& segment : ray.segments) sums[segment.volume->GetName()] += segment.Length();
    double inner = 0., total = 0.;
    for (const auto& layer : layers) {
      const double chord = CylinderChord(p, d, layer.radius, layer.halfZ);
      maxLayer = std::max(maxLayer, std::abs(sums[layer.name] - (chord - inner)));
      inner = chord;
    }
    for (const auto& [name, sum] : sums) total += sum;
    maxSum = std::max(maxSum, std::abs(total - BoxExit(p, d, worldHalf)));
  }
  std::cout << "  " << nRays << " rays, " << double(segments) / nRays << " segments per ray, "
            << seconds / nRays * 1e6 << " microseconds per ray\n"
            << "  largest differences (micrometre): path per layer " << maxLayer / um
            << ", sum of segments " << maxSum / um << std::endl;
  Check(bad == 0, "all rays complete, segments consecutive");
  Check(maxLayer < 1. * um, "path length in each of the 7 layers agrees to 1 micrometre");
  Check(maxSum < 1. * um, "segment lengths add up to the distance to the world boundary");
}

// ---------------------------------------------------------------------------
// A shape for the independent check: point in the world frame -> inside or not.
struct Shape
{
  G4RotationMatrix rotation;
  G4ThreeVector position;
  std::function<bool(const G4ThreeVector&)> insideLocal;

  bool Inside(const G4ThreeVector& global) const
  {
    // Own arithmetic for the inverse rotation: transpose of the matrix.
    const G4ThreeVector q = global - position;
    const G4ThreeVector local(
      rotation.xx() * q.x() + rotation.yx() * q.y() + rotation.zx() * q.z(),
      rotation.xy() * q.x() + rotation.yy() * q.y() + rotation.zy() * q.z(),
      rotation.xz() * q.x() + rotation.yz() * q.y() + rotation.zz() * q.z());
    return insideLocal(local);
  }
};

struct IntervalCheck
{
  long rays = 0, crossing = 0, multiple = 0, boundaryErrors = 0, sampleErrors = 0, flagErrors = 0;
  std::size_t maxIntervals = 0;
};

// Checks the intervals of a ray against the shape: every interval boundary
// separates inside from outside within 1 micrometre, and points every
// millimetre along the ray are inside exactly when they lie in an interval.
void CheckIntervals(const FmcRay& ray, const Shape& shape, IntervalCheck& result)
{
  const double delta = 1. * um;
  ++result.rays;
  if (!ray.fiducial.empty()) ++result.crossing;
  if (ray.fiducial.size() > 1) ++result.multiple;
  result.maxIntervals = std::max(result.maxIntervals, ray.fiducial.size());
  for (const auto& interval : ray.fiducial) {
    if (interval.begin > delta && shape.Inside(ray.PointAt(interval.begin - delta))) {
      ++result.boundaryErrors;
    }
    if (interval.Length() > 2. * delta) {
      if (!shape.Inside(ray.PointAt(interval.begin + delta))) ++result.boundaryErrors;
      if (!shape.Inside(ray.PointAt(interval.end - delta))) ++result.boundaryErrors;
    }
    if (interval.end < ray.Length() - delta && shape.Inside(ray.PointAt(interval.end + delta))) {
      ++result.boundaryErrors;
    }
  }
  std::size_t index = 0;
  for (double s = 0.37 * mm; s < ray.Length(); s += 1. * mm) {
    while (index < ray.fiducial.size() && ray.fiducial[index].end < s) ++index;
    const bool inInterval = index < ray.fiducial.size() && ray.fiducial[index].begin <= s;
    // Skip points within 2 micrometre of an interval boundary.
    bool nearBoundary = false;
    for (std::size_t k = (index > 0 ? index - 1 : 0); k < std::min(index + 1, ray.fiducial.size());
         ++k) {
      nearBoundary = nearBoundary || std::abs(s - ray.fiducial[k].begin) < 2. * delta
                     || std::abs(s - ray.fiducial[k].end) < 2. * delta;
    }
    if (!nearBoundary && shape.Inside(ray.PointAt(s)) != inInterval) ++result.sampleErrors;
  }
  if (std::abs(FlaggedLength(ray) - ray.FiducialLength()) > 1e-6 * um || !Contiguous(ray)) {
    ++result.flagErrors;
  }
}

void TestAsymmetric()
{
  std::cout << "geometry without symmetry: rotated water tank off centre, with a rotated\n"
               "LXe trapezoid off centre inside it"
            << std::endl;
  auto* nist = G4NistManager::Instance();
  auto* vacuum = nist->FindOrBuildMaterial("G4_Galactic");
  auto* water = nist->FindOrBuildMaterial("G4_WATER");
  auto* xenon = nist->FindOrBuildMaterial("G4_lXe");

  const G4ThreeVector worldHalf(2. * m, 2. * m, 2. * m);
  auto* worldLogical =
    new G4LogicalVolume(new G4Box("World", worldHalf.x(), worldHalf.y(), worldHalf.z()), vacuum,
                        "World");
  auto* world = new G4PVPlacement(nullptr, {}, worldLogical, "World", nullptr, false, 0, false);

  // Tank: box, rotated and off centre in the world.
  G4RotationMatrix tankRotation;
  tankRotation.rotateX(25. * deg);
  tankRotation.rotateZ(40. * deg);
  const G4ThreeVector tankPosition(20. * cm, -15. * cm, 10. * cm);
  auto* tankLogical =
    new G4LogicalVolume(new G4Box("Tank", 60. * cm, 80. * cm, 50. * cm), water, "Tank");
  new G4PVPlacement(G4Transform3D(tankRotation, tankPosition), tankLogical, "Tank", worldLogical,
                    false, 0, false);

  // Target: trapezoid, rotated and off centre in the tank.
  G4RotationMatrix targetRotation;
  targetRotation.rotateY(-35. * deg);
  targetRotation.rotateX(15. * deg);
  const G4ThreeVector targetPosition(-10. * cm, 20. * cm, 5. * cm);
  const double dx1 = 15. * cm, dx2 = 25. * cm, dy1 = 30. * cm, dy2 = 18. * cm, dz = 20. * cm;
  auto* targetLogical =
    new G4LogicalVolume(new G4Trd("Target", dx1, dx2, dy1, dy2, dz), xenon, "Target");
  new G4PVPlacement(G4Transform3D(targetRotation, targetPosition), targetLogical, "Target",
                    tankLogical, false, 0, false);
  Close(world);

  // Position and rotation of the target in the world frame, written out here.
  const G4RotationMatrix targetGlobalRotation = tankRotation * targetRotation;
  const G4ThreeVector targetGlobalPosition = tankRotation * targetPosition + tankPosition;

  FmcVolumeRules rules;
  rules.names = {"Target"};

  auto run = [&](const std::string& label, const FmcFiducial& fiducial, const Shape& shape,
                 bool expectMultiple, const char* sameAsVolume = nullptr) {
    FmcRayTracer tracer(world, rules, &fiducial);
    FmcRay ray;
    IntervalCheck result;
    const int nRays = 20000;
    double seconds = 0., maxVolume = 0.;
    for (int i = 0; i < nRays; ++i) {
      // Rays aimed at the neighbourhood of the shape, from anywhere in the world.
      const G4ThreeVector p(Uniform(-1., 1.) * worldHalf.x(), Uniform(-1., 1.) * worldHalf.y(),
                            Uniform(-1., 1.) * worldHalf.z());
      const G4ThreeVector aim =
        shape.position
        + G4ThreeVector(Uniform(-40., 40.) * cm, Uniform(-40., 40.) * cm, Uniform(-40., 40.) * cm);
      const G4ThreeVector d = (i % 4 == 0) ? Isotropic() : (aim - p).unit();
      const auto t0 = std::chrono::steady_clock::now();
      tracer.Trace(p, d, ray);
      seconds += std::chrono::duration<double>(std::chrono::steady_clock::now() - t0).count();
      CheckIntervals(ray, shape, result);
      if (sameAsVolume != nullptr) {
        maxVolume =
          std::max(maxVolume, std::abs(ray.FiducialLength() - LengthIn(ray, sameAsVolume)));
      }
    }
    std::cout << "  " << label << ": " << result.rays << " rays, " << result.crossing
              << " cross the FV, " << result.multiple << " with more than one interval (max "
              << result.maxIntervals << "), " << seconds / nRays * 1e6 << " microseconds per ray"
              << std::endl;
    Check(result.crossing > nRays / 10, label + ": enough rays cross the FV");
    Check(result.boundaryErrors == 0,
          label + ": interval boundaries separate inside from outside within 1 micrometre");
    Check(result.sampleErrors == 0,
          label + ": points every millimetre are inside exactly when in an interval");
    Check(result.flagErrors == 0, label + ": fiducial flags of the segments match the intervals");
    Check((result.multiple > 100) == expectMultiple,
          label + (expectMultiple ? ": rays with several intervals occur"
                                  : ": never more than one interval"));
    if (sameAsVolume != nullptr) {
      std::cout << "  largest difference FV path and path in volume " << sameAsVolume << ": "
                << maxVolume / um << " micrometre" << std::endl;
      Check(maxVolume < 1. * um, label + ": FV path equals the navigator path in that volume");
    }
  };

  // 1. Box, rotated and off centre, partly outside the target and the tank.
  {
    G4RotationMatrix rotation;
    rotation.rotateZ(20. * deg);
    rotation.rotateY(50. * deg);
    const G4ThreeVector position(30. * cm, -5. * cm, 25. * cm);
    const G4ThreeVector half(12. * cm, 20. * cm, 9. * cm);
    G4Box solid("BoxFV", half.x(), half.y(), half.z());
    Shape shape{rotation, position, [half](const G4ThreeVector& q) {
                  return std::abs(q.x()) < half.x() && std::abs(q.y()) < half.y()
                         && std::abs(q.z()) < half.z();
                }};
    run("box FV", FmcFiducial(&solid, rotation, position), shape, false);
  }

  // 2. Not convex: box with a cylindrical hole through it.
  {
    G4RotationMatrix rotation;
    rotation.rotateX(-30. * deg);
    rotation.rotateZ(65. * deg);
    const G4ThreeVector position(5. * cm, -25. * cm, 12. * cm);
    const G4ThreeVector half(22. * cm, 16. * cm, 10. * cm);
    const double hole = 8. * cm;
    const G4ThreeVector holeCentre(6. * cm, -3. * cm, 0.);
    G4Box box("Box", half.x(), half.y(), half.z());
    G4Tubs tube("Hole", 0., hole, 2. * half.z(), 0., twopi);
    G4SubtractionSolid solid("HoleFV", &box, &tube, nullptr, holeCentre);
    Shape shape{rotation, position, [half, hole, holeCentre](const G4ThreeVector& q) {
                  const double dx = q.x() - holeCentre.x(), dy = q.y() - holeCentre.y();
                  return std::abs(q.x()) < half.x() && std::abs(q.y()) < half.y()
                         && std::abs(q.z()) < half.z() && dx * dx + dy * dy > hole * hole;
                }};
    run("box with hole FV", FmcFiducial(&solid, rotation, position), shape, true);
  }

  // 3. Not convex: torus.
  {
    G4RotationMatrix rotation;
    rotation.rotateY(70. * deg);
    rotation.rotateX(10. * deg);
    const G4ThreeVector position(15. * cm, -20. * cm, 0. * cm);
    const double major = 25. * cm, minor = 7. * cm;
    G4Torus solid("TorusFV", 0., minor, major, 0., twopi);
    Shape shape{rotation, position, [major, minor](const G4ThreeVector& q) {
                  const double rho = std::sqrt(q.x() * q.x() + q.y() * q.y()) - major;
                  return rho * rho + q.z() * q.z() < minor * minor;
                }};
    run("torus FV", FmcFiducial(&solid, rotation, position), shape, true);
  }

  // 4. FV taken from the placed volume "Target": two levels of rotated placements.
  {
    auto fiducial = FmcFiducial::FromVolume(world, "Target");
    Shape shape{targetGlobalRotation, targetGlobalPosition,
                [=](const G4ThreeVector& q) {
                  if (std::abs(q.z()) >= dz) return false;
                  const double f = 0.5 * (q.z() / dz + 1.);
                  return std::abs(q.x()) < dx1 + f * (dx2 - dx1)
                         && std::abs(q.y()) < dy1 + f * (dy2 - dy1);
                }};
    run("FV from volume Target", *fiducial, shape, false, "Target");
    Check(fiducial->Contains(targetGlobalPosition) && !fiducial->Contains(tankPosition * 5.),
          "FV from volume: Contains()");
  }
}
}  // namespace

int main(int argc, char** argv)
{
  const std::string mode = argc > 1 ? argv[1] : "";
  if (mode == "paper") {
    TestPaper();
  }
  else if (mode == "layers") {
    TestLayers();
  }
  else if (mode == "asymmetric") {
    TestAsymmetric();
  }
  else {
    std::cout << "usage: test_raytracer paper|layers|asymmetric" << std::endl;
    return 2;
  }
  if (gFailures == 0) {
    std::cout << "ALL CHECKS PASSED" << std::endl;
  }
  else {
    std::cout << "CHECKS FAILED: " << gFailures << std::endl;
  }
  return gFailures == 0 ? 0 : 1;
}
