# Example application `detector`

A Geant4 application that uses the `fastmc` library. It builds one parametrised cylindrical
detector of liquid xenon or argon: a target, and optional layers of PTFE, a liquid skin, a
double-walled cryostat and water. Every dimension is a `/detector/` macro command; the
presets in `presets/` set the geometries of the documentation, and `macros/` holds a first
run and the tutorial runs.

The cylinders belong to this example only. The library works with any Geant4 geometry.

| Path | Content |
| --- | --- |
| `detector.cc`, `src/`, `include/` | main program, geometry, physics list, actions |
| `presets/` | geometries and sources (`/control/execute presets/<name>.mac`) |
| `macros/` | `paper_gamma_1MeV.mac` (plain Geant4, 1000 gammas) and the tutorial runs |

## Run

Build the repository first (see the top-level `README.md`). From the folder of the checkout:

```bash
./build/examples/detector/detector macros/paper_gamma_1MeV.mac
```

Macros and presets are found relative to this folder, so the command works from any
directory; output files go to the current directory. Without an argument the application
opens an interactive session. An optional second argument chooses the electromagnetic
physics: `livermore` (default), `option4`, `penelope`, `option3` or `standard`.

## Documentation

- [Example geometries](../../docs/geometries.md): layers, commands, presets, physics list
  ([online](https://acolijn.github.io/fastmc-geant4/geometries/))
- [Tutorial](../../docs/tutorial.md): three runs and their analysis
  ([online](https://acolijn.github.io/fastmc-geant4/tutorial/))
