# Tutorial

Three runs of the example application and one analysis script, about 5 minutes
on a computer with 4 threads. They show the usual way of working with `fastmc`:

1. check the accelerated simulation against standard Geant4 where standard
   Geant4 has enough events;
2. run the accelerated simulation where standard Geant4 has (almost) none;
3. read the output and compute rates, errors and the acceleration factor.

Build first ([Installation](installation.md)). The runs below are started in
the build folder, so their output files go there:

```bash
cd build
```

## The detector and the source

Preset `size-xenonnt` (file `presets/size_xenonnt.mac`, [Example geometries](geometries.md)): a xenon target of
radius 65 cm and height 150 cm (5.8 t), 1 cm PTFE, a xenon skin of 7 cm, a
titanium cryostat with two walls of 1 cm and 5 cm of vacuum between them, and
water. The target and the skin are active volumes. The source is gamma rays of
1 MeV, uniform in the inner titanium vessel.

The settings shared by the runs are in `macros/tutorial_common.mac` (in `examples/detector/`, where
the application looks up macros):

```
/control/execute presets/size_xenonnt.mac

/fastmc/active/add Target                   # volumes where a deposit is seen
/fastmc/active/add Skin

/fastmc/gamma/doppler true               # gamma physics of the kernel
/fastmc/gamma/rayleigh true
/fastmc/gamma/trackElectrons true
/fastmc/gamma/electronThreshold 10 keV
/fastmc/windowMargin 30 keV
/fastmc/followOut all                    # needed with material behind the active volumes
/fastmc/passiveScatters true
/fastmc/companions true
/fastmc/clusterSites true                # sites merged within 3 mm, as below
/fastmc/nscatter 1 2 3 4

/fastmc/analog/mode deposits             # standard Geant4: real deposits,
/fastmc/analog/clusterRadius 3 mm        # merged into sites within 3 mm
```

Each option is explained on the page of its topic; [Use in your own
application](usage.md) has the full list of commands.

## Run 1 and 2: the check

A relaxed selection where standard Geant4 is efficient: the whole target as
fiducial volume and no energy window.

```bash
./examples/detector/detector macros/tutorial_standard.mac    # standard Geant4, 5×10⁵ primaries
./examples/detector/detector macros/tutorial_check.mac       # accelerated, 10⁵ primaries
```

The two macros differ in the mode, `/fastmc/analog/enable true` (standard
Geant4, written in the same format) or `/fastmc/enable true` (accelerated), and
in the output file, the random seeds and the number of primaries. Both have

```
/fastmc/fv/cylinder 65 150 0 0 0 cm
```

## Run 3: the fiducial volume

The fiducial volume of 4 t, 7.83 cm of xenon to every face of the target, and
the energy window of a dark matter search:

```bash
./examples/detector/detector macros/tutorial_accelerated.mac  # accelerated, 3×10⁵ primaries
```

```
/fastmc/fv/cylinder 57.17 134.34 0 0 0 cm
/fastmc/window 0 250 keV
```

The output files are `tutorial_standard.h5`, `tutorial_check.h5` and
`tutorial_accelerated.h5` in the folder where the application runs, here `build/`.

## Analysis

```bash
python ../examples/analysis/tutorial.py .
```

The argument is the folder with the three files. The script prints the table
below and writes the figure `tutorial.png` into the same folder.

It uses the analysis module `analysis/fmc.py`
([Plain Geant4 reference and analysis](analysis.md)). The core of it, run from
the build folder:

```python
import sys
sys.path.insert(0, "../analysis")                         # folder of fmc.py
import numpy as np
import fmc

edges = np.arange(0.0, 251.0, 25.0)                       # keV

run = fmc.load("tutorial_accelerated.h5")                 # one row per weighted event
mask = run.select(nsites=1, edep=(0.0, 250.0))            # single sites, 0 to 250 keV
score = fmc.score(run, mask)                              # rate per primary and its error
alpha, _ = fmc.alpha(score)                               # acceleration factor
values, errors = fmc.histogram(run, "edep", edges, mask)  # weighted spectrum per primary
```

