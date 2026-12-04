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
| `pm` | 1/m when m particles of the decay that start kernel events have sites in the fiducial volume, else 1 ([Companions](companions.md)); weight = walker weight × p1 p2 p3 p4 pm p_roulette |
| `p_roulette` | 1/q if the start point survived the Russian roulette, else 1 (option `/fastmc/roulette/use`); part of `weight` |
| `particle` | primary particle |
| `e0` | energy of the primary |
| `x0`, `y0`, `z0` | start point of the primary |
| `volume0`, `material0` | volume and material where the primary started |
| `npassive` | number of scatters in passive material before the kernel start |
| `nrayleigh` | number of Rayleigh scatters on the photon path of the kernel (option `/fastmc/gamma/rayleigh`) |
| `nsites` | number of deposits in the FV |
| `tracked` | 1 if particles of the event were handed to Geant4 (electrons with `/fastmc/gamma/trackElectrons`, secondaries of a neutron interaction, the particle that leaves the active volume); the sites are then the clustered Geant4 deposits |
| `edep_kernel` | summed deposit in the FV as the kernel made it, before any Geant4 tracking |

`sites` — one row per energy deposit in the FV

| Column | Meaning |
| --- | --- |
| `event`, `site` | event index; 0, 1, ... in the order of the interactions |
| `x`, `y`, `z` | position |
| `edep` | deposited energy |
| `process` | gammas: `compt`, `phot`, `conv`; neutrons: the name of the Geant4 process (`hadElastic`, `neutronInelastic`, `nCapture`, ...); `edep` for clustered deposits (plain Geant4 mode, tracked events, or merged sites) |
| `edep_nr` | the part of `edep` that is a nuclear recoil ([Neutrons](neutrons.md)) |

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
  attribute `names` of the dataset. **The numbering is per file**, in the
  order in which the names first appear: in one job file of a run 0 can be
  `gamma` and 1 `neutron`, in another the other way round. Always translate
  through `names` (as `fmc.read_tables` does); never cut on the integer.
  Run information as attributes of the file (`mode`, `units`, `primaries`,
  `kernel_calls`, `weighted_events`, `incomplete_rays`, `roulette_skipped`,
  `wall_seconds`) and of the group `settings` (every `/fastmc/` command with
  its value).
- **ROOT**: trees `events`, `sites`, `path` with the same columns; text
  columns as strings. Run information as `TParameter` and `TNamed` objects
  with the same names, settings in the directory `settings`.
- **CSV**: one line per site, with the event columns repeated. The header is

    ```
    event,nscatter,site,weight,p1,p2,p3,p4,e0_keV,x0_mm,y0_mm,z0_mm,x_mm,y_mm,z_mm,
    edep_keV,process,npassive,tracked,edep_kernel_keV,index,nrayleigh,edep_nr_keV,pm,p_roulette
    ```

    (one line in the file). Units are in the column names. Note the names:
    here `event` is the Geant4 event number of the primary (`primary` in the
    other formats) and `index` is the index of the weighted event (`event` in
    the other formats). The columns `particle`, `volume0`, `material0` and
    `nsites` and the `path` table are not written. Run information in
    `<file>.meta.json` (`mode`, `primaries`, `kernel_calls`,
    `weighted_events`, `incomplete_rays`, `roulette_skipped`,
    `wall_seconds`, `settings`).

Run information in all formats holds `incomplete_rays`: kernel calls that gave
no event because a ray did not reach the world boundary (geometry problem;
should be 0), and `roulette_skipped`: kernel calls skipped by the Russian
roulette (counted in `kernel_calls`).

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

## Test

Test `step5o_output`: the same kernel run (same seed, 50 000 primaries, 1 and 2
interactions, window 0 to 250 keV) written in the three formats.

| Check | Result |
| --- | --- |
| tables from HDF5 and from ROOT, column by column | identical: 30 212 events, 45 318 sites |
| event table of the analysis module from CSV, HDF5, ROOT | identical (CSV to its 9 digits) |
| run information read back | primaries, mode and all settings present |
| run started again from the settings stored in the file | same events and sites |

Sizes for this run: CSV 6.6 MB, HDF5 about a third of that.

## Cross-sections of Geant4 (group `physics`)

Every run, kernel or plain Geant4, stores the cross-sections that Geant4 uses
in the tracking, for the physics list and the materials of that run. Nothing
of fastmc is in these numbers. They are for looking at the physics of a run
afterwards (tabs on the run page of the dashboard).

| | Gammas | Neutrons |
| --- | --- | --- |
| Quantity | attenuation coefficient per process, 1/cm | macroscopic cross-section per process, 1/cm |
| Processes | `phot`, `compt`, `conv`, `Rayl` | every hadronic process of the neutron (`hadElastic`, `neutronInelastic`, `nCapture`, `nFission`) |
| Geant4 call | `G4EmCalculator::GetCrossSectionPerVolume` | cross-section store of the process (`ComputeCrossSection`), as for the mean free path |
| Energies | 1 keV to 20 MeV, 200 per decade | 1 meV to 20 MeV, 100 per decade |
| Materials | all materials of the geometry, with density (g/cm³) | the same |

Layout:

- HDF5: `physics/gamma/energy` (MeV), `physics/gamma/<material>/<process>`
  (1/cm), attribute `density` (g/cm³) per material; the same under
  `physics/neutron`. The group `physics` has the attributes `units` and
  `source`.
- ROOT: tree `physics` with one row per value: `particle`, `material`,
  `density`, `process`, `energy`, `value` (MeV, 1/cm, g/cm³).
- CSV: file `<name>.physics.csv` with the columns `particle,material,density_g_cm3,process,energy_MeV,value_per_cm`.

In Python: `fmc.read_physics(path)`.

To know when reading the curves:

- The values are exact Geant4 values at the grid energies. Between two grid
  energies nothing is drawn but a line: narrow neutron resonances and the
  exact place of an absorption edge are not resolved.
- Below about 1 eV to 1 keV the high-precision neutron data are averaged over
  the thermal motion of the target with random numbers, so these values carry
  a small statistical noise. The tables are made with a random engine of
  their own (fixed seed): they are the same in every run, and the random
  sequence of the run is not touched.
- Cost: about a second at the start of a run; about 0.3 MB in the file.
- Test `step9p_physics_tables`: the stored xenon values at 1 MeV times a chord
  length equal the optical depth the kernel uses (gammas 3.37403, neutrons
  1.8256), and the three formats agree.
