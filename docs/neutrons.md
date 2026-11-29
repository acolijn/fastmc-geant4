# Neutrons

Built 28 to 29 November 2026 (step 7). **Built and tested lightly on the
laptop; not yet validated** with large plain Geant4 samples. That comparison is
made on the cluster.

## Method

The kernel decides where a neutron interacts and with which process. Cross-
sections and final states are those of the Geant4 physics list in use
(`Shielding`: high-precision neutron data below 20 MeV). Nothing is modelled
in fastmc.

For a neutron at a start point, and for each requested number n of
interactions (`/fastmc/nscatter`):

1. **p1** = exp(−∫Σ) from the start to the first entry of the fiducial volume
   (FV), over all materials. Σ is the sum of the macroscopic cross-sections of
   all hadronic processes of the neutron (elastic, inelastic, capture, and any
   other in the list).
2. **p2**: the interaction is forced inside the FV, in xenon (not in a passive
   material inside the FV solid), as for gammas.
3. The **process** is chosen in proportion to its cross-section. Its **final
   state** is sampled by Geant4: the `PostStepDoIt` of the real process is
   called on a scratch track at the interaction point.
4. The site stores the energy left at the point: the recoil nucleus, light
   ions, and the local deposit of the process (`edep`), and the part of it
   carried by nuclei with Z > 2 (`edep_nr`, the nuclear recoil).
5. If a neutron goes on (the incoming one after elastic scattering, the
   neutron made in inelastic scattering) the next interaction is forced on
   its path. An interaction that leaves no neutron (capture, (n,p), (n,α))
   ends the chain; it gives an event only as the last interaction.
6. After the last interaction: **p4**, see "Follow-out".

There is no recoil window and no p3: the recoil energy is not biased and is
selected in the analysis (design decision 4). With
`/fastmc/neutron/forceElastic true` every forced interaction is elastic and
p3 is the product of the elastic fractions Σ_el/Σ.

### What happens to the other particles

| Made in the interaction | Treatment |
| --- | --- |
| recoil nucleus, proton, alpha | energy deposited at the site (range far below a millimetre) |
| gammas (inelastic scattering, capture), electrons | handed to Geant4 as real tracks; their deposits are collected: in the FV they are sites, in an active volume outside the FV they veto the event |
| further neutrons ((n,2n)) | handed to Geant4 in the same way |

`/fastmc/neutron/secondaries false` drops them (for the matched comparison).

### Follow-out (neutron coming back)

A neutron that leaves the xenon after its last interaction often scatters in
the materials around it and comes back. A straight-line escape weight ignores
this. With `/fastmc/followOut neutron` (default):

- p4 = exp(−∫Σ) from the last site to the point where the neutron leaves the
  active volume it is in;
- from that point Geant4 follows the neutron. If it, or anything it makes,
  deposits energy in an active volume outside the FV, the event is vetoed; a
  deposit inside the FV is added to the event as a site.

No interaction is counted twice: the kernel classes hold the interactions
before the neutron first leaves the active volume, the followed neutron holds
what comes after. `/fastmc/followOut none` gives the straight-line weight of
the first paper (p4 through all active volumes on the line);
`/fastmc/followOut all` does the same for gammas.

Example, preset `shielded` (PTFE, steel, water), 2 MeV neutrons from the
steel, one forced interaction: with the neutron followed the rate is 0.58 of
that with the straight-line weight (test of step 7, small sample). Four
neutrons in ten come back.

### Passive materials

The neutron is a walker like the gamma: Geant4 follows it through the passive
materials, and the kernel is called at its start and after every interaction
there. A neutron made by inelastic scattering of the walker is the walker
going on. Gammas made by the walker (capture, inelastic scattering) are gamma
walkers and start the gamma kernel. Below `/fastmc/neutron/minEnergy`
(default 10 keV) the kernel is not called: such a neutron cannot make a recoil
of interest (maximum recoil on xenon is 3 % of the neutron energy). Geant4
still follows it, and its capture gammas still start the gamma kernel.

## Commands

| Command | Default | Meaning |
| --- | --- | --- |
| `/fastmc/neutron/minEnergy E unit` | 10 keV | no kernel call for neutrons below E |
| `/fastmc/neutron/secondaries <bool>` | true | gammas, electrons, further neutrons of a forced interaction followed by Geant4 |
| `/fastmc/neutron/forceElastic <bool>` | false | forced interactions elastic, elastic fraction as weight p3 |
| `/fastmc/followOut none\|neutron\|all` | neutron | particle after the last interaction followed by Geant4 |
| `/fastmc/analog/mode neutron` | | plain Geant4 reference: sites = interactions of the primary neutron |

Output: column `edep_nr` per site; `particle` per event is the particle of the
kernel (neutron or gamma). In the analysis module: `edep_nr` per event,
`nsites_nr` and `nsites_er` (sites with a nuclear recoil; sites with other
energy). The sites of an event with followed particles are clustered deposits
with the label `edep`; the process names are kept only for events without
followed particles.

## Decisions (taken overnight, confirmed by the user on 29 November 2026)

1. Outgoing neutron followed by Geant4 by default (`/fastmc/followOut neutron`).
2. Gammas of inelastic scattering and capture handed to Geant4.
3. Energy threshold for kernel calls 10 keV.
4. Recoil energy as Geant4 gives it. The high-precision inelastic model does
   not conserve energy event by event; this holds for plain Geant4 as well.

## Test `step7_neutron`

All in the LXe cylinder of the paper; plain Geant4 with the same physics list.

| Check | Result (4×10⁵ plain Geant4, 10⁵ kernel primaries; chord 8×10⁵) |
| --- | --- |
| optical depth of a chord of 20 cm, 1 MeV | plain Geant4 1.8281 ± 0.0026, kernel 1.8256 (−0.14 %, −1.0 error) |
| the same, 5 MeV | 1.2362 ± 0.0017, kernel 1.2361 |
| matched, large FV, 1 MeV: 1, 2, 3 interactions | kernel / Geant4 0.996 ± 0.014, 0.984 ± 0.014, 1.008 ± 0.017 |
| recoil of single interactions: below 5, 5 to 15, above 15 keV | 0.995 ± 0.029, 0.983 ± 0.022, 1.009 ± 0.022 |
| process of single interactions: elastic, inelastic, capture | plain Geant4 0.726, 0.244, 0.030; kernel 0.722, 0.252, 0.026 |
| realistic (real deposits clustered; kernel with followed particles): 1, 2, 3 sites | 1.000 ± 0.015, 1.002 ± 0.017, 1.026 ± 0.019 |
| realistic: 1 site with nuclear recoil only; events with electronic energy | 0.998 ± 0.015; 1.011 ± 0.027 |
| forced elastic against elastic-only events of the free choice, 1 and 2 interactions | −0.9 and −0.1 errors |
| weight = p1 p2 p3 p4 | exact |
| shielded, 2 MeV from the steel, 1 interaction: outgoing neutron followed / straight escape | 0.58 |

## A bug found on the way

The kernel call at the start of a track is a forced step of zero length.
Geant4 gave this step the largest number as length. For gammas this had no
effect. For neutrons the decay process subtracted it at the next step and the
event was aborted, so that no neutron was followed after the first kernel
call. The forced step now has length zero.

## Not in this step

- Recoil-window sampling for neutrons (only if the gain turns out too small).
- Quenching: the recoil energy is stored as energy, not as signal.
- Sources with several neutrons and gammas per event are treated particle by
  particle; the veto by companion particles is a later step.
- The gain (acceleration factor per primary and per CPU second) is not yet
  measured.
