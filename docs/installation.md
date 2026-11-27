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

## Using the library in your own application

```cmake
add_subdirectory(fastmc-geant4)
target_link_libraries(myApp PRIVATE fastmc ${Geant4_LIBRARIES})
```

```cpp
#include "fastmc/FmcPhysics.hh"

physicsList->RegisterPhysics(new FmcPhysics());
```

This makes the `/fastmc/` macro commands available. The accelerated simulation
itself is not implemented yet; see [Status](status.md).

The library reads its data tables from the `data/` directory of the source
tree it was built from. Set the environment variable `FASTMC_DATA` to use
another location.
