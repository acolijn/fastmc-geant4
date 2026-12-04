# The kernel

The kernel turns one start point, direction and energy into one weighted
event in the fiducial volume (FV). It is a port of `propagate()` of the Python
FastMC code of the first paper (`particle.py`), written for any geometry. This
page describes the kernel for gamma rays; for neutrons see [Neutrons](neutrons.md).

## What it does

For a gamma of energy $E$ at point $\mathbf{r}$ with direction $\mathbf{d}$:

1. Trace the ray. If it does not cross the FV there is no event.
2. **Transport**, weight $p_1 = \exp(-\tau_1)$: no interaction between the
   start and the first entry of the FV. $\tau_1$ sums $\mu L$ over all
   materials on the way.
3. **Forced interaction**, weight $p_2$: the probability of an interaction
   inside the FV, given arrival at the entry. For one crossing of length $L$
   in one material this is $1 - \exp(-\mu L)$. The interaction point is drawn
   from the exponential distribution cut at the exit. The interaction is
   forced only on the parts of the FV that lie in active volumes; passive
   material inside the FV solid attenuates but gives no event.
4. **Process**: Compton scattering or absorption, in the ratio of their
   attenuation coefficients at the interaction point.
    - Absorption (photoelectric effect, pair production): deposit $E$, no
      further weight.
    - Compton: angle from Klein-Nishina × $S(x)$ ([gamma physics](physics_gamma.md)),
      deposit $T$, azimuth uniform.
5. **Escape**, weight $p_4 = \exp(-\tau_4)$, Compton only: the scattered
   photon of energy $E - T$ leaves without an interaction in an active volume.
   $\tau_4$ sums over the segments in active volumes along the new direction.
   With `/fastmc/followOut all` the sum stops where the photon leaves the
   active volume it is in; from there Geant4 follows it
   ([Neutrons](neutrons.md), "Follow-out").

The event weight is

$$
w = w_\text{walker}\, p_1\, p_2\, p_3\, p_4\, p_m\, p_\text{roulette} ,
$$

