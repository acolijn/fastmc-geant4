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
- selection of a recoil energy range with a lower and an upper bound.

!!! note "State, 28 November 2026"
    The accelerated simulation works for gammas: kernel, recoil window,
    several interactions, scatters in passive materials, shell binding and
    Doppler broadening, electron tracking, output files, a plain Geant4
    reference mode, an analysis module and a dashboard for runs. Neutrons,
    importance splitting and the XLZD-like geometry are not built yet.
    See [Status](status.md) and the [Paper analysis](paper_analysis.md).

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
event. Every simulated primary so contributes to the result, where plain
Monte Carlo needs thousands to millions of primaries per event.

## Where to start

- [Installation](installation.md)
- [Use in your own application](usage.md)
- [The kernel](kernel.md), [Passive scatters and electron tracking](passive.md)
- [Output files](output.md), [Plain Geant4 reference and analysis](analysis.md)
- [Dashboard and the program fmc](webapp.md)
- [Paper analysis](paper_analysis.md): the kernel against plain Geant4 in the geometry of the first paper
- [Example geometries](geometries.md)

## License

fastmc is distributed under the BSD 3-Clause License (file `LICENSE` in the repository).
