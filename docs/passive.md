# Scatters in passive materials and electron tracking

Two parts of the simulation are left to plain Geant4, each behind a switch:
the path of the particle through the passive materials (step 6), and the fate
of energetic electrons and positrons made in the fiducial volume (step 5c).

## Scatters in passive materials (edge effects)

In the first paper every gamma started at the surface of the xenon. In a real
detector it starts in a passive material and may scatter there, once or more,
before it reaches the fiducial volume (FV). These contributions are included
by a **walker** (a Rayleigh scatter of the walker is not a start point for
the kernel; see [Rayleigh scattering](rayleigh.md)). Since 29 November 2026
the walker is stopped only when it **interacts** in an active volume, not when
it enters one: it may cross a xenon skin or a corner of the target without an
interaction and scatter in a passive material behind it, which is a start
point like any other ([Neutrons](neutrons.md), cryostat geometry). Text below
that says "stopped when it enters an active volume" describes the rule before
that date:

1. The primary gamma is the walker. At its start point the kernel is called:
   it gives the weighted events of the gamma going straight from there.
2. The walker is then followed by plain Geant4, with the physics list of the
   application, through the passive materials.
3. After every real interaction of the walker in a passive material the
   kernel is called again, with the new position, direction and energy.
4. The walker is stopped when it enters an active volume. What can happen
   from there is already in the kernel events made before.

Each kernel call estimates the probability that the particle, in the state it
has at that moment, goes on to the FV and makes an event there. Summed over
the start point and all scatter points this gives every path to the FV once,
without double counting: a path with k scatters in passive material is
produced only by the kernel call after the k-th scatter.

Gammas made in passive materials by secondary particles (fluorescence,
bremsstrahlung, annihilation after pair production) are walkers too.

| Command | Meaning |
| --- | --- |
| `/fastmc/passiveScatters true` (default) | as described above |
| `/fastmc/passiveScatters false` | pure kernel mode: kernel at the emission point only, walker stopped at once |
| `/fastmc/passiveSecondaries false` | gammas from secondary particles in passive materials are not followed |

Every event carries the number of passive scatters before its kernel call
(`npassive`), and the table `path` has every one of them: position, volume,
material, process, energy before and after ([Output files](output.md)). The
contribution of each material can be read from it.

Not included: a particle that enters an active volume, leaves it without
interaction, scatters in a passive material and comes back; and the veto of an
event by another particle of the same decay or of the same interaction in a
passive material.

### Preset `shielded`

`presets/shielded.mac`: the LXe cylinder of the paper, 5 mm PTFE, 2 cm
stainless steel, 50 cm water. `presets/shielded_source.mac`: source uniform in
the steel.

### Validation (step 6)

Test `step6_passive`: 1 MeV gammas from the steel, FV R = 60 cm, h = 140 cm,
matched physics (Geant4 standard; kernel without S(x)), sites = interactions
of the gamma. 6×10⁵ Geant4 primaries, 10⁵ kernel primaries.

With 5 mm PTFE:

| interactions in FV | plain Geant4 | kernel with passive scatters | ratio | difference / error | pure kernel / Geant4 | share of events with a passive scatter |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | (5.85 ± 0.10)×10⁻³ | (5.95 ± 0.10)×10⁻³ | 1.017 ± 0.024 | +0.74 | 0.50 | 0.49 |
| 2 | (1.330 ± 0.015)×10⁻² | (1.310 ± 0.014)×10⁻² | 0.985 ± 0.015 | −0.98 | 0.68 | 0.34 |
| 3 | (1.346 ± 0.015)×10⁻² | (1.362 ± 0.013)×10⁻² | 1.012 ± 0.015 | +0.83 | 0.73 | 0.27 |

With 10 cm PTFE (test against double counting):

| interactions in FV | plain Geant4 | kernel with passive scatters | ratio | difference / error | pure kernel / Geant4 | share of events with a passive scatter |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | (1.878 ± 0.056)×10⁻³ | (1.831 ± 0.038)×10⁻³ | 0.975 ± 0.035 | −0.69 | 0.24 | 0.76 |
| 2 | (3.565 ± 0.077)×10⁻³ | (3.670 ± 0.054)×10⁻³ | 1.029 ± 0.027 | +1.12 | 0.38 | 0.64 |
| 3 | (3.287 ± 0.074)×10⁻³ | (3.442 ± 0.045)×10⁻³ | 1.047 ± 0.027 | +1.79 | 0.45 | 0.57 |

