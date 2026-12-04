# Volumes, fiducial volume and ray tracing

The kernel needs to know, for a straight line from any point in any direction,
which materials it crosses and where it is inside the fiducial volume (FV).
Class `FmcRayTracer` gives this for any Geant4 geometry. Nothing in it assumes
a symmetry, a shape or a position.

## Volume classes

Every logical volume is either **active** or **passive**. Active volumes are
the ones where an energy deposit is seen by the detector, for example all
liquid xenon. Everything else is passive. Rules, from the macro:

| Command | Meaning |
| --- | --- |
| `/fastmc/active/add <name>` | logical volume with this name is active |
| `/fastmc/active/addPattern <pattern>` | all logical volumes whose name matches; `*` = any text, `?` = one character |
| `/fastmc/active/addMaterial <material>` | all volumes of this material are active |
| `/fastmc/active/clear` | remove all rules |

## Fiducial volume

The FV is not a volume of the geometry. It is a solid with a position and a
rotation in the world frame, which selects a region of space. It can be any
`G4VSolid`: also off centre, rotated, or not convex.

| Command | Meaning |
| --- | --- |
| `/fastmc/fv/cylinder <radius> <height> <x> <y> <z> <unit>` | cylinder along z, full height, centre at x, y, z |
| `/fastmc/fv/box <dx> <dy> <dz> <x> <y> <z> <unit>` | box with full lengths dx, dy, dz, centre at x, y, z |
| `/fastmc/fv/volume <name>` | solid and placement of an existing volume (physical or logical name); the volume must be placed exactly once |

The FV of the paper: `/fastmc/fv/cylinder 57 134 0 0 0 cm`.

For any other shape, place a volume of that shape in the geometry and give
its name to `/fastmc/fv/volume`. The volume must be placed once. Such a
volume is a volume of its own for the classes above: if it is a daughter of
the target, make it active too (by name or with `/fastmc/active/addMaterial`),
because the interaction is forced only in active volumes.

## What a traced ray contains

`FmcRayTracer::Trace(origin, direction, ray)` fills an `FmcRay`:

| Part | Content |
| --- | --- |
| `segments` | consecutive pieces from the origin to the world boundary. Each has begin and end distance, material, logical volume, volume class, and a flag `fiducial` |
| `fiducial` | the crossings of the FV as intervals [begin, end] along the ray, in order |

Segments are split at volume boundaries and at the FV surface, so each segment
has one material and lies fully inside or fully outside the FV.

A convex FV gives at most one interval. An FV that is not convex can give
several: a ray through a box with a hole enters, leaves at the hole, and
enters again. The kernel forces the interaction on the union of the
intervals; the material between two intervals counts as path without
interaction. Only the segments of an interval that lie in an active volume
take the forced interaction: passive material inside the FV solid only
attenuates.

`ray.OpticalDepth(mu, from, to, onlyActive)` and
`ray.FiducialOpticalDepth(mu, from, to)` sum attenuation coefficient times
length over the segments; `mu` is any function of the material.

## How it works

- Segments: a `G4Navigator` owned by the ray tracer, separate from the
  navigator Geant4 uses for tracking, steps from boundary to boundary. It can
  be called at any moment during a run without disturbing the tracking. One
  ray tracer per thread.
- FV intervals: the ray is transformed to the frame of the FV solid, and
  `DistanceToIn` and `DistanceToOut` of the solid are called in turn until the
  ray no longer hits the solid. Crossings shorter than the Geant4 surface
  tolerance (tangent rays) are dropped.

## Validation

All checks compare with calculations that use neither the Geant4 navigator nor
the Geant4 solids.

| Test | Check | Result |
| --- | --- | --- |
| `step2_raytracer_paper` | bare cylinder of the first paper, 10^5 random rays: path in LXe, path in the FV, entry distance of the FV, distance to the world boundary, against the analytic cylinder intersection | largest difference 10^-8 micrometre (tolerance 1 micrometre) |
| | rays starting on a surface, along the axis, tangent to the LXe and to the FV, starting outside the world; maximum distance; optical depth | as expected |
| | FV and active volumes set by the macro commands | as expected |
| `step2_raytracer_layers` | example detector with all 7 layers: central ray gives 15 segments in the right order with the layer thicknesses; volume classes by name pattern and by material | as expected |
| | 10^5 random rays: path in each layer against the difference of analytic chords | largest difference 4·10^-7 micrometre |
| `step2_raytracer_asymmetric` | rotated water tank off centre, with a rotated LXe trapezoid off centre inside. Four FVs: rotated box, box with a cylindrical hole, torus, FV taken from the placed trapezoid. 20 000 rays each: every interval boundary separates inside from outside within 1 micrometre; points every millimetre along the ray are inside exactly when they lie in an interval | no deviation |
| | rays with two intervals for the two FVs that are not convex | 477 and 226 rays |
| | FV taken from the trapezoid: FV path against the navigator path in that volume | largest difference 10^-8 micrometre |

Cost per ray: 0.14 to 0.3 microseconds for these geometries, 1.8 microseconds
with the torus FV (the torus needs a quartic equation per crossing).

## Limits

- The FV command `/fastmc/fv/volume` needs a volume that is placed once.
  Reflected placements are not supported.
- The segments follow the mass geometry. Volumes of a parallel world are not seen.
