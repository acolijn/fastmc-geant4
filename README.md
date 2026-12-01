# fastmc-geant4

[![docs](https://github.com/acolijn/fastmc-geant4/actions/workflows/docs.yml/badge.svg?branch=main)](https://github.com/acolijn/fastmc-geant4/actions/workflows/docs.yml)
[![build](https://github.com/acolijn/fastmc-geant4/actions/workflows/build.yml/badge.svg?branch=main)](https://github.com/acolijn/fastmc-geant4/actions/workflows/build.yml)
[![python](https://github.com/acolijn/fastmc-geant4/actions/workflows/python.yml/badge.svg?branch=main)](https://github.com/acolijn/fastmc-geant4/actions/workflows/python.yml)
[![license](https://img.shields.io/badge/license-BSD--3--Clause-blue.svg)](LICENSE)
![C++17](https://img.shields.io/badge/C%2B%2B-17-blue.svg)
![Geant4](https://img.shields.io/badge/Geant4-%E2%89%A5%2011.0-blue.svg)

Accelerated Monte Carlo for gamma and neutron backgrounds in low-background
detectors, as an add-on library (`fastmc`) for Geant4 applications.

The method follows S. Bruenner, A.P. Colijn, M.P. Decowski, O.V. Kesber,
*Monte Carlo simulation variance reduction techniques for photon transport in
liquid xenon detectors*, JCAP 03 (2021) 071, arXiv:2007.07719, and extends it
to arbitrary detector geometries, to scatters in passive materials and to neutrons.

**Status, 28 November 2026.** The accelerated simulation works for gammas:
transport kernel with recoil window and several interactions, scatters in
passive materials, shell binding and Doppler broadening, electron tracking,
output as HDF5, ROOT or CSV, a plain Geant4 reference mode, an analysis module
and a dashboard for runs (program `fmc`), on a laptop and on an HTCondor cluster. Neutrons are
built and tested lightly, not yet validated with large samples. 21 automated tests. Importance
splitting and the XLZD-like geometry are not built yet. Documentation: `docs/` (MkDocs).

## Quick start

```bash
conda env create -f environment.yml
conda activate fastmc
cmake -S . -B build -G Ninja
cmake --build build
cd build && ctest --output-on-failure
```

Documentation as a web site: `mkdocs serve`. Dashboard for runs:
`webapp/start_dashboard.sh` (prints the address to open); the same from the
command line: `bin/fmc --help`.

Run the example (1000 gammas of 1 MeV in the geometry of the paper):

```bash
cd build
./examples/detector/detector macros/paper_gamma_1MeV.mac
```

## Layout

| Path | Content |
| --- | --- |
| `include/fastmc`, `src` | the library |
| `examples/detector` | parametrised cylindrical LXe detector with presets |
| `spikes` | throw-away technical tests of step 0 |
| `data` | xenon scattering function (Hubbell) and NIST XCOM cross-sections |
| `tests`, `analysis` | validation scripts and analysis helpers |
| `bin/fmc`, `webapp` | run store on the command line, and the dashboard |
| `docs`, `mkdocs.yml` | documentation (`mkdocs serve`) |

## Requirements

Geant4 11.0 or later, C++17, CMake 3.16 or later.

## License

BSD 3-Clause License, see [LICENSE](LICENSE).