- With the passive scatters the kernel agrees with plain Geant4.
- The pure kernel, the method of the first paper, sees only 24 to 73 % of the
  rate in this geometry. The passive scatters are not a correction; they are
  half of the result.
- The part of the full result without passive scatter equals the pure kernel
  (checked in the test).
- The kernel is called 6.8 times per primary and class with 5 mm PTFE, and 8.9
  times with 10 cm.

## Electrons and positrons followed by Geant4

In the kernel every deposit is local. An energetic electron can radiate a
bremsstrahlung photon that travels centimetres, and a positron ends in two
photons of 511 keV. One site then becomes several, or energy leaves the FV.
Negligible for deposits up to about 100 keV, not for MeV deposits.

| Command | Meaning |
| --- | --- |
| `/fastmc/gamma/trackElectrons true` | electrons above the threshold, and all positrons, are handed to Geant4 |
| `/fastmc/gamma/electronThreshold 200 keV` | the threshold (default) |
| `/fastmc/windowMargin E unit` | the kernel samples the window up to Emax + margin (default 0) |

Default: off, every deposit local, the method of the paper.

With the option on, after the kernel has made an event:

1. For every site with an electron above the threshold, or with a pair, a
   real Geant4 track is created at the site: the electron of a Compton scatter
   along the momentum difference of the two photons; the electron of a
   photoelectric absorption along the photon, with the photon energy minus
   the binding energy of the innermost shell it can ionise; electron and
   positron of a pair production share the kinetic energy.
2. Geant4 follows these particles and everything they make with the physics
   list of the application.
3. Their real energy deposits are collected. Deposits in the FV, together
   with the local deposits of the other sites, are grouped into sites (3 mm,
   as in the plain Geant4 mode) and replace the sites of the kernel event.
   The weight is that of the kernel event.
4. Energy in an active volume outside the FV removes the event, as in plain
   Geant4. With a recoil window the event must still be inside it.

The kernel is never started on these particles or on the photons they make;
their energy would be counted twice.

Output: column `tracked` = 1 for such events, `edep_kernel` = the deposit the
kernel gave the event before tracking.

A deposit can only go down by the tracking. Events that the kernel would have
made above the window and that come down into it are missing unless the
margin is set; events that drop out of the window are removed correctly.

### Validation (step 5c)

Test `step5c_electrons`, large FV (R = 62 cm, h = 144 cm), kernel with shell
binding and Doppler broadening on.

2.6 MeV gammas, plain Geant4 with real deposits (Livermore, Rayleigh off,
4×10⁵ primaries) against the kernel (6×10⁴ primaries, up to 10 interactions),
all numbers of sites together:

| Summed deposit | plain Geant4 | kernel, electrons followed | ratio | kernel, deposits local | ratio |
| --- | --- | --- | --- | --- | --- |
| full energy | (1.482 ± 0.006)×10⁻¹ | (1.497 ± 0.012)×10⁻¹ | 1.010 ± 0.009 | (1.614 ± 0.013)×10⁻¹ | 1.089 ± 0.010 |
| 1 to 2 MeV | (2.92 ± 0.09)×10⁻³ | (2.99 ± 0.08)×10⁻³ | 1.03 ± 0.04 | (2.69 ± 0.06)×10⁻³ | 0.92 ± 0.03 |
| all | (1.574 ± 0.006)×10⁻¹ | (1.589 ± 0.013)×10⁻¹ | 1.009 ± 0.009 | (1.676 ± 0.013)×10⁻¹ | 1.065 ± 0.009 |

- With local deposits the kernel has 9 % too many full-energy events at
  2.6 MeV: in reality part of them lose an annihilation or bremsstrahlung
  photon. With the electrons followed the kernel agrees with plain Geant4
  within 1 %.
- Threshold above the source energy: output identical to the option off.
- 1 MeV, window 0 to 250 keV, same seed: the option changes the rate by
  0.01 %. For the selection of the paper it is not needed.
