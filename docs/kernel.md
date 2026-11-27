# The kernel

The kernel turns one start point, direction and energy into one weighted
event in the fiducial volume (FV). It is a port of `propagate()` of the Python
FastMC code (`particle.py`), written for any geometry. Status: step 4, gammas,
any number of forced interactions in the FV, recoil window on the summed
deposit.

## What it does

For a gamma of energy $E$ at point $\mathbf{r}$ with direction $\mathbf{d}$:

1. Trace the ray. If it does not cross the FV there is no event.
2. **Transport**, weight $p_1 = \exp(-\tau_1)$: no interaction between the
   start and the first entry of the FV. $\tau_1$ sums $\mu L$ over all
   materials on the way.
3. **Forced interaction**, weight $p_2$: the probability of an interaction
   inside the FV, given arrival at the entry. For one crossing of length $L$
   in one material this is $1 - \exp(-\mu L)$. The interaction point is drawn
   from the exponential distribution cut at the exit.
4. **Process**: Compton scattering or absorption, in the ratio of their
   attenuation coefficients at the interaction point.
    - Absorption (photoelectric effect, pair production): deposit $E$, no
      further weight.
    - Compton: angle from Klein-Nishina × $S(x)$ ([gamma physics](physics_gamma.md)),
      deposit $T$, azimuth uniform.
5. **Escape**, weight $p_4 = \exp(-\tau_4)$, Compton only: the scattered
   photon of energy $E - T$ leaves without an interaction in an active volume.
   $\tau_4$ sums over the segments in active volumes along the new direction.

The event weight is $w = w_\text{walker}\, p_1 p_2 p_3 p_4$. Each factor is
stored separately. Without a recoil window $p_3 = 1$.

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

`FmcPhysics` attaches the process `FmcProcess` to gammas, electrons and
positrons. With `/fastmc/enable false` it does nothing. With
`/fastmc/enable true` it calls the kernel at the start of every primary gamma
and after every scatter of that gamma in a passive material, and stops the
gamma when it enters an active volume
([Passive scatters and electron tracking](passive.md)).

Minimal macro for the geometry of the paper:

```
/fastmc/enable true
/fastmc/active/add LXe
/fastmc/fv/cylinder 57 134 0 0 0 cm
/fastmc/window 0 250 keV
/fastmc/nscatter 1 2 3
/fastmc/output/file events.csv
```

## Output (temporary, until step 5)

One line per energy deposit (site) in a CSV file. A weighted event is all
lines with the same `event` and `nscatter`.

| Column | Meaning |
| --- | --- |
| `event` | Geant4 event number of the primary |
| `nscatter` | number of forced interactions of this weighted event |
| `site` | 0, 1, ... in the order of the interactions |
| `weight` | event weight |
| `p1`, `p2`, `p3`, `p4` | the weight factors |
| `e0_keV`, `x0_mm`, `y0_mm`, `z0_mm` | energy and start point of the primary |
| `x_mm`, `y_mm`, `z_mm` | position of the deposit |
| `edep_keV` | energy deposited at this site |
| `process` | `compt` or `phot` |

Primaries whose ray misses the FV give no line. The rate per primary is the
sum of the weights divided by the number of primaries.

## Validation (step 3)

Test `step3_kernel_python` compares with the **unmodified** Python FastMC
code. Reference histograms are made by `tests/make_python_reference.py`, which
imports `particle.py`, `physics.py` and `cylinder.py` as they are.

Setup: 1 MeV gammas, uniform on the surface of the LXe cylinder (R = 65 cm,
h = 150 cm), isotropic; FV R = 57 cm, h = 134 cm; one forced interaction;
3×10⁶ primaries each. The kernel runs with `/fastmc/gamma/xsec xcom` and
`/fastmc/gamma/comptonGrid python`, so the physics tables are those of the
Python code.

| Quantity per primary | fastmc kernel | Python FastMC | difference / error |
| --- | --- | --- | --- |
| events in the FV | (2.718 ± 0.012)×10⁻³ | (2.725 ± 0.012)×10⁻³ | −0.40 |
| Compton scatter | (3.974 ± 0.025)×10⁻⁵ | (3.983 ± 0.025)×10⁻⁵ | −0.26 |
| absorption (deposit 1 MeV) | (2.679 ± 0.012)×10⁻³ | (2.685 ± 0.012)×10⁻³ | −0.39 |
| fraction of primaries with an event | 0.3042 | 0.3042 | |

| Distribution | chi-square / bins |
| --- | --- |
| deposit of Compton events, 20 keV bins | 30.4 / 40 |
| r² of the interaction point | 21.2 / 20 |
| z of the interaction point | 24.8 / 20 |

![Kernel against Python FastMC](img/kernel_step3.png)

Every event has weight = p1·p2·p3·p4 to 10⁻⁸.

With one forced interaction, almost all weight is in absorption events: a
Compton event needs the scattered photon to leave 8 cm or more of xenon
(mean $p_4$ = 0.0035). The low-energy events of the paper come from this
Compton part; the recoil window of step 4 selects them.

### Azimuth in the Python code

`physics.py` line 277 draws the azimuth of the Compton scatter as
`2*pi*uniform(0.1)`, which is uniform between 0.2π and 2π instead of 0 and 2π.
The reference used in the test corrects this from outside (option
`--fix-phi`, the file itself is not changed). A reference with the original
line is stored as well. The kernel agrees with both: the effect of the missing
azimuth range is below the statistical error of 0.6 % here.

