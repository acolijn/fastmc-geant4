# Rayleigh scattering

Added 28 November 2026. Rayleigh (coherent) scattering changes the direction of
a photon and leaves no energy. The method of the first paper leaves it out.
It is now an option of the kernel, and the comparison with plain Geant4 was
repeated with the same choice on both sides.

## The option

```
/fastmc/gamma/rayleigh true      # default false: the method of the paper
```

Rayleigh scattering leaves no deposit, so it is not an interaction that the
kernel forces, and it has no weight. It is followed as it happens:

1. The path of a photon is traced as a straight ray, as before.
2. Along the ray the distance to a Rayleigh scatter is drawn from the
   attenuation coefficient of Rayleigh scattering in the materials on the way.
3. If the scatter comes before the world boundary, the ray is cut there, a
   new direction is drawn, and the path goes on from that point. This repeats.
4. The path is now a broken line. Everything else is as before, along this
   line: p1 = exp(−τ) up to the first entry of the fiducial volume (FV), the
   forced interaction on the pieces inside the FV, p4 through the active
   volumes. The attenuation in these weights is that of Compton scattering,
   photoelectric absorption and pair production, as without the option.

This is exact: Rayleigh scattering and the other processes are independent,
so one can be sampled as it happens and the other forced. No symmetry is
assumed; it works in every material and with every other option.

From Geant4, of the physics list in use:

| Quantity | Call |
| --- | --- |
| attenuation coefficient | `G4EmCalculator::GetCrossSectionPerVolume(E, gamma, "Rayl", material)`, the table of the tracking |
| element of a compound | `SelectRandomAtom` of the Rayleigh model |
| direction | angular generator of the Rayleigh model (form factor) |

The physics list must have Rayleigh scattering (process `Rayl`); every
electromagnetic constructor of Geant4 has it, also `G4EmStandardPhysics`.

Output: column `nrayleigh` per event, the number of Rayleigh scatters on the
path. On the last part of the path (after the last interaction) all scatters
up to the world boundary are counted, also far behind the point where the
photon would have interacted; use the weighted mean.

## Walker in passive materials

A Rayleigh scatter of the walker (the photon that Geant4 follows through the
passive materials, [Passive scatters](passive.md)) does not start the kernel
again. Until 28 November it did. That counted photons twice: the kernel event
from the point before already holds all photons that arrive without a Compton
scatter, absorption or pair production, whether or not they changed direction.
The excess was of the order of the probability of a Rayleigh scatter in the
passive materials on the way (percent level at 1 MeV). The numbers of step 6
made before that date with Rayleigh scattering on carry this excess.

## Test `step6r_rayleigh`

All against plain Geant4 with Rayleigh scattering (standard physics, sites =
interactions of the primary gamma).

**Chord.** A pencil beam along a chord of 20 cm through the LXe cylinder,
0.77 cm below the surface at its middle; FV = the LXe volume. The probability
of at least one interaction gives an effective optical depth. So close to the
surface a small change of direction changes the path length in the xenon.
This tests the attenuation coefficient and the angular distribution together.
10⁷ plain Geant4 primaries, 4×10⁵ kernel primaries:

| Energy | Geant4, Rayleigh off | Geant4, Rayleigh on | kernel, option on | kernel − Geant4 (on) |
| --- | --- | --- | --- | --- |
| 0.8 MeV | 3.9233 ± 0.0022 | 3.8698 ± 0.0022 | 3.8693 ± 0.0015 | −0.01 ± 0.07 % |
| 1.0 MeV | 3.4138 ± 0.0017 | 3.3990 ± 0.0017 | 3.3977 ± 0.0007 | −0.04 ± 0.05 % |
| 1.5 MeV | 2.7323 ± 0.0012 | 2.7311 ± 0.0012 | 2.7294 ± 0.0002 | −0.06 ± 0.05 % |

Rayleigh scattering lowers the optical depth of this chord by 1.4 % at
0.8 MeV; the kernel follows it. With the Livermore list the same
(−0.02, −0.05, −0.06 %).

