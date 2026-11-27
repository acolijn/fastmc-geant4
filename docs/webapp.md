# Web application

A small local web application to steer runs and look at the results
(step 5b, first version). It is a front end only: it writes a macro, starts
the example application, and shows the output. Everything it does can also be
done by hand with the macro it shows.

```
conda activate fastmc
streamlit run webapp/app.py
```

The browser opens at `http://localhost:8501`. The application looks for the
executable in `build/examples/detector/detector` (environment variable
`FASTMC_EXE` to change it) and keeps the runs in `webapp/runs/`
(`FASTMC_RUNS`).

## Pages

| Page | Content |
| --- | --- |
| **Setup** | the input form, a drawn cross-section of the geometry with fiducial volume and source, and the macro that will be run |
| **Runs** | table of all runs: mode, energy, primaries, state or progress, rate with error, acceleration factor, time. Open a run, reuse its settings, delete it |
| **Run detail**, Summary | events per primary with error, acceleration factor, primaries, weighted events; the same per number of sites, with c², variance of the variance, weight efficiency, largest share; the settings |
| **Run detail**, Spectra | weighted spectrum of the summed deposit, total and per number of sites |
| **Run detail**, Positions | r²–z map of the first site |
| **Run detail**, Weights | distributions of the weight and of p1 to p4; share of the largest weights |
| **Run detail**, Files | configuration, macro, log, event file, with download |
| **Compare** | two or more runs, the first as reference: table of rates, ratios and differences / errors in a deposit range; overlaid spectra and their ratio |

Every plot can be saved as PDF, and its numbers as CSV.

## Inputs

| Input | Choices in this version |
| --- | --- |
| Geometry | preset `paper` |
| Particle | gamma |
| Run mode | `kernel`; `analog-gamma` and `analog-deposits` (plain Geant4, see [Plain Geant4 reference](analysis.md)) |
| Energy | one energy, or a built-in set of lines: Co-60, K-40, Tl-208, main lines of the Th-232 and U-238 chains |
| Geant4 electromagnetic physics | livermore, option4, penelope, standard |
| Fiducial volume | centred cylinder: radius and height |
| Selection | recoil window on the summed deposit; numbers of interactions |
| Kernel physics | scattering function on or off; shell binding and Doppler broadening on or off |
| Run | primaries, threads, random seed |

## Run folders

Each run has a folder `webapp/runs/<date-time>/`:

| File | Content |
| --- | --- |
| `config.json` | the settings of the form |
| `events.mac` | the macro that was executed |
| `events.log` | output of the application |
| `events.h5` | the weighted events ([Output files](output.md)) |
| `status.json` | state, start time, duration |

Runs are started in the background; the page Runs shows the progress.

## How it is built

- `webapp/backend.py`: run folders, starting runs, numbers. All numbers come
  from `analysis/fmc.py`, runs are started with `analysis/fmcrun.py`. The web
  application and the tests therefore use the same code.
- `webapp/app.py`: the pages, with [Streamlit](https://streamlit.io).

## Validation (step 5b)

Test `step5b_webapp`:

| Check | Result |
| --- | --- |
| a run started through the back end gives the same event tables as its macro run by hand | identical |
| a second run from the stored configuration | identical |
| numbers shown against `analysis/fmc.py` on the same file | equal |
| run started in the background, with the Co-60 source | finishes; primaries of 1173.2 and 1332.5 keV |
| the four pages render (Streamlit test client) | no error |

## Not yet in this version

Later steps add their switches: electron tracking, passive scatters and the
shielded geometry, neutrons, splitting, the XLZD-like preset. Not built yet:
source inside a volume, uploaded spectrum file, fiducial volumes other than a
centred cylinder, contributions per passive material.