- No followed event has more energy than the kernel gave it.

Effect of the sampling margin, large FV, electrons followed.

2.6 MeV, window 1 to 2 MeV, 6×10⁴ kernel primaries, ratio to the run without
window with the same selection afterwards:

| margin 0 | margin 100 keV | margin 300 keV | margin up to the full energy |
| --- | --- | --- | --- |
| 0.86 ± 0.03 | 0.88 ± 0.03 | 0.88 ± 0.03 | 1.03 ± 0.04 |

For a window that events fall into from far above (full-energy events that
lose one or two annihilation photons) the margin must reach the full energy;
a small margin does not help. Without it the rate between 1 and 2 MeV is 14 %
low.

1 MeV, deposit 0 to 250 keV, 2×10⁶ kernel primaries per run, events per primary:

| Run | all sites | 1 site | 2 sites |
| --- | --- | --- | --- |
| no window, electrons followed, selected afterwards | (4.368 ± 0.034)×10⁻⁴ | (3.736 ± 0.032)×10⁻⁴ | (5.67 ± 0.11)×10⁻⁵ |
| window, margin up to the full energy, electrons followed | (4.322 ± 0.034)×10⁻⁴ | (3.703 ± 0.032)×10⁻⁴ | (5.62 ± 0.11)×10⁻⁵ |
| window, margin 0, electrons followed | (4.346 ± 0.020)×10⁻⁴ | (3.728 ± 0.019)×10⁻⁴ | (5.596 ± 0.037)×10⁻⁵ |
| window, deposits local | (4.360 ± 0.020)×10⁻⁴ | (3.739 ± 0.019)×10⁻⁴ | (5.638 ± 0.037)×10⁻⁵ |

All four agree. For the selection of the paper neither the electron tracking
nor the margin changes the result (ratio of the last two rows 0.997 ± 0.006).
A first run of this comparison with 3×10⁵ primaries gave 1.09 ± 0.03 for the
second row against the first; with seven times more primaries it is
0.990 ± 0.011. The error of the small sample was too small.

Single-site events at full energy, 2.6 MeV. The step 5c test showed the
kernel 15 % above plain Geant4 at 3 standard deviations, with few events.
Repeated on 28 November 2026 with 8×10⁶ plain Geant4 and 8×10⁵ kernel
primaries (FV R = 62 cm, h = 144 cm, Livermore, electrons followed, up to ten
interactions), once with and once without bremsstrahlung
(`/process/inactivate eBrem`). Kernel / plain Geant4 by number of sites:

| sites | full energy, bremsstrahlung on | all deposits, on | full energy, bremsstrahlung off | all deposits, off |
| --- | --- | --- | --- | --- |
| 1 | 1.017 ± 0.013 | 1.009 ± 0.008 | 1.023 ± 0.011 | 1.016 ± 0.007 |
| 2 | 1.009 ± 0.005 | 1.008 ± 0.005 | 1.005 ± 0.005 | 1.004 ± 0.005 |
| 3 | 1.004 ± 0.004 | 1.005 ± 0.004 | 0.996 ± 0.004 | 0.996 ± 0.004 |
| 4 and more | 0.999 ± 0.003 | 0.999 ± 0.003 | 0.996 ± 0.003 | 0.996 ± 0.003 |
| all | 1.002 ± 0.003 | 1.002 ± 0.003 | 0.999 ± 0.003 | 0.999 ± 0.003 |

- The 15 % was a fluctuation: the ratio is 1.017 ± 0.013.
- Bremsstrahlung is handled correctly. Without it the single-site full-energy
  rate rises by 46 % in the kernel and by 45 % in plain Geant4.
- A small trend remains: one site 1 to 2 % high (2 standard deviations),
  four and more sites 0.1 to 0.4 % low, total 1.000. It does not depend on
  bremsstrahlung. Possible cause: the start direction of the photoelectron
  (along the photon in the kernel) or the energy sharing in pair production,
  which change how often a track splits into two clusters. Not followed up.
- Lesson: with 6×10⁴ kernel primaries the quoted error of the single-site
  rate was too small.