with $p_m$ the factor for sites of several particles in the FV
([Companions](companions.md), 1 without companions) and $p_\text{roulette}$
the factor of the Russian roulette (see [below](#russian-roulette), 1 when it
is off). Each factor is stored separately.

Without a recoil window $p_3 = 1$ for one interaction. For $N$ interactions
$p_3$ is the product of $f_{inc}$ (the Compton fraction of the attenuation
coefficient) over the first $N - 1$ interactions: those must be Compton
scatters, absorption is not allowed there (see "Recoil window" below).

For an FV that the ray crosses more than once, step 3 is generalised: $p_2$ is
the sum over the FV segments of (survival up to the segment) ×
$(1 - \exp(-\mu L))$. The material between two crossings attenuates but gives
no event. For a single crossing this is the formula above.

## Several interactions

`/fastmc/nscatter N` asks for exactly $N$ interactions in the FV. After a
Compton scatter that is not the last, steps 3 and 4 are repeated from the
interaction point along the new direction: the next interaction is forced
inside the FV ($p_2$ is the product over the interactions), and the escape
weight $p_4$ is applied after the last one. Absorption can only be the last
interaction.

A list, `/fastmc/nscatter 1 2 3`, makes one weighted event per number from
every start point. The classes "exactly 1", "exactly 2", ... interactions do
not overlap, so their rates add up to the total.

## Recoil window

`/fastmc/window Emin Emax unit` sets a window on the **summed** deposit of the
event. The kernel then samples only events inside the window and corrects with
the weight $p_3$. With $S$ the energy deposited in earlier interactions and
$E$ the photon energy before the interaction:

| Interaction | Compton deposit $T$ allowed in | Absorption (deposit $E$) |
| --- | --- | --- |
| not the last | $[0,\ E_{max} - S]$ | not allowed |
| the last | $[\max(0, E_{min} - S),\ E_{max} - S]$ | allowed if $E_{min} \le S + E \le E_{max}$ |

The probability that an interaction is accepted is

$$
P_{acc} = f_{inc}\, P_C(T_{lo}, T_{hi}) + f_{abs}\,[\text{absorption allowed}]
$$

with $f_{inc}$, $f_{abs}$ the fractions of Compton scattering and absorption
in the attenuation coefficient, and $P_C$ the probability of a Compton deposit
between the limits ([gamma physics](physics_gamma.md)). The process is chosen
in proportion to the two terms, the Compton angle is drawn between its limits,
and $p_3$ is the product of $P_{acc}$ over the interactions. If $P_{acc} = 0$
there is no event.

With $E_{min} = 0$ this is `select_scatter_process()` and `do_compton()` of the
Python code with its `edep_max` budget. The lower limit is new.

## How it is called

`FmcPhysics` attaches the process `FmcProcess` to all particles. With
`/fastmc/enable false` it does nothing. With `/fastmc/enable true` it calls the
kernel where a gamma ray or neutron is born and after every interaction of it in
a passive material, and stops it at its first Compton scatter, photoelectric
absorption or pair production in an active volume (a Rayleigh scatter does not
stop it; for neutrons any interaction does)
([Passive scatters and electron tracking](passive.md),
[Sources and start rule](sources.md)).

Minimal macro for the bare cylinder of the first paper. fastmc needs the
separate gamma processes of Geant4: the general gamma process must be off
before `/run/initialize`, or the run stops.

```
/process/em/UseGeneralProcess false
/fastmc/enable true
/fastmc/active/add Target
/fastmc/fv/cylinder 57 134 0 0 0 cm
/fastmc/window 0 250 keV
/fastmc/nscatter 1 2 3
/fastmc/output/file events.h5
```

The output is described on the page [Output files](output.md): one row per
weighted event and one per site, with the weight factors p1 to p4 stored
separately. Primaries whose ray misses the FV give no event; the rate per
primary is the sum of the weights divided by the number of primaries.

## Russian roulette

Option, off by default (`/fastmc/roulette/use true`). Most events from start points far
from the fiducial volume carry a negligible weight: in a XENONnT-size detector with a
2.6 MeV source (settings of the paper's run X2) about 80 % of the events have a weight
below 1e-12, and together they carry about 1e-8 of the rate. Since p2, p3 and p4 are probabilities, walker weight × p1 is an
upper bound of the weight of every event of a start point. The first ray of a start point
is traced once and shared by all numbers of interactions (always, also without the option);
if the bound is below the threshold (`/fastmc/roulette/threshold`, default 1e-12), the kernel runs with
probability q (`/fastmc/roulette/survival`, default 0.1) and its events get the factor
1/q, stored as `p_roulette`. The estimate stays unbiased; works for any geometry (p1 is
taken along the actual ray).

Sharing the first ray does not change the output: without kernel Rayleigh scattering the
first ray is a straight line, and with the option off the events are the same, event by
event, as when the ray is traced anew for every number of interactions. Measured on a laptop (XENONnT-size inner vessel source, 2.615 MeV, nscatter 1 to 4,
follow-out all), ms per primary:

| | kernel Rayleigh off | kernel Rayleigh on (cut 50) |
| --- | --- | --- |
| roulette off | 0.251 | 0.249 |
| roulette at 1e-12 | 0.225 | 0.220 |

Most of the remaining time goes to the Geant4 walker and the follow-out of the events
that are kept.

Test: `step10_roulette`.

## Validation against the Python code

The tests `step3_kernel_python` and `step4_window` compare the kernel with the
unmodified Python FastMC code (reference histograms made by
`tests/make_python_reference.py`), with the attenuation tables and the angular
grid of the Python code (`/fastmc/gamma/xsec xcom`,
`/fastmc/gamma/comptonGrid python`). Bare cylinder, 1 MeV gamma rays from the
surface, 1.2×10⁷ primaries on each side, summed deposit below 250 keV:

| Interactions | fastmc | Python FastMC | difference / error |
| --- | --- | --- | --- |
| 1 | (1.7941 ± 0.0046)×10⁻⁵ | (1.7889 ± 0.0046)×10⁻⁵ | +0.81 |
| 2 | (2.6414 ± 0.0072)×10⁻⁶ | (2.6361 ± 0.0071)×10⁻⁶ | +0.53 |

With equal numbers of primaries the two codes have equal errors: the method
and the weights are the same. Spectra and positions agree as well.

![Kernel against Python FastMC, window 0 to 250 keV](img/kernel_python.png)

`step4_window` also checks that sampling inside the window with the weight p3
gives the same rates as sampling without window and selecting afterwards, for
1, 2 and 3 interactions and three windows.

The Python code draws the azimuth of a Compton scatter between 0.2π and 2π
(`physics.py`, `uniform(0.1)`). The reference used in the tests corrects this
from outside; the effect is 1.1 % on double scatters and none on single
scatters.

Comparisons with standard Geant4: [Validation](validation.md).

## Limits

- The fiducial volume material must be a single element. Any element works:
  its scattering function S(x) is read from the Geant4 data set G4EMLOW
  (`comp/ce-sf-<Z>.dat`). The XCOM option (`/fastmc/gamma/xsec xcom`) has a
  table for Z = 54 (xenon) only.
