# fastmc-geant4

`fastmc` is an add-on library for Geant4 applications that estimates rare gamma
and neutron backgrounds in a fiducial volume with variance reduction.

Backgrounds from radioactivity in detector materials become very rare in the
centre of a large, self-shielding detector. A standard simulation then needs an
enormous number of primaries for a handful of events. `fastmc` does not simulate
the unlikely steps; it accounts for them with probability weights and simulates
only events inside the region and energy range of interest.

The method follows the paper

> S. Bruenner, A.P. Colijn, M.P. Decowski, O.V. Kesber,
> *Monte Carlo simulation variance reduction techniques for photon transport in liquid xenon detectors*,
> JCAP 03 (2021) 071, [arXiv:2007.07719](https://arxiv.org/abs/2007.07719)

and extends it to

- any Geant4 detector geometry with several materials,
- particles that scatter in passive materials before reaching the fiducial volume,
- neutrons,
- radioactive sources with several particles per decay, which veto each other,
- selection of a recoil energy range with a lower and an upper bound.

Validated against standard Geant4 for gamma rays, radioactive sources such as
⁶⁰Co and neutrons, in a detector with a double-walled cryostat
([Validation](validation.md)).

## What you get

One output file with the energy deposits inside the fiducial volume: position,
deposited energy, process and weight, traceable to the initial position of the
primary particle and to the scatters on the way ([Output files](output.md)).

## How it works, in one paragraph

A gamma is followed by ordinary Geant4 only through the passive materials. At
its start point and after every scatter there, a **kernel** computes what the
gamma would do next towards the fiducial volume: it is transported there
without interaction (weight p1), forced to interact inside (p2), with a deposit
inside the chosen recoil window (p3), and the scattered photon leaves without
a further deposit (p4). The product of the weights is the probability of that
event. A primary so gives a weighted event whenever its line of flight, from
the start point or from a scatter, crosses the fiducial volume, where plain
Monte Carlo needs thousands to millions of primaries per event.

## Where to start

- [Installation](installation.md)
- [Tutorial](tutorial.md): example runs and their analysis, in five minutes
- [Use in your own application](usage.md)
- [The kernel](kernel.md), [Passive scatters and electron tracking](passive.md)
- [Output files](output.md), [Plain Geant4 reference and analysis](analysis.md)
- [Dashboard and the program fmc](webapp.md)
- [Validation](validation.md): the accelerated simulation against standard Geant4
- [Example geometries](geometries.md)

## Citing

Cite the release you used and the papers on the method. All releases are archived on Zenodo:
[doi:10.5281/zenodo.24755385](https://doi.org/10.5281/zenodo.24755385); release 1.1.0 is
[doi:10.5281/zenodo.24857908](https://doi.org/10.5281/zenodo.24857908), release 1.0.0
[doi:10.5281/zenodo.24755386](https://doi.org/10.5281/zenodo.24755386).

## License

fastmc is distributed under the BSD 3-Clause License (file `LICENSE` in the repository).
