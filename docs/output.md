# Output files

The library writes one thing: the weighted events, as energy deposits in the
fiducial volume (FV) with position and weight. Detector response and analysis
start from this file.

```
/fastmc/output/file events.h5
```

The format follows from the extension:

| Extension | Format | Needs |
| --- | --- | --- |
| `.h5`, `.hdf5` | HDF5 (default) | HDF5 C library; CMake option `FMC_WITH_HDF5`, on by default |
| `.root` | ROOT | ROOT; CMake option `FMC_WITH_ROOT`, off by default |
| anything else | CSV text | nothing |

`/fastmc/output/format hdf5|root|csv` overrides the extension. The file is
written by the library itself, from all threads, and is closed when the
application ends. It does not use the `G4AnalysisManager` of the application.

## Tables

Three tables, linked by `event`, the index of the weighted event in the file.
Energies in keV, lengths in mm.

`events` — one row per weighted event

| Column | Meaning |
| --- | --- |
| `event` | index of the weighted event |
| `primary` | Geant4 event number of the primary. Several weighted events can share one primary; the error of a rate is computed per primary |
| `nscatter` | number of forced interactions (kernel) or number of sites (plain Geant4 mode) |
| `weight` | weight of the event |
| `p1`, `p2`, `p3`, `p4` | the weight factors ([kernel](kernel.md)) |
| `particle` | primary particle |
| `e0` | energy of the primary |
| `x0`, `y0`, `z0` | start point of the primary |
| `volume0`, `material0` | volume and material where the primary started |
| `npassive` | number of scatters in passive material before the kernel start |
| `nrayleigh` | number of Rayleigh scatters on the photon path of the kernel (option `/fastmc/gamma/rayleigh`) |

Run information also holds `incomplete_rays`: kernel calls that gave no event
because a ray did not reach the world boundary (geometry problem; should be 0).
Sites have the column `edep_nr`: the part of `edep` that is a nuclear recoil
([Neutrons](neutrons.md)).
| `nsites` | number of deposits in the FV |

`sites` — one row per energy deposit in the FV

| Column | Meaning |
| --- | --- |
| `event`, `site` | event index; 0, 1, ... in the order of the interactions |
| `x`, `y`, `z` | position |
| `edep` | deposited energy |
| `process` | `compt`, `phot`, or `edep` (clustered real deposits of the plain Geant4 mode) |

`path` — one row per scatter of the particle on its way to the FV

| Column | Meaning |
| --- | --- |
| `event`, `step` | event index; 0, 1, ... in order |
| `x`, `y`, `z` | position of the scatter |
| `volume`, `material` | where it happened |
| `process` | Geant4 process name |
| `particle` | particle after the scatter |
| `e_in`, `e_out` | energy before and after |

## Layout per format

- **HDF5**: groups `events`, `sites`, `path`, one dataset per column
  (compressed). Text columns are stored as integers with the names in the
  attribute `names` of the dataset. Run information as attributes of the file
  (`mode`, `primaries`, `kernel_calls`, `weighted_events`, `wall_seconds`) and
  of the group `settings` (every `/fastmc/` command with its value).
- **ROOT**: trees `events`, `sites`, `path` with the same columns; text
  columns as strings. Run information as `TParameter` and `TNamed` objects,
  settings in the directory `settings`.
- **CSV**: one line per site with the event columns repeated; no `path`
  table. Run information in `<file>.meta.json`.

The number of primaries is part of the run information. It is needed for
every rate, and it cannot be found from the events: primaries without an event
leave no row.

## Reading in Python

```python
import sys; sys.path.insert(0, "analysis")
import fmc

events, sites, path, info = fmc.read_tables("events.h5")   # pandas data frames
run = fmc.load(["run1.h5", "run2.h5"])                      # one row per weighted event
result = fmc.score(run, run.select(nsites=1, edep=(0, 250)))
print(result["rate"], result["error"])
```

See [Analysis](analysis.md).

## Validation (step 5o)

Test `step5o_output`: the same kernel run (same seed, 50 000 primaries, 1 and 2
interactions, window 0 to 250 keV) written in the three formats.

| Check | Result |
| --- | --- |
| tables from HDF5 and from ROOT, column by column | identical: 30 212 events, 45 318 sites |
| event table of the analysis module from CSV, HDF5, ROOT | identical (CSV to its 9 digits) |
| run information read back | primaries, mode and all settings present |
| run started again from the settings stored in the file | same events and sites |

Sizes for this run: CSV 6.6 MB, HDF5 about a third of that.
