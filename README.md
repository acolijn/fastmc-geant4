# fastmc-geant4

[![docs](https://github.com/acolijn/fastmc-geant4/actions/workflows/docs.yml/badge.svg?branch=main)](https://github.com/acolijn/fastmc-geant4/actions/workflows/docs.yml)
[![build](https://github.com/acolijn/fastmc-geant4/actions/workflows/build.yml/badge.svg?branch=main)](https://github.com/acolijn/fastmc-geant4/actions/workflows/build.yml)
[![python](https://github.com/acolijn/fastmc-geant4/actions/workflows/python.yml/badge.svg?branch=main)](https://github.com/acolijn/fastmc-geant4/actions/workflows/python.yml)
[![license](https://img.shields.io/badge/license-BSD--3--Clause-blue.svg)](LICENSE)
[![documentation](https://img.shields.io/badge/docs-online-blue.svg)](https://acolijn.github.io/fastmc-geant4/)
[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.24755385.svg)](https://doi.org/10.5281/zenodo.24755385)
![C++17](https://img.shields.io/badge/C%2B%2B-17-blue.svg)
![Geant4](https://img.shields.io/badge/Geant4-%E2%89%A5%2011.0-blue.svg)

Accelerated Monte Carlo for gamma and neutron backgrounds in low-background
detectors, as an add-on library (`fastmc`) for Geant4 applications.

The method follows S. Bruenner, A.P. Colijn, M.P. Decowski, O.V. Kesber,
*Monte Carlo simulation variance reduction techniques for photon transport in
liquid xenon detectors*, JCAP 03 (2021) 071, arXiv:2007.07719, and extends it
to arbitrary detector geometries, to scatters in passive materials and to neutrons.

**Documentation:** https://acolijn.github.io/fastmc-geant4/ (also in `docs/`, `mkdocs serve`).

What it does: an own transport kernel forces the rare steps of a background event
(transport to the fiducial volume, the interaction there, the deposit in a recoil window,
the escape) and carries their probabilities as weights; Geant4 is used for geometry,
cross-sections and neutron final states. Gammas follow the Compton sampling of the first paper
(Klein-Nishina with the incoherent scattering function, optional Doppler broadening);
scatters in passive materials are followed by a plain Geant4 walker. Works with any Geant4
geometry: volumes are classed fiducial, active or passive by name in a macro. Every part can be
switched off, and a plain Geant4 reference mode runs the same application without acceleration.
Gammas and neutrons are validated against plain Geant4 in the example geometries (see the
paper and the documentation). Also included: output as HDF5, CSV or (optionally) ROOT with each weight
factor stored separately, an analysis module, and a run store with a dashboard (program `fmc`)
for your own computer and an HTCondor cluster.

## Quick start

With conda (for example [Miniforge](https://github.com/conda-forge/miniforge)); all commands
from the folder of the checkout:

```bash
git clone https://github.com/acolijn/fastmc-geant4.git && cd fastmc-geant4
conda env create -f environment.yml
conda activate fastmc
cmake -S . -B build -G Ninja
cmake --build build
ctest --test-dir build -L quick -j 4 --output-on-failure
```

The last line runs the quick tests, as on every pull request; `ctest --test-dir build
-j 4 --output-on-failure` runs the whole suite, about 20 minutes (see
[CONTRIBUTING.md](CONTRIBUTING.md)).

Documentation as a web site: `mkdocs serve`. Dashboard for runs:
`webapp/start_dashboard.sh` (prints the address to open); the same from the
command line: `bin/fmc --help`.

Run the example: 1000 gammas of 1 MeV in the bare xenon cylinder of the first paper, with
plain Geant4 (the kernel is off in this macro). The macro is
`examples/detector/macros/paper_gamma_1MeV.mac`; the application looks up macros and presets
relative to `examples/detector/`, so the command works from any directory:

```bash
./build/examples/detector/detector macros/paper_gamma_1MeV.mac
```

A tutorial with three runs and their analysis, about five minutes:
[Tutorial](https://acolijn.github.io/fastmc-geant4/tutorial/) (`docs/tutorial.md`).

## Layout

The library, its example and its documentation:

| Path | Content |
| --- | --- |
| `include/fastmc`, `src` | the library |
| `examples/detector` | example application: a parametrised cylindrical detector of liquid xenon or argon, with presets and macros |
| `examples/analysis` | analysis script of the tutorial |
| `data` | NIST XCOM cross-sections of xenon (option `/fastmc/gamma/xsec xcom`) |
| `analysis/fmc.py`, `analysis/fmcrun.py` | reading the output files, rates and errors; running the example from Python |
| `tests` | automated tests (ctest, pytest) |
| `docs`, `mkdocs.yml` | documentation (`mkdocs serve`) |

Tools of the author for running the example in a run store, locally and on an HTCondor cluster;
not needed to use the library:

| Path | Content |
| --- | --- |
| `bin/fmc`, `webapp`, `analysis/fmcstore.py`, `analysis/fmccli.py`, `analysis/fmcfig.py` | run store on the command line, and the dashboard |
| `install`, `cluster`, `setup_fastmc.sh`, `environment-stbc.yml` | installation and update on a Linux machine or cluster; examples of the site settings |

## Requirements

- Geant4 11.0 or newer, with the data sets G4EMLOW and G4NDL; tested with 11.3.2
- a C++17 compiler, CMake 3.16 or newer
- the HDF5 C library (not needed with `-DFMC_WITH_HDF5=OFF`); ROOT only for ROOT output
  (`-DFMC_WITH_ROOT=ON`)
- Python 3 with numpy, pandas and h5py for the analysis; the tests need Python 3 when CMake
  configures the build

`environment.yml` holds all of these. Build options: [Installation](https://acolijn.github.io/fastmc-geant4/installation/).

## Citing

If you use fastmc in your work, please cite the release you used and the papers on the method.
All releases are archived on Zenodo: [doi:10.5281/zenodo.24755385](https://doi.org/10.5281/zenodo.24755385)
(always the newest version, with links to each version); release 1.1.0 is
[doi:10.5281/zenodo.24857908](https://doi.org/10.5281/zenodo.24857908), release 1.0.0
[doi:10.5281/zenodo.24755386](https://doi.org/10.5281/zenodo.24755386). GitHub shows the citation
under "Cite this repository", from `CITATION.cff`.

- A.P. Colijn, *Accelerated Monte Carlo simulation of gamma and neutron backgrounds in liquid
  xenon detectors with Geant4* (in preparation).
- S. Bruenner, A.P. Colijn, M.P. Decowski, O.V. Kesber, JCAP 03 (2021) 071, arXiv:2007.07719.

## Contributing

Changes go through pull requests; see [CONTRIBUTING.md](CONTRIBUTING.md). Changes per release:
[CHANGELOG.md](CHANGELOG.md).

## License

BSD 3-Clause License, see [LICENSE](LICENSE).
