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
 events with deposit in target  : 470
 ...
```

Macros and presets are looked up relative to `examples/detector/`, so the
command works from any directory. Without an argument the application opens an
interactive session.

## On an HTCondor cluster

Runs can be split into jobs on a batch cluster with HTCondor and started from the
dashboard on your own computer over ssh ([Dashboard](webapp.md)). The scripts in
Everything goes into one folder, here `<base>`; nothing outside it is changed.

| Folder | Content |
| --- | --- |
| `fastmc-geant4/` | the checkout |
| `env/` | a conda environment by prefix, from `environment-stbc.yml`: Geant4 11.3.2 with its data sets, compilers, Python with numpy, scipy, pandas, h5py, matplotlib |
| `runs/` | run folders |
| `site/` | settings of the site: `site.sh` (limits) and `condor.extra` (extra lines of every job description), made from the examples in `cluster/` and not overwritten by updates |

```bash
ssh <login node>
mkdir -p <base> && cd <base>
git clone https://github.com/acolijn/fastmc-geant4.git
fastmc-geant4/install/install_stbc.sh --conda <conda installation>
```

The script (`--tests` to run the whole test suite at the end):

1. checks the conda installation and the free disk space (15 GB needed);
2. creates `env/` if it is not there, and `site/` from the examples in `cluster/`;
3. builds the library and the application (`build/`);
4. makes a short run (`install/check_run.sh`) and prints its rate;
5. prints the settings for the store on your computer.

It can be started again; steps that are done are skipped. No existing conda
environment is touched.

| What | How |
| --- | --- |
| environment in a shell | `source <base>/fastmc-geant4/setup_fastmc.sh` |
| update | `install/update.sh` (git pull, build, check run), or the button on the page Setup |
| limits and batch settings | `<base>/site/site.sh` (jobs per run, per user, memory), `<base>/site/condor.extra` (extra lines of the submit file, for example the operating system of the job or the job category). Another place: `FASTMC_SITE` |
| store on your computer | page Setup of the dashboard: kind `ssh`, the login node, runs `<base>/runs`, software `<base>/fastmc-geant4` |

Keep one place where code is changed: change and commit on your own computer,
push, and pull on the cluster. The dashboard refuses to start runs from a
checkout on the cluster with uncommitted changes.

Results of two machines with different compilers or processors agree
statistically; with the same seed they are equal to rounding.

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
application](usage.md). What is tested: [Validation](validation.md).

The library reads its data tables from the `data/` directory of the source
tree it was built from. Set the environment variable `FASTMC_DATA` to use
another location.
