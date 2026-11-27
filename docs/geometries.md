# Example geometries

The example application `examples/detector` holds one parametrised cylindrical
liquid xenon detector. Every dimension is a macro command, and a preset is a
macro file in `examples/detector/presets/`.

## Layers

Coaxial cylinders, from the inside out. A layer adds its thickness to the radius
and to the top and the bottom. A thickness of 0 removes the layer.

| Layer | Volume name | Material | Command |
| --- | --- | --- | --- |
| LXe target | `LXe` | liquid xenon | `/detector/lxeRadius`, `/detector/lxeHeight` |
| Reflector | `PTFE` | `G4_TEFLON` | `/detector/ptfeThickness` |
| LXe skin | `LXeSkin` | liquid xenon | `/detector/skinThickness` |
| Inner cryostat vessel | `InnerVessel` | `/detector/vesselMaterial` | `/detector/innerVesselThickness` |
| Vacuum gap | `VacuumGap` | `G4_Galactic` | `/detector/vacuumGap` |
| Outer cryostat vessel | `OuterVessel` | `/detector/vesselMaterial` | `/detector/outerVesselThickness` |
| Water | `Water` | `G4_WATER` | `/detector/waterThickness` |

Further commands: `/detector/lxeDensity` (default 2.953 g/cm3) and
`/detector/vesselMaterial` (default `G4_Ti`). All `/detector/` commands must be
given before `/run/initialize`.

The liquid xenon is natural xenon with its isotopes, so that the neutron
high-precision data are used per isotope.

## Presets

| Preset | Status | Content |
| --- | --- | --- |
| `paper` | available | bare LXe cylinder, R = 65 cm, h = 150 cm, density 3.0 g/cm3, as in the paper and the Python code. Fiducial volume of the paper: R = 57 cm, h = 134 cm |
| `shielded` | planned (step 6) | paper LXe with PTFE, steel vessel and water |
| `xlzd` | planned (step 9) | large detector resembling XLZD in size: about 3 m diameter and height, PTFE, LXe skin, titanium double-wall cryostat with vacuum gap, water |

## Source

Primaries come from the Geant4 general particle source (`/gps/` commands).
`presets/paper_source.mac` places the source uniformly on the surface of the
LXe cylinder of the paper with isotropic direction.

## Physics list

`Shielding` (neutron high-precision data) with the electromagnetic part
replaced by `G4EmLivermorePhysics`, whose Compton model includes the
scattering function of the bound electrons.