### Speed

| Code | Time for 3×10⁶ primaries |
| --- | --- |
| Python FastMC | 163 s |
| fastmc kernel in Geant4, one thread | about 35 s, including start-up and writing the CSV file |

Not included in this test: comparison with plain Geant4 ("without FV" curve of
paper Fig. 2). It needs the reference mode of step 5.

## Validation (step 4)

Test `step4_window`: 1 MeV gammas, paper geometry, 1, 2 and 3 forced
interactions, 2×10⁶ primaries per run.

### Window sampling against selection afterwards

Sampling inside the window with weight $p_3$ must give the same number of
events as sampling without window and keeping the events that fall inside it.
Events per primary:

| Window (keV) | interactions | sampled in window | no window, selected | difference / error | error ratio |
| --- | --- | --- | --- | --- | --- |
| 0 to 250 | 1 | (1.783 ± 0.011)×10⁻⁵ | (1.799 ± 0.022)×10⁻⁵ | −0.66 | 2.0 |
| 0 to 250 | 2 | (2.625 ± 0.017)×10⁻⁶ | (2.651 ± 0.078)×10⁻⁶ | −0.33 | 4.5 |
| 0 to 250 | 3 | (2.688 ± 0.022)×10⁻⁷ | (2.60 ± 0.25)×10⁻⁷ | +0.35 | 11.3 |
| 50 to 250 | 1 | (1.436 ± 0.009)×10⁻⁵ | (1.416 ± 0.020)×10⁻⁵ | +0.94 | 2.2 |
| 50 to 250 | 2 | (2.534 ± 0.017)×10⁻⁶ | (2.574 ± 0.077)×10⁻⁶ | −0.51 | 4.6 |
| 50 to 250 | 3 | (2.656 ± 0.022)×10⁻⁷ | (2.60 ± 0.25)×10⁻⁷ | +0.24 | 11.3 |
| 900 to 1100 | 1 | (2.6686 ± 0.0042)×10⁻³ | (2.671 ± 0.015)×10⁻³ | −0.16 | 3.6 |
| 900 to 1100 | 2 | (8.619 ± 0.017)×10⁻³ | (8.660 ± 0.026)×10⁻³ | −1.33 | 1.5 |
| 900 to 1100 | 3 | (9.357 ± 0.017)×10⁻³ | (9.318 ± 0.023)×10⁻³ | +1.39 | 1.3 |

"Error ratio" is the gain of the window sampling for the same number of
primaries: for three interactions below 250 keV the error is 11 times smaller,
which is a factor 130 in primaries. Every event made with a window lies inside
it. In the window around 1 MeV all events end in absorption, as they must.

### Against the Python code, deposit below 250 keV

Reference: unmodified Python FastMC, `edep_max = 250`, 1.2×10⁷ primaries per
class (four seeds added with `tests/merge_references.py`). The kernel was run
with the same number of primaries (`tests/macros/kernel_window250_1MeV.mac`,
`check_window.py --python-only --n 12000000`).

| Interactions | fastmc kernel (1.2×10⁷ primaries) | Python FastMC (1.2×10⁷ primaries) | difference / error |
| --- | --- | --- | --- |
| 1 | (1.7941 ± 0.0046)×10⁻⁵ | (1.7889 ± 0.0046)×10⁻⁵ | +0.81 |
| 2 | (2.6414 ± 0.0072)×10⁻⁶ | (2.6361 ± 0.0071)×10⁻⁶ | +0.53 |

With equal numbers of primaries the two codes have equal errors: the method
and the weights are the same.

Shapes, chi-square / bins: one interaction: summed deposit 33.1/25, r² 25.4/17,
z 21.3/20. Two interactions (paper Fig. 6): summed deposit 27.3/25, first site
r² 16.1/20 and z 22.8/20, second site r² 24.3/18 and z 17.4/20, distance
between the sites 5.2/14.

![Kernel against Python FastMC, window 0 to 250 keV](img/kernel_step4.png)

The automated test `step4_window` makes the same comparison with 2×10⁶ kernel
primaries, to keep the test short (differences / errors −0.51 and −0.59).

Mean weight factors, window 0 to 250 keV:

| interactions | p1 | p2 | p3 | p4 | events per primary |
| --- | --- | --- | --- | --- | --- |
| 1 | 0.117 | 0.965 | 0.258 | 6.2×10⁻³ | 1.79×10⁻⁵ |
| 2 | 0.117 | 0.910 | 0.038 | 8.1×10⁻³ | 2.64×10⁻⁶ |
| 3 | 0.117 | 0.862 | 0.0039 | 1.0×10⁻² | 2.69×10⁻⁷ |

### Azimuth in the Python code, double scatters

With the original line 277 of `physics.py` the Python rate for two
interactions is (2.606 ± 0.010)×10⁻⁶ (6×10⁶ primaries), against
(2.636 ± 0.007)×10⁻⁶ with the azimuth from 0 to 2π: a difference of 1.1 %, 2.4
standard deviations. Not significant, and small against other uncertainties.

### Not in the test

The event number of paper Fig. 4 is not compared as a number from the paper;
the comparison is with the code that made that figure. A per-site threshold
(design 6.3) is not built.

## Limits at this step

- FV material must be a single element with a scattering function table (xenon).
- Gammas only; neutrons follow in step 7.
