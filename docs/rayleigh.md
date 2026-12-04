# Rayleigh scattering

Rayleigh (coherent) scattering changes the direction of a photon and leaves no
energy. The method of the first paper leaves it out; in fastmc it is an option
of the kernel.

## The option

```
/fastmc/gamma/rayleigh true      # default false: the method of the first paper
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
assumed; it works in every material and with every other option. Not every
physics list is supported; see the end of this section.

### Cut on the optical depth

```
/fastmc/gamma/rayleighCut 50     # default 50; 0 = no cut
```

A photon degraded by Compton scattering has a short Rayleigh length in xenon (about 3 cm at
100 keV, 3.0 g/cm³, NIST XCOM) but an even shorter absorption length (about 1.9 mm). Without a cut its drawn path
is a random walk of hundreds of Rayleigh scatters to the world boundary, each one a new
navigator trace, far beyond the point where the photon would have been absorbed: in the
XENONnT-size geometry at 2.615 MeV (settings of the paper's run X2) about 2500 scatters per
primary, 90 % of the run time.

With the cut, no more scatters are drawn once the optical depth of the other processes
(Compton, photoelectric absorption, pair production) in active volumes, counted from the
start of the path, passes the cut; the path goes on straight. Every use of the path beyond
that point carries a factor exp(−τ) ≤ exp(−cut): the survival in p1 and p2, and the escape
probability p4, which counts active volumes only. The result of a kernel call therefore
changes by at most exp(−50) ≈ 2·10⁻²², far below any statistical error.

The first ray of a start point is drawn once and shared by all numbers of interactions.

Measured on a laptop with the settings of X2 (ms per primary): 1.90 before, 1.19 with the
shared first ray, 0.249 with the cut at 50; with kernel Rayleigh off 0.21. The kernel
counts its paths, navigator traces and Rayleigh scatters per phase (first ray, after a site,
after the last site) and prints them at the end of the run. Test: `step10r_rayleigh_cut`
(a cut that is never reached gives the same events as no cut; the default cut gives the
same rates with about 8 times fewer scatters).

From Geant4, of the physics list in use:

| Quantity | Call |
| --- | --- |
| attenuation coefficient | `G4EmCalculator::GetCrossSectionPerVolume(E, gamma, "Rayl", material)`, the table of the tracking |
| element of a compound | `SelectRandomAtom` of the Rayleigh model |
| direction | angular generator of the Rayleigh model (form factor) |

The physics list must have Rayleigh scattering as a separate process `Rayl`,
so the general gamma process must be off (`/process/em/UseGeneralProcess false`
before `/run/initialize`; fastmc needs this anyway). The Rayleigh model must
have a separate angular generator. That is the Livermore Rayleigh model, used by
the electromagnetic constructors `G4EmStandardPhysics`,
`G4EmStandardPhysics_option3`, `G4EmStandardPhysics_option4` and
`G4EmLivermorePhysics`. The Penelope model (`G4EmPenelopePhysics`) has no
such generator: with it the run stops with a message that names the model.

Output: column `nrayleigh` per event, the number of Rayleigh scatters on the
path. On the last part of the path (after the last interaction) the scatters
are counted up to the cut, also behind the point where the photon would have
interacted; use the weighted mean.

## Walker in passive materials

A Rayleigh scatter of the walker (the photon that Geant4 follows through the
passive materials, [Passive scatters](passive.md)) does not start the kernel
again. A new start there would count photons twice: the kernel event from the
point before already holds all photons that arrive without a Compton scatter,
absorption or pair production, whether or not they changed direction.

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

Option off: no Rayleigh scatter in the output; the comparison with the Python
code ([The kernel](kernel.md)) is unchanged.

## Comparisons with the same physics on both sides

The Geant4 standard electromagnetic list has Rayleigh scattering. For a
comparison with the kernel without the option, switch it off in Geant4
(`/process/inactivate Rayl` after `/run/initialize`). On the selection of the
first paper (single sites below 250 keV) Rayleigh scattering changes the rate
by less than 1 %.

## Parts of the weight tested one by one

Pencil beam on the chord, Rayleigh scattering off, 10⁷ standard Geant4 primaries.

| Part | Test | Result |
| --- | --- | --- |
| attenuation (p1, p2, p4) | optical depth of the chord, kernel against Geant4, 0.8, 1.0, 1.25, 1.5, 2.0 MeV, standard and Livermore | differences −0.06 to +0.04 %, errors 0.04 to 0.06 % |
| choice of process | share of Compton scattering in the first interaction, 0.8 to 2 MeV | equal within 0.01 % |
| Compton deposit in the window (p3) | probability of a deposit below 250, 50, 10 keV: kernel against the exact Klein-Nishina integral | equal to 5 digits |
| deposit spectrum inside the window | kernel, 10⁶ events, against exact Klein-Nishina in 11 bins from 0 to 250 keV | within 0.5 % in every bin |

No part of the weight differs from Geant4 by more than 0.1 %.
