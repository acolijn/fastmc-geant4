# Neutrons

The kernel for neutrons. Comparisons with standard Geant4 in a cryostat geometry
are on the page [Validation](validation.md); the physics is described on
[Neutron physics](physics_neutron.md).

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
2. **p2**: the interaction is forced inside the FV, on the parts of it that
   lie in active volumes (not in a passive material inside the FV solid), as
   for gammas.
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
selected in the analysis. With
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
what comes after. For this the kernel forces the second and later interactions
only up to the first material that is not active on their line; beyond it they
are Geant4's. (Up to release 1.0.0 it forced them along the whole line. Where a
line from one site crosses passive material and enters the fiducial volume
again, for example through the PTFE wall into the skin, that history was then
counted twice: two-site rates up to 9 % too high in a fiducial volume that
reaches into the skin. The first interaction is still forced along the whole
line: before it there is no particle to follow.) `/fastmc/followOut none` gives the straight-line weight of
the first paper (p4 through all active volumes on the line);
`/fastmc/followOut all` does the same for gammas.

Example, preset `shielded` (PTFE, steel, water), 2 MeV neutrons from the
steel, one forced interaction: with the neutron followed the rate is 0.58 of
that with the straight-line weight. Four neutrons in ten come back.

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
| `/fastmc/followOut <mode>`: `none`, `neutron` or `all` | neutron | particle after the last interaction followed by Geant4 |
| `/fastmc/analog/mode neutron` | | plain Geant4 reference: sites = interactions of the primary neutron |

Output: column `edep_nr` per site; `particle` per event is the particle of the
kernel (neutron or gamma). In the analysis module: `edep_nr` per event,
`nsites_nr` and `nsites_er` (sites with a nuclear recoil; sites with other
energy). The sites of an event with followed particles are clustered deposits
with the label `edep`; the process names are kept only for events without
followed particles.

## Choices

- The outgoing neutron is followed by Geant4 by default (`/fastmc/followOut neutron`).
- Gammas of inelastic scattering and capture are handed to Geant4.
- The kernel is not called for neutrons below 10 keV (`/fastmc/neutron/minEnergy`):
  the largest recoil on xenon is then 0.3 keV.
- The recoil energy is as Geant4 gives it. The high-precision inelastic model does
  not conserve energy event by event; this holds for standard Geant4 as well.
- The companion option is on by default for events with a primary neutron
  (`/fastmc/companions auto`). It is needed: the gammas of inelastic scatters in
  the vessels and the water often reach the xenon and veto the event (15 to 20 %
  at 10 MeV, [Companions](companions.md)).

## Test `step7_neutron`

All in the bare LXe cylinder of the first paper; standard Geant4 with the same physics list.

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

## Comparison with standard Geant4 in a cryostat

In the cryostat geometries the accelerated simulation agrees with standard Geant4
within 3 % for single and double sites at 2, 5 and 10 MeV
([Validation](validation.md)). Two points matter for such a comparison:

- Use a lower limit on the deposit, 1 keV or more. Standard Geant4 has recoils
  below 0.3 keV of neutrons slowed down in the water, for which the kernel is not
  called (5 % of the single-site events from 0 to 100 keV). No detector sees them;
  to have them in the kernel, lower `/fastmc/neutron/minEnergy`.
- Compare per number of sites, with the kernel classes up to the highest number of
  sites compared, not the totals of two runs.

Test `step7c_neutron_cryostat`: 10 MeV neutrons in the preset `cryostat` against
standard Geant4, 1 to 3 sites, and scatters in the PTFE behind the xenon skin in
the path table.

## Not included

- Recoil-window sampling for neutrons.
- Quenching: the recoil energy is stored as energy, not as signal.