**Large fiducial volume** (R = 62 cm, h = 144 cm), 1 MeV, all deposits,
kernel / Geant4 for 1 to 4 interactions: 1.017 ± 0.012, 0.998 ± 0.007,
1.002 ± 0.006, 0.990 ± 0.007.

**Preset shielded**, scatters in passive materials on, 1 to 3 interactions:
0.981 ± 0.013, 1.015 ± 0.009, 1.006 ± 0.008. No kernel start after a Rayleigh
scatter of the walker.

Option off: no Rayleigh scatter in the output; the tests of steps 3 and 4
(equality with the Python code) pass unchanged.

## The matched comparison had Rayleigh scattering on one side

The "matched" comparisons (step 5 test, step 6 test, [paper
analysis](paper_analysis.md)) used the Geant4 standard list, on the assumption
that it has no Rayleigh scattering. It has. The run helper also skipped the
switch-off for this list. Since 28 November `rayleigh=False` switches Rayleigh
scattering off in Geant4 for every list, and the matched comparisons set it.

The paper selection was run again with Rayleigh scattering off in Geant4
(10⁹ primaries per energy, new seeds; the kernel sample is that of the paper
analysis). Kernel / plain Geant4:

| | 1 site | 2 sites | 3 sites |
| --- | --- | --- | --- |
| 1 MeV, Rayleigh off | 1.001 ± 0.008 | 0.995 ± 0.019 | 0.98 ± 0.06 |
| 1 MeV, Rayleigh on (first production) | 0.996 ± 0.008 | 1.013 ± 0.020 | 0.95 ± 0.05 |
| 1.5 MeV, Rayleigh off | 0.992 ± 0.006 | 1.015 ± 0.020 | 0.96 ± 0.08 |
| 1.5 MeV, Rayleigh on (first production) | 0.988 ± 0.006 | 0.974 ± 0.019 | 1.06 ± 0.09 |

Plain Geant4 with / without Rayleigh scattering, single site: 1.005 ± 0.011
(1 MeV), 1.004 ± 0.008 (1.5 MeV). The effect of Rayleigh scattering on this
selection is below 1 %.

Single site, both Geant4 samples together: 0.998 ± 0.005 at 1 MeV,
0.990 ± 0.004 at 1.5 MeV. The 1.5 MeV value is 2.4 standard deviations from 1
and is open; see below.

## Parts of the weight tested one by one

Made on 28 November to find the cause of the single-site difference. Pencil
beam on the chord, Rayleigh scattering off, 10⁷ plain Geant4 primaries.

| Part | Test | Result |
| --- | --- | --- |
| attenuation (p1, p2, p4) | optical depth of the chord, kernel against Geant4, 0.8, 1.0, 1.25, 1.5, 2.0 MeV, standard and Livermore | differences −0.06 to +0.04 %, errors 0.04 to 0.06 % |
| choice of process | share of Compton scattering in the first interaction, 0.8 to 2 MeV | equal within 0.01 % |
| Compton deposit in the window (p3) | probability of a deposit below 250, 50, 10 keV: kernel against the exact Klein-Nishina integral | equal to 5 digits |
| the same in Geant4 | Geant4 standard against the exact integral | equal within errors of 0.05 to 0.1 %; one run at 1.5 MeV 3.5 standard deviations high, a second run with another seed 1.5 low |
| deposit spectrum inside the window | kernel, 10⁶ events, against exact Klein-Nishina in 11 bins from 0 to 250 keV | within 0.5 % in every bin |

No part of the weight differs by more than 0.1 %. The 1 % at 1.5 MeV, if it
is real, is not in a single factor.

Open: single site at 1.5 MeV, 0.990 ± 0.004. Not Rayleigh scattering, not
pair production (its cross-section is in the attenuation test above), no
dependence on the deposit that repeats between samples. To be settled with
10¹⁰ plain Geant4 primaries on the cluster.
