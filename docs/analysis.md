# Plain Geant4 reference and analysis

Two tools to judge the accelerated simulation: a plain Geant4 run written in
the same format, and an analysis module with rates, errors and the
acceleration factor.

## Plain Geant4 reference mode

With the kernel off, class `FmcAnalogScorer` writes the events of an ordinary
Geant4 run in the format of the kernel, with weight 1.

```
/fastmc/enable false
/fastmc/analog/enable true
/fastmc/analog/mode gamma        # or: deposits, neutron
/fastmc/active/add Target
/fastmc/fv/cylinder 57 134 0 0 0 cm
/fastmc/window 0 250 keV         # optional
/fastmc/output/file geant4.h5
```

An event is written if it has energy in the FV and **no energy in an active
volume outside the FV**. That is the selection the kernel makes.

| Mode | Sites | Use |
| --- | --- | --- |
| `gamma` | the interactions of the primary gamma (Compton scatter, photoelectric absorption, pair production); deposit = energy lost by the gamma there; secondary particles are stopped | same physics as the kernel: every deposit local. Test of the method |
| `neutron` | the interactions of the primary neutron (a neutron leaving an inelastic scatter is followed on); deposit = energy deposited in the step plus the energy of the nuclei and light ions made there; every other particle is stopped. Site `process` is the Geant4 process name | same physics as the neutron kernel. Test of the method ([Neutrons](neutrons.md)) |
| `deposits` | all real energy deposits of all particles, grouped: deposits closer than `/fastmc/analog/clusterRadius` (default 3 mm) form one site | what a detector sees. Shows what the kernel leaves out |

With a window only events inside it are written. Events that can no longer
pass are aborted, which makes the plain run faster.

The scorer does not hook itself into Geant4, because the library must not
take over the actions of an application. The application calls it from its own
actions (the example does this):

```cpp
FmcAnalogScorer scorer;                     // one per thread
// BeginOfEventAction:  if (FmcAnalogScorer::IsActive()) scorer.BeginOfEvent();
// UserSteppingAction:  scorer.Step(step);
// EndOfEventAction:    scorer.EndOfEvent(event);
```

## Rates, errors and the acceleration factor

Module `analysis/fmc.py`. For N primaries, the score of primary i is
$x_i$ = summed weight of its events that pass the selection (0 if none).

$$
R = \frac{1}{N}\sum_i x_i,\qquad
\sigma_R^2 = \frac{\langle x^2\rangle - R^2}{N},\qquad
c^2 = N\left(\frac{\sigma_R}{R}\right)^2 = \frac{\langle x^2\rangle}{R^2} - 1
$$

$R$ is the rate per primary and $\sigma_R/R = c/\sqrt{N}$. For plain Monte
Carlo $c^2 = (1-R)/R$. The **acceleration factor**

$$
\alpha = \frac{c^2_{\text{plain}}}{c^2_{\text{accelerated}}}
$$

is the ratio of the numbers of primaries that give the same relative error
(first paper, Eq. 6 and 7). It does not depend on the computer. It belongs to
one selection.

`fmc.score(run, mask)` returns:

| Key | Meaning |
| --- | --- |
| `primaries` | number of primaries N of the run |
| `events` | number of selected weighted events |
| `primaries_with_event` | number of primaries with at least one selected event |
| `rate`, `error` | $R$ and $\sigma_R$ |
| `c2`, `c2_error` | $c^2$ and its error |
| `vov` | variance of the variance; above 0.1 the error is not reliable |
| `fraction` | fraction of primaries with a selected event; absent when no event is selected |
| `weight_efficiency` | $(\sum w)^2 / (n \sum w^2)$ over the selected events |
| `largest_share` | share of the largest score in the sum |

Further: `fmc.alpha(result)`, `fmc.cumulative_c2(run, mask)` (must be flat),
`fmc.histogram(run, column, edges, mask)`, `fmc.compare(a, b)`.

