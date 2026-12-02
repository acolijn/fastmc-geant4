# Installation

## Requirements

- Geant4 11.0 or later, with the data sets G4EMLOW and G4NDL
- A C++17 compiler and CMake 3.16 or later
- For the tests and the analysis: Python with numpy, scipy, matplotlib, uproot

The repository contains a conda environment with all of these, with Geant4
pinned to 11.3.2.

## Environment

```bash
conda env create -f environment.yml
conda activate fastmc
```

This installs Geant4 with its data sets, ROOT, the compilers and the Python
packages from conda-forge. It takes a few gigabytes of disk space.

## Build

```bash
cmake -S . -B build -G Ninja
cmake --build build
```

| CMake option | Default | Meaning |
| --- | --- | --- |
| `FASTMC_BUILD_EXAMPLES` | `ON` | build the example detector application |
| `FASTMC_BUILD_SPIKES` | `ON` | build the technical spikes of step 0 |

## Test

```bash
cd build
ctest --output-on-failure
```

The Python tests that need no Geant4 (analysis maths, run store helpers, the run form and its
macro) run on their own in a second:

```bash
pytest tests/python
```

GitHub Actions runs them, and the strict build of this manual, on every pull request.

## First run

```bash
cd build
./examples/detector/detector macros/paper_gamma_1MeV.mac
```

This runs 1000 gammas of 1 MeV from the surface of the liquid xenon cylinder of
the paper, with plain Geant4, and prints a run summary:

```text
--- run summary ---------------------------------------------
 events                         : 1000
 events with deposit in LXe     : 470
 ...
```

Macros and presets are looked up relative to `examples/detector/`, so the
command works from any directory. Without an argument the application opens an
interactive session.

## On the STBC cluster

For runs on STBC started from the dashboard on the laptop
([Dashboard](webapp.md#a-store-on-another-machine-stbc)). Everything goes into
one folder, here `/data/<group>/<user>/fastmc`; nothing outside it is changed
(no other conda environment, no shell start-up file).

| Folder | Content |
| --- | --- |
| `fastmc-geant4/` | the checkout |
| `env/` | a new conda environment by prefix, from `environment-stbc.yml`: Geant4 11.3.2 with its data sets, compilers, Python with numpy, scipy, pandas, h5py, matplotlib. No ROOT, no Jupyter, no documentation tools |
| `runs/` | run folders |

```bash
ssh stbc-i1
mkdir -p /data/<group>/<user>/fastmc && cd /data/<group>/<user>/fastmc
git clone https://github.com/acolijn/fastmc-geant4.git
fastmc-geant4/install/install_stbc.sh
```

The script (`--conda DIR` for another conda installation than
`/data/xenon/xams_v2/anaconda/miniforge`; `--tests` to run the whole test
suite at the end):

1. checks the conda installation and the free disk space (15 GB needed);
2. creates `env/` if it is not there; an incomplete `env/` stops the script;
3. builds the library and the application with the compilers of the
   environment (`build/`);
4. makes a short run (`install/check_run.sh`: 20 000 primaries, seed 5) and
   prints its rate;
5. prints the lines for the store on the laptop.

It can be started again; steps that are done are skipped. The environment is
made with the conda installation that is already on STBC (that of XAMS); conda
itself is not installed, no existing environment is touched, and CVMFS is not
used. Geant4 version and data sets are those of the laptop (`geant4=11.3.2`
in both environment files). The downloaded packages are removed at the end.

The code comes from GitHub and only from there: a change is committed on the
laptop, pushed to GitHub, and pulled on STBC.

Afterwards:

| What | How |
| --- | --- |
| environment in a shell | `source /data/<group>/<user>/fastmc/fastmc-geant4/setup_fastmc.sh` |
| update | `install/update.sh` (git pull, build, check run), or the button on the page Setup |
| limits and batch settings | `stbc/site.sh` (jobs per run, per user, memory), `stbc/condor.extra` (job category) |
| store on the laptop | page Setup: kind `ssh`, host `stbc-i1`, runs `/data/<group>/<user>/fastmc/runs`, software `/data/<group>/<user>/fastmc/fastmc-geant4` |

Rule for the two checkouts: changes are made on the laptop, pushed to GitHub,
and pulled on STBC. The dashboard refuses to start runs from a checkout on STBC with
uncommitted changes.

Installed on 29 November 2026: environment 4.4 GB, Geant4 11.3.2, gcc 15.3,
data sets identical to those of the laptop. Check run on the login node
(kernel, 20 000 primaries, seed 5): 12 282 events, 2.217×10⁻⁵ ± 0.13×10⁻⁵ per
primary; the laptop gives 12 282 events and 2.123×10⁻⁵ ± 0.12×10⁻⁵. The number
of events is the same, the weights are not: the results of the two machines
(macOS arm64 with clang, Linux x86-64 with gcc) are not identical event by
event, so comparisons between them are statistical.

First run on worker nodes, 29 November (`stbc:000001`, kernel, 100 000
primaries in 2 jobs): done. HTCondor on STBC needs the line `+UseOS = "el9"`
(in `stbc/condor.extra`): the job runs in a container with the system of the
login node. Event loop 5.1×10⁻⁵ s per primary on a worker (laptop 1.4×10⁻⁵),
95 MB memory. Against the same two jobs on the laptop the rates agreed within errors but
were not identical: two random numbers of the Compton sampling were taken in
another order by gcc than by clang. After the correction (commit 5091c13) the
same seed gives the same events on both machines: 12 282 events and 18 423
sites in the same order, floating-point values equal to rounding (largest
relative difference 8×10⁻¹³), rate 2.12342459862609×10⁻⁵ on both. The numbers
of the check run given above are from before this correction.

## Using the library in your own application

```cmake
add_subdirectory(fastmc-geant4)
target_link_libraries(myApp PRIVATE fastmc ${Geant4_LIBRARIES})
```

```cpp
#include "fastmc/FmcPhysics.hh"

physicsList->RegisterPhysics(new FmcPhysics());
```

This makes the `/fastmc/` macro commands available: [Use in your own
application](usage.md). What is built and tested: [Status](status.md).

The library reads its data tables from the `data/` directory of the source
tree it was built from. Set the environment variable `FASTMC_DATA` to use
another location.