A standard Geant4 file is read the same way; its events have weight 1.
`run.events` is a pandas data frame with, per event, the weight and the weight
factors `p1` to `p4`, the summed deposit `edep`, the number of sites `nsites`,
the number of scatters in passive material before the kernel call `npassive`,
and more ([Output files](output.md)). The tables of the file itself (events,
sites, path of the walker, run information) come from `fmc.read_tables`.

Output of one run of the tutorial (your numbers differ within the errors):

```text
standard Geant4, whole target, all deposits: 500000 primaries, 19362 events in the file
  1 site(s): rate 6.120e-03 +- 1.1e-04 per primary   (3060 events; acceleration factor 1; variance of the variance 0.00032)
  2 site(s): rate 1.263e-02 +- 1.6e-04 per primary   (6314 events; acceleration factor 1; variance of the variance 0.00015)
  3 site(s): rate 1.072e-02 +- 1.5e-04 per primary   (5359 events; acceleration factor 1; variance of the variance 0.00018)

accelerated, whole target, all deposits: 100000 primaries, 358951 events in the file
  1 site(s): rate 6.328e-03 +- 1.5e-04 per primary   (226121 events; acceleration factor 3; variance of the variance 0.006)
  2 site(s): rate 1.239e-02 +- 1.7e-04 per primary   (72719 events; acceleration factor 4; variance of the variance 0.0018)
  3 site(s): rate 1.030e-02 +- 1.3e-04 per primary   (42071 events; acceleration factor 6; variance of the variance 0.0015)

accelerated, fiducial volume of 4 t, 0 to 250 keV: 300000 primaries, 555528 events in the file
  1 site(s): rate 3.112e-07 +- 2.3e-08 per primary   (460416 events; acceleration factor 1,978; variance of the variance 0.039)
  2 site(s): rate 5.533e-08 +- 5.2e-09 per primary   (74249 events; acceleration factor 6,894; variance of the variance 0.059)
  3 site(s): rate 6.974e-09 +- 1.9e-09 per primary   (18472 events; acceleration factor 6,707; variance of the variance 0.4)
  (variance of the variance above 0.1: the error is not reliable yet, run more primaries)

accelerated / standard, whole target:
  1 site(s): 1.034 +- 0.031
  2 site(s): 0.981 +- 0.018
  3 site(s): 0.961 +- 0.018

fiducial volume, single sites below 250 keV: 3.11e-07 per primary, i.e. 0.2 events expected in the 500000 primaries of the standard run

mean weight factors of single-site events in the fiducial volume:
  p1 0.000328  p2 0.816  p3 0.308  p4 0.983
  share of the rate from photons that scattered in passive material first: 20%
```

![Tutorial](img/tutorial.png)

How to read it:

- **The check.** In the whole target the two simulations agree within about
  two standard deviations. There is no
  self-shielding there, so the accelerated simulation gains little (acceleration
  factor 3 to 6): this selection is for the check, not for production.
- **The fiducial volume.** Standard Geant4 would need about 3×10⁶ primaries for
  one single-site event below 250 keV. The accelerated simulation has the rate to
  7 % with 3×10⁵ primaries, and the spectrum. The acceleration factor is about 2000
  for single and 7000 for double sites. In computing time the gain is smaller:
  here a primary of the accelerated simulation costs about 10 times more than a
  standard one ([Plain Geant4 reference and analysis](analysis.md#speed)).
- **The weights.** The photon reaches the fiducial volume without interaction
  with a probability of 3×10⁻⁴ (`p1`); that is the self-shielding. A fifth of the
  rate comes from photons that scattered in the cryostat or the PTFE first.
- **The error.** Always look at the variance of the variance. Above 0.1, as for
  three sites here, a few primaries carry much of the weight and the quoted
  error is not reliable: run more primaries.

## Your own detector

The same steps hold for your own geometry ([Use in your own
application](usage.md)): name the active volumes, choose the fiducial volume
and the window, check against standard Geant4 with a relaxed selection, and
then run the accelerated simulation with the real selection.
