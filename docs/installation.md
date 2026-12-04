# Installation

## Requirements

- Geant4 11.0 or newer, with the data sets G4EMLOW and G4NDL; tested with 11.3.2
- A C++17 compiler and CMake 3.16 or newer (3.20 or newer for `ctest --test-dir` below)
- The HDF5 C library, for the default output format; not needed with `-DFMC_WITH_HDF5=OFF`
- ROOT, only for ROOT output (`-DFMC_WITH_ROOT=ON`)
- Python 3 with numpy, pandas and h5py for the analysis module; scipy, matplotlib and uproot
  for some tests and figures. The tests need Python 3 when CMake configures the build

The repository contains a conda environment with all of these, with Geant4
pinned to 11.3.2.

All commands on this page are given in the folder of the checkout.

## Environment

Install conda first if you do not have it, for example
[Miniforge](https://github.com/conda-forge/miniforge). Then:

```bash
git clone https://github.com/acolijn/fastmc-geant4.git && cd fastmc-geant4
conda env create -f environment.yml
conda activate fastmc
```

This installs Geant4 with its data sets, HDF5, ROOT, the compilers and the Python
packages from conda-forge. It takes a few gigabytes of disk space.

## Build

```bash
cmake -S . -B build -G Ninja
cmake --build build
```

| CMake option | Default | Meaning |
| --- | --- | --- |
| `FMC_WITH_HDF5` | `ON` | write HDF5 files; needs the HDF5 C library |
| `FMC_WITH_ROOT` | `OFF` | also write ROOT files; needs ROOT |
| `FASTMC_BUILD_EXAMPLES` | `ON` | build the example detector application |
| `FASTMC_BUILD_TESTS` | `ON` | build the tests; needs Python 3 |

Options are given at the first `cmake` call, for example `-DFMC_WITH_ROOT=ON`. CSV output
needs no library.

## Test

The quick tests, as on every pull request:

```bash
ctest --test-dir build -L quick -j 4 --output-on-failure
```

The whole suite takes about 20 minutes with `-j 4`; it runs every night on GitHub
([CONTRIBUTING.md](https://github.com/acolijn/fastmc-geant4/blob/main/CONTRIBUTING.md)):

```bash
ctest --test-dir build --output-on-failure
```

The Python tests that need no Geant4 (analysis maths, run store helpers, the run form and its
macro) run on their own in a second:

```bash
pytest tests/python
```

GitHub Actions runs these Python tests, the quick tests (`build-quick`) and the strict build
of this manual on every pull request.

## First run

From the `fastmc-geant4` folder, with the environment active:

```bash
./build/examples/detector/detector macros/paper_gamma_1MeV.mac
```

The macro is the file `examples/detector/macros/paper_gamma_1MeV.mac`: the
application looks up macros and presets relative to `examples/detector/`, so
`macros/...` works from any directory. It runs 1000 gammas of 1 MeV from the
surface of the liquid xenon cylinder of the paper, with plain Geant4 (the kernel
is off in this macro), and prints a run summary:

```text
--- run summary ---------------------------------------------
 events                         : 1000
 events with deposit in target  : 470
 ...
```

Without an argument the application opens an interactive session. A second argument chooses the electromagnetic physics
([Example geometries](geometries.md#physics-list)).

## On an HTCondor cluster

Runs can be split into jobs on a batch cluster with HTCondor and started from the
dashboard on your own computer over ssh ([Dashboard](webapp.md)). The script
`install/install_stbc.sh` installs fastmc on the login node of such a cluster, or on any
Linux machine with conda. Everything goes into one folder, here `<base>`; nothing outside it
is changed.

| Folder | Content |
| --- | --- |
| `fastmc-geant4/` | the checkout |
| `env/` | a conda environment by prefix, from `environment-stbc.yml`: Geant4 11.3.2 with its data sets, compilers, Python with numpy, scipy, pandas, h5py, matplotlib |
| `runs/` | run folders |
| `site/` | settings of the site: `site.sh` (limits) and `condor.extra` (extra lines of every job description), made from the examples in `cluster/` and not overwritten by updates |
| `conda_base` | one line: the folder of the conda installation used for `env/` (read by `setup_fastmc.sh`) |

```bash
ssh <login node>
mkdir -p <base> && cd <base>
git clone https://github.com/acolijn/fastmc-geant4.git
fastmc-geant4/install/install_stbc.sh
```

Options: `--conda <folder>` for the conda installation to use (default: the `conda` on the
`PATH`), `--tests` to run the whole test suite after the build. The script:

1. checks the conda installation and the free disk space (15 GB needed);
2. creates `env/` if it is not there, and `site/` from the examples in `cluster/`;
3. builds the library and the application (`build/`);
4. makes a short run (`install/check_run.sh`) and prints its rate;
5. with `--tests`: runs the whole test suite.

At the end it prints the settings for the store on your computer.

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

Add the checkout to the source tree of your application and include it with
`add_subdirectory`; there are no install rules:

```cmake
find_package(Geant4 REQUIRED)
set(FASTMC_BUILD_EXAMPLES OFF CACHE BOOL "" FORCE)
set(FASTMC_BUILD_TESTS OFF CACHE BOOL "" FORCE)
add_subdirectory(fastmc-geant4)
target_link_libraries(myapp PRIVATE fastmc)
```

```cpp
#include "fastmc/FmcPhysics.hh"

physicsList->RegisterPhysics(new FmcPhysics);   // after the other physics constructors
```

This makes the `/fastmc/` macro commands available: [Use in your own
application](usage.md). What is tested: [Validation](validation.md).

## Data

The incoherent scattering functions S(x) and all cross-sections come from Geant4 (data set
G4EMLOW, environment variable `G4LEDATA`, and the physics list). The `data/` folder of the
checkout holds only the NIST XCOM table of xenon, used with `/fastmc/gamma/xsec xcom`. The
library looks for it in the `data/` folder of the source tree it was built from; set the
environment variable `FASTMC_DATA` if that folder has moved.
