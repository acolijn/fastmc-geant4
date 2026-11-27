# The kernel

The kernel turns one start point, direction and energy into one weighted
event in the fiducial volume (FV). It is a port of `propagate()` of the Python
FastMC code (`particle.py`), written for any geometry. Status: step 3, gammas,
exactly one interaction in the FV, no recoil window.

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

The event weight is $w = w_\text{walker}\, p_1 p_2 p_3 p_4$, with $p_3 = 1$
until the recoil window of step 4. Each factor is stored separately.

For an FV that the ray crosses more than once, step 3 is generalised: $p_2$ is
the sum over the FV segments of (survival up to the segment) ×
$(1 - \exp(-\mu L))$. The material between two crossings attenuates but gives
no event. For a single crossing this is the formula above.

## How it is called

`FmcPhysics` attaches the process `FmcProcess` to gammas. With
`/fastmc/enable true` it calls the kernel once at the start of every primary
gamma and stops the Geant4 track (pure kernel mode). With
`/fastmc/enable false` it does nothing. Scatters in passive materials follow
in step 6.

Minimal macro for the geometry of the paper:

```
/fastmc/enable true
/fastmc/active/add LXe
/fastmc/fv/cylinder 57 134 0 0 0 cm
/fastmc/output/file events.csv
```

## Output (temporary, until step 5)

One line per weighted event in a CSV file:

| Column | Meaning |
| --- | --- |
| `event` | Geant4 event number of the primary |
| `weight` | event weight |
| `p1`, `p2`, `p3`, `p4` | the weight factors |
| `e0_keV`, `x0_mm`, `y0_mm`, `z0_mm` | energy and start point of the primary |
| `x_mm`, `y_mm`, `z_mm` | position of the deposit |
| `edep_keV` | deposited energy |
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

## Limits at this step

- FV material must be a single element with a scattering function table (xenon).
- One interaction in the FV; no recoil window; primaries only.
