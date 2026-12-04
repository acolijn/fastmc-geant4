# Example geometries

The example application `examples/detector` holds one parametrised cylindrical
detector of liquid xenon or argon. Every dimension is a macro command, and a preset is a
macro file in `examples/detector/presets/`.

The cylinders belong to this example only. The library itself works with any Geant4
geometry and any shape of the fiducial volume ([Use in your own application](usage.md)).

## Layers

Coaxial cylinders, from the inside out. A layer adds its thickness to the radius
and to the top and the bottom. A thickness of 0 removes the layer; all layer thicknesses are 0
unless a preset or a command sets them. Lengths are in cm if no unit is given.

| Layer | Volume name | Material | Command |
| --- | --- | --- | --- |
| Target | `Target` | liquid xenon or argon | `/detector/targetRadius` (default 65 cm), `/detector/targetHeight` (default 150 cm) |
| Reflector | `PTFE` | `G4_TEFLON` | `/detector/ptfeThickness` |
| Skin | `Skin` | as the target | `/detector/skinThickness` |
| Inner cryostat vessel | `InnerVessel` | `/detector/vesselMaterial` | `/detector/innerVesselThickness` |
| Vacuum gap | `VacuumGap` | `G4_Galactic` | `/detector/vacuumGap` |
| Outer cryostat vessel | `OuterVessel` | `/detector/vesselMaterial` | `/detector/outerVesselThickness` |
| Water | `Water` | `G4_WATER` | `/detector/waterThickness` |

Before release 1.1.0 the target volume was named `LXe`, the skin `LXeSkin`, and the target was set
with `/detector/lxeRadius`, `lxeHeight` and `lxeDensity`. These names still work in macros, with a
warning: the example registers `LXe` and `LXeSkin` as old names of `Target` and `Skin`
(`FmcConfig::AddVolumeAlias`; the commands that take a volume name translate them), and keeps the old
`/detector/` commands. Output files of new runs carry the new names. The material is still named `LXe`.

Further commands: `/detector/targetDensity` for the liquid of target and skin (default
2.953 g/cm3; g/cm3 if no unit is given) and `/detector/vesselMaterial` (default `G4_Ti`). All
`/detector/` commands must be given before `/run/initialize`.

The liquid xenon is natural xenon with its isotopes, so that the neutron
high-precision data are used per isotope.

### Argon target

`/detector/targetElement Ar` fills the target and the skin with liquid argon (material `LAr`,
natural argon, 87 K) and sets the density to 1.396 g/cm3; `Xe` (default) gives liquid xenon of
2.953 g/cm3. Give it after the preset, which sets the xenon density, and before any
`/detector/targetDensity` of your own. Nothing else changes: the library builds the Compton
sampling for every one-element material in the geometry, with the incoherent scattering function
S(x) of that element from G4EMLOW, and takes all cross-sections from Geant4. In `fmcrun` the
setting is `target_element="Ar"`, in the web form "Target liquid". The test `step6a_argon` runs
gammas and neutrons in the paper cylinder filled with argon and compares the kernel with plain
Geant4 (matched physics, 1 to 3 interactions); argon has not been studied beyond that.

## Presets

| Preset | Files | Content |
| --- | --- | --- |
| `paper` | `presets/paper.mac`, source `paper_source.mac` | bare xenon cylinder, R = 65 cm, h = 150 cm, density 3.0 g/cm3, as in the paper and the Python code. Fiducial volume of the paper: R = 57 cm, h = 134 cm |
| `shielded` | `presets/shielded.mac`, source `shielded_source.mac` | paper cylinder with 5 mm PTFE, 2 cm steel vessel and 50 cm water; source in the steel |
| `cryostat` | `presets/cryostat.mac`, sources `cryostat_source_innervessel.mac`, `_outervessel.mac`, `_ptfe.mac` | paper cylinder, 1.5 cm PTFE, 4 cm xenon skin, 0.7 cm titanium inner vessel, 5 cm vacuum, 0.7 cm titanium outer vessel, 50 cm water. Active volumes `Target` and `Skin`. Not the dimensions of a real experiment |
| `size-xenonnt`, `size-lz`, `size-xlzd60`, `size-xlzd80` | `presets/size_<name>.mac`, sources `size_<name>_source_innervessel.mac`, `_outervessel.mac` | four target sizes with the same layers: 1 cm PTFE, 7 cm xenon skin, 1 cm titanium inner vessel, 5 cm vacuum, 1 cm titanium outer vessel, 50 cm water; xenon of 2.9 g/cm³. Active volumes `Target` and `Skin`. See below |

### The four sizes

Target radius, height and fiducial mass are those of Table 1 of the XLZD design
book (arXiv:2410.17137). Only these follow the experiments; the layers around
the target are the same for all four and are not the design of any of them.
The fiducial volume is a centred cylinder with the fiducial mass of that table
and the same distance to the target surface (the inner face of the PTFE) on
all sides. The form of the [dashboard](webapp.md) fills it in when the preset is chosen.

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
target cylinder of the paper with isotropic direction.

## Physics list

`Shielding` (neutron high-precision data) with the electromagnetic part
replaced by `G4EmLivermorePhysics`, whose Compton model includes the
scattering function of the bound electrons.

An optional second argument of the application chooses the electromagnetic physics:
`livermore` (default), `option4`, `penelope`, `option3` or `standard`, for example (macro
`examples/detector/macros/paper_gamma_1MeV.mac`)

```bash
./build/examples/detector/detector macros/paper_gamma_1MeV.mac option4
```

With `/fastmc/gamma/rayleigh true` the Rayleigh model needs a separate angular generator:
`penelope` stops the run then ([Rayleigh scattering](rayleigh.md)).
