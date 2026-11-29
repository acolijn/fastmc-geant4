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
| `shielded` | `presets/shielded.mac`, source `shielded_source.mac` | paper LXe with 5 mm PTFE, 2 cm steel vessel and 50 cm water; source in the steel |
| `cryostat` | `presets/cryostat.mac`, sources `cryostat_source_innervessel.mac`, `_outervessel.mac`, `_ptfe.mac` | paper LXe, 1.5 cm PTFE, 4 cm LXe skin, 0.7 cm titanium inner vessel, 5 cm vacuum, 0.7 cm titanium outer vessel, 50 cm water. Active volumes `LXe` and `LXeSkin`. Not the dimensions of a real experiment |
| `size-xenonnt`, `size-lz`, `size-xlzd60`, `size-xlzd80` | `presets/size_<name>.mac`, sources `size_<name>_source_innervessel.mac`, `_outervessel.mac` | four target sizes with the same layers: 1 cm PTFE, 7 cm LXe skin, 1 cm titanium inner vessel, 5 cm vacuum, 1 cm titanium outer vessel, 50 cm water; xenon of 2.9 g/cm³. Active volumes `LXe` and `LXeSkin`. See below |

### The four sizes

Target radius, height and fiducial mass are those of Table 1 of the XLZD design
book (arXiv:2410.17137). Only these follow the experiments; the layers around
the target are the same for all four and are not the design of any of them.
The fiducial volume is a centred cylinder with the fiducial mass of that table
and the same distance to the target surface (the inner face of the PTFE) on
all sides. The form of the dashboard fills it in when the preset is chosen.

| Preset | Target R x h (cm) | Target mass (t) | Fiducial mass (t) | Fiducial volume R x h (cm) | Distance to the target surface (cm) |
| --- | --- | --- | --- | --- | --- |
| `size-xenonnt` | 65 x 150 | 5.8 | 4.0 | 57.17 x 134.34 | 7.83 |
| `size-lz` | 75 x 150 | 7.7 | 5.5 | 67.08 x 134.16 | 7.92 |
| `size-xlzd60` | 149 x 297 | 60.1 | 48 | 138.28 x 275.55 | 10.72 |
| `size-xlzd80` | 149 x 396 | 80.1 | 64 | 137.31 x 372.61 | 11.69 |

`size-xenonnt` is the geometry of the validation and the results of the paper.
Test `step9s_size_presets`: the fiducial masses, a short gamma run per size and
source, a neutron run in the largest, and the form.

## Source

Primaries come from the Geant4 general particle source (`/gps/` commands).
`presets/paper_source.mac` places the source uniformly on the surface of the
LXe cylinder of the paper with isotropic direction.

## Physics list

`Shielding` (neutron high-precision data) with the electromagnetic part
replaced by `G4EmLivermorePhysics`, whose Compton model includes the
scattering function of the bound electrons.
