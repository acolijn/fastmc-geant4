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

!!! warning "Under development"
    The accelerated simulation is not implemented yet. See [Status](status.md).

## What you get

One output file with the energy deposits inside the fiducial volume: position,
deposited energy, recoil type and weight, traceable to the initial position of
the primary particle and to the scatters on the way.

## Where to start

- [Installation](installation.md)
- [Example geometries](geometries.md)