`analysis/fmcrun.py` starts runs of the example application from Python
(`fmcrun.run(exe, "out.h5", mode="kernel", energy_MeV=1.0, n=1000000, ...)`).

## Matched physics

To test the method, both sides must have the same physics:

| | Plain Geant4 | Kernel |
| --- | --- | --- |
| Physics list | `G4EmStandardPhysics`: Compton scattering with the free Klein-Nishina cross-section; Rayleigh scattering switched off (`/process/inactivate Rayl`; the list has it, see [Rayleigh scattering](rayleigh.md)) | cross-sections of that list |
| Compton angle | Klein-Nishina | `/fastmc/gamma/scatteringFunction false`: Klein-Nishina without S(x) |
| Deposits | scorer mode `gamma` | local by construction |

The option without S(x) exists for this comparison only.

### Cross-sections must be those of the tracking

Geant4 has two values for a cross-section: the value of the
model, and the value in the tables that the tracking uses (7 points per decade
of energy, interpolated). They differ by up to about a percent. With the model
values the kernel differed from plain Geant4 by 1 to 3 % per event class
(5 standard deviations with 2×10⁷ Geant4 primaries):

| Interactions, last process | kernel / Geant4, model values | kernel / Geant4, tracking values |
| --- | --- | --- |
| 1, Compton | 1.027 (+4.1 σ) | 1.012 (+1.9 σ) |
| 2, absorption | 0.988 (−5.4 σ) | 0.998 (−0.8 σ) |
| 3, absorption | 0.998 (−1.3 σ) | 1.001 (+0.4 σ) |
| 4, absorption | 1.003 (+1.6 σ) | 1.001 (+0.5 σ) |

The kernel therefore asks Geant4 for the tracking value
(`G4EmCalculator::GetCrossSectionPerVolume`) for every material of the
geometry.

## Test

Test `step5_geant4`, short version in a large FV (R = 62 cm, h = 144 cm,
1 MeV), matched physics, 2×10⁶ Geant4 and 5×10⁵ kernel primaries:

| Selection | interactions | kernel / Geant4 | difference / error |
| --- | --- | --- | --- |
| all deposits | 1 | 0.999 ± 0.010 | −0.12 |
| all deposits | 2 | 0.990 ± 0.006 | −1.62 |
| all deposits | 3 | 0.997 ± 0.005 | −0.56 |
| all deposits | 4 | 0.999 ± 0.006 | −0.21 |
| below 250 keV, sampled in window | 1 | 1.03 ± 0.04 | +0.83 |
| below 250 keV, sampled in window | 2 | 1.18 ± 0.12 | +1.76 |
| full energy | 1 | 0.998 ± 0.011 | −0.19 |
| full energy | 2 | 0.990 ± 0.006 | −1.71 |
| full energy | 3 | 0.997 ± 0.005 | −0.52 |

Root mean square of the nine differences / errors: 1.05. Plain Monte Carlo
$c^2$ from the scores equals $(1-R)/R$. The mode with real deposits gives
0.1272 events per primary against 0.1268 from the gamma interactions.

Comparisons with 10⁹ and more standard primaries: [Validation](validation.md).

## Speed

Single thread, initialisation excluded, 1.5 MeV, bare cylinder:

| Run | Time per primary |
| --- | --- |
| plain Geant4, gamma mode, standard physics | 14 µs |
| plain Geant4, real deposits, Livermore | 18 µs |
| kernel, one class | 13.5 µs |
| kernel, three classes | 17 µs |

In the bare cylinder the time per primary is about the same on both sides,
and the gain in computing time is the acceleration factor itself. With passive
materials around the xenon the kernel is called after every scatter of the
walker, and a primary costs more: in the cryostat geometry of the
[Validation](validation.md) about 4 times more for gamma rays (0.86 ms
against 0.22 ms; paper, section "Performance").
