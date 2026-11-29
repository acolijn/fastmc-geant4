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

## Cryostat geometry: two findings (29 November 2026)

A comparison of the user in the preset `cryostat` (10 MeV neutrons from the
inner vessel, FV R = 57 cm, h = 134 cm, nuclear recoils only, 0 to 100 keV)
showed the kernel below plain Geant4. Followed up with 8.8×10⁶ plain Geant4
primaries and 4 to 5×10⁵ kernel primaries per variant. Kernel / plain Geant4:

| sites | as it was | walker rule changed | companions only | walker rule changed and companions |
| --- | --- | --- | --- | --- |
| 1 | 0.91 ± 0.02 | 1.14 ± 0.03 | 0.80 ± 0.02 | 0.94 ± 0.02 |
| 2 | 0.93 ± 0.03 | 1.20 ± 0.04 | 0.84 ± 0.03 | 0.98 ± 0.03 |
| 3 | 0.90 ± 0.04 | 1.13 ± 0.05 | 0.78 ± 0.04 | 0.93 ± 0.04 |

Two effects of opposite sign had partly cancelled:

1. **The walker was stopped when it entered an active volume** (a bug in the
   rule; 20 % of the rate here). A neutron that crosses the xenon skin without
   an interaction and scatters in the PTFE behind it never started the kernel
   again; neither did a particle that clips a corner of the xenon and scatters
   beyond. The walker is now stopped only when it *interacts* in an active
   volume. The kernel event from the last start point is the case "it
   interacts in the fiducial volume on this flight"; the walker going on is
   the case that it does not, so nothing is counted twice. The earlier tests
   did not see this: bare xenon has no passive material, and the preset
   `shielded` has no xenon outside the PTFE. Gammas in the cryostat geometry
   are affected in the same way.
2. **The gammas of inelastic scatters veto the event** (15 to 20 % here). At
   10 MeV a large part of the scatters in titanium, PTFE and water are
   inelastic; their gammas often reach the xenon. Plain Geant4 has this veto.
   The kernel has it only with the companions option
   ([Companions](companions.md)). **For neutrons in a real geometry the
   companions option is needed**; without it the rate is an upper limit.
   Since 29 November 2026 it is on by default for events with a primary
   neutron (`/fastmc/companions auto`).

With both, the kernel is at 0.94 to 0.98 of plain Geant4 in this sample. A
larger sample (2.1×10⁷ plain, 1.2×10⁶ kernel primaries) shows what is left:

| summed deposit | 1 site | 2 sites | 3 sites | 1 to 3 sites |
| --- | --- | --- | --- | --- |
| 0 to 100 keV | 0.953 ± 0.014 | 0.969 ± 0.019 | 0.911 ± 0.025 | 0.951 ± 0.011 |
| 0.3 to 100 keV | 0.985 ± 0.015 | 0.993 ± 0.020 | 0.941 ± 0.026 | 0.980 ± 0.011 |
| 1 to 100 keV | 0.978 ± 0.016 | 0.992 ± 0.020 | 0.941 ± 0.026 | 0.976 ± 0.011 |

3. **Recoils below 0.3 keV** (5 % of the events without a lower limit). Plain
   Geant4 has single-site events with deposits from 0.3 keV down to below
   1 eV: 5.8 % of its single-site rate, against 2.5 % in the kernel. They are
   scatters of neutrons that were slowed down in the water. The kernel is not
   called for neutrons below `/fastmc/neutron/minEnergy` (10 keV, largest
   recoil 0.3 keV), by design. No detector sees these recoils. With any lower
   limit on the deposit the kernel is at 0.98 ± 0.01 of plain Geant4 for 1 to
   3 sites (two standard deviations), 0.985 ± 0.015 for one site. To have them
   in the kernel: lower `/fastmc/neutron/minEnergy`.

The attenuation of the kernel equals Geant4 at 2, 10 and 14 MeV within 0.05 %.

What was not the cause: the option `/fastmc/passiveSecondaries` (on and off
agree: 2.96 ± 0.10 against 3.10 ± 0.04 ×10⁻⁴), forced elastic scattering, the
machine (cluster and laptop agree: 3.12 ± 0.05 against 3.10 ± 0.04 ×10⁻⁴).
A comparison of the totals of two runs is not like for like when the kernel
run has fewer classes than the plain run has multiplicities.

Test `step7c_neutron_cryostat`: kernel with companions against plain Geant4,
1 to 3 sites, and scatters in the PTFE behind the skin present in the path
table.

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
