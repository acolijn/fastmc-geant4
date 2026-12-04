# Gamma physics

This page first describes the interactions of gammas of 10 keV to 10 MeV in
the materials of a liquid xenon detector, with the formulas and the numbers
that Geant4 gives. It then describes how fastmc computes them inside the
kernel and how that was checked. The overview of the chapter is on
[Physics overview](physics_overview.md).

All curves on this page are Geant4 values (physics list `Shielding` with the
Livermore electromagnetic option, as in the example application), read from
the `physics` group of a run output file, unless the caption says otherwise.
Script: `docs/scripts/physics_figures.py`.

## Interactions of gammas with matter

Four processes matter between 10 keV and 10 MeV:

| Process | What happens | Energy left in the material | Direction of the gamma |
| --- | --- | --- | --- |
| Photoabsorption | the gamma is absorbed by a bound electron, which leaves the atom | all of it (electron plus the X-rays and Auger electrons of the vacancy) | gamma ends |
| Compton (incoherent) scattering | the gamma scatters on one electron, which recoils | the electron energy $T$, from 0 to the Compton edge | changed |
| Rayleigh (coherent) scattering | the gamma scatters on the atom as a whole | none | changed, mostly forward |
| Pair production | above $2m_ec^2$ = 1.022 MeV the gamma converts into an electron and a positron | $E - 2m_ec^2$ as kinetic energy; the positron annihilates into two gammas of 511 keV | gamma ends |

![Mass attenuation coefficient of xenon](img/physics_gamma_attenuation_xe.png)

*Mass attenuation coefficient $\mu/\rho$ of xenon per process. Lines: Geant4.
Points: NIST XCOM. The total agrees within 0.5 % between 50 keV and 10 MeV
(0.9976 at 1 MeV, 1.0055 at 200 keV). The Rayleigh part differs by up to
10 % below 100 keV (different form factors), where it is a small part of the
total.*

### Attenuation

A narrow beam of gammas in a material loses intensity as

$$
I(s) = I_0\, e^{-\mu s},\qquad
\mu = \sum_{\text{processes}} \mu_i = \frac{\rho N_A}{A}\,\sigma_{\text{tot}},
$$

with $\sigma_{\text{tot}}$ the cross-section per atom and $\rho N_A/A$ the
number of atoms per volume (for a compound, the sum over its elements). The
probability that a gamma crosses a path through several materials without
interaction is

$$
P_{\text{none}} = e^{-\tau},\qquad \tau = \int \mu(\vec r)\,dl ,
$$

the optical depth $\tau$. The distance to the first interaction has the
density $\mu\, e^{-\mu s}$ with mean $\lambda = 1/\mu$, the mean free path.
These two formulas are the core of the kernel: $e^{-\tau}$ gives the weights
$p_1$ (no interaction on the way to the fiducial volume) and $p_4$ (escape),
its complement $1 - e^{-\tau}$ gives $p_2$ (an interaction inside the
fiducial volume), and the interaction point is drawn from the truncated
density (see [The kernel](kernel.md)).

The mass attenuation coefficient $\mu/\rho$ hardly depends on the material
above a few hundred keV, where Compton scattering dominates: it is then
proportional to the number of electrons per mass, $Z/A$, which is 0.41 for
xenon, 0.46 for titanium and iron, 0.48 for PTFE and 0.56 for water. At low
energy it depends strongly on $Z$ through photoabsorption.

![Mean free path of gammas](img/physics_gamma_mfp.png)

*Mean free path of gammas in the materials of the example geometries. Dotted
lines: gamma lines of the table below.*

Mean free path (cm) for common background lines, all processes:

| Line | Energy (keV) | liquid xenon (3.0 g/cm³) | PTFE | titanium | stainless steel | water |
| --- | --- | --- | --- | --- | --- | --- |
| Pb-212 | 238.6 | 1.25 | 4.07 | 1.87 | 0.98 | 7.76 |
| Tl-208 | 583.2 | 3.95 | 5.80 | 2.89 | 1.60 | 11.0 |
| Bi-214 | 609.3 | 4.09 | 5.91 | 2.95 | 1.64 | 11.3 |
| Co-60 | 1173.2 | 6.38 | 8.07 | 4.06 | 2.27 | 15.3 |
| Co-60 | 1332.5 | 6.85 | 8.61 | 4.33 | 2.42 | 16.4 |
| K-40 | 1460.8 | 7.18 | 9.03 | 4.54 | 2.53 | 17.2 |
| Bi-214 | 1764.5 | 7.83 | 9.97 | 4.98 | 2.77 | 19.0 |
| Tl-208 | 2614.5 | 8.84 | 12.3 | 5.95 | 3.29 | 23.4 |

At the real liquid xenon density of 2.86 g/cm³ the lengths are 5 % longer.

### Which process happens

![Process fractions in liquid xenon](img/physics_gamma_fractions_xe.png)

| Energy (keV) | photoabsorption | Compton | Rayleigh | pair production |
| --- | --- | --- | --- | --- |
| 50 | 0.963 | 0.009 | 0.029 | 0 |
| 100 | 0.888 | 0.054 | 0.058 | 0 |
| 238.6 | 0.572 | 0.343 | 0.085 | 0 |
| 500 | 0.215 | 0.730 | 0.055 | 0 |
| 1000 | 0.075 | 0.902 | 0.023 | 0 |
| 2614.5 | 0.021 | 0.821 | 0.005 | 0.153 |
| 5000 | 0.009 | 0.574 | 0.001 | 0.416 |

Photoabsorption dominates below about 300 keV in xenon, Compton scattering
from 300 keV to about 6 MeV, pair production above (NIST XCOM: pair production
overtakes Compton scattering between 6 and 7 MeV).

### Photoabsorption

The cross-section per atom falls steeply with energy and rises steeply with
the atomic number, roughly

$$
\sigma_{\text{pe}} \propto \frac{Z^{n}}{E^{3.5}},\qquad n \approx 4 \text{ to } 5,
$$

with jumps at the binding energies of the shells: the K edge of xenon at
34.56 keV and the L edges between 4.8 and 5.5 keV. About 80 % of the
absorptions above the K edge take place on the two K electrons. The
photoelectron gets $E - B$, with $B$ the binding energy; the vacancy is filled
by a K X-ray of 29.5 to 34 keV (fluorescence yield about 0.89) or by Auger
electrons. In liquid xenon a K X-ray travels about 0.4 mm before absorption,
so the whole energy is normally one site.

### Compton scattering

For a free electron at rest, energy and momentum conservation give the energy
$E'$ of the scattered gamma and the energy $T$ of the electron,

$$
\frac{E'}{E} = P = \frac{1}{1 + k(1-\cos\theta)},\qquad
T = E - E' ,\qquad k = \frac{E}{m_ec^2}.
$$

The largest deposit is at $\theta = 180^\circ$, the Compton edge

$$
T_{\max} = E\,\frac{2k}{1+2k}
$$

(115 keV at 238.6 keV, 1118 keV at 1332.5 keV, 2382 keV at 2614.5 keV). The
differential cross-section per electron is the Klein–Nishina formula

$$
\left(\frac{d\sigma}{d\Omega}\right)_{\text{KN}} = \frac{r_e^2}{2}\,P^2
\left(P + \frac{1}{P} - \sin^2\theta\right),
$$

with $r_e$ = 2.818 fm the classical electron radius. Integrated over angles,

$$
\sigma_{\text{KN}} = 2\pi r_e^2 \left\{ \frac{1+k}{k^2}
\left[\frac{2(1+k)}{1+2k} - \frac{\ln(1+2k)}{k}\right]
+ \frac{\ln(1+2k)}{2k} - \frac{1+3k}{(1+2k)^2}\right\},
$$

which goes to the Thomson value $8\pi r_e^2/3$ = 0.665 b at low energy and
falls roughly as $\ln(2k)/k$ at high energy. At high energy the gamma
scatters forward, and the deposit spectrum is flat at low $T$ with a rise to
the edge:

$$
\frac{d\sigma}{dT} = 2\pi\,\frac{d\sigma}{d\Omega}\,\frac{m_ec^2}{E'^2}.
$$

**Bound electrons.** The electrons of xenon are bound. For a small momentum
transfer the atom cannot be ionised and the scatter is suppressed. This is
described by the incoherent scattering function $S(x, Z)$, which goes from 0
at $x = 0$ to $Z$ at large $x$:

$$
\frac{d\sigma}{d\Omega} = \left(\frac{d\sigma}{d\Omega}\right)_{\text{KN}} S(x, Z),
\qquad x = \frac{\sin(\theta/2)}{\lambda} = \frac{E}{hc}\sin\frac{\theta}{2},
$$

with $hc$ = 12.398 keV Å. Small angles give small deposits, so $S$ removes
most of the smallest deposits, exactly the region of a dark matter search.

![Compton angle distribution and scattering functions](img/physics_gamma_compton_angle.png)

*Left: angular distribution per electron, free (dashed) and with $S(x)/Z$
(solid). Right: incoherent scattering function $S(x)/Z$ of xenon from the
Geant4 data set G4EMLOW (`comp/ce-sf-54.dat`, as used by the kernel), and the
coherent form factor $[F(x)/Z]^2$ of Hubbell et al. (1975), from the Python
FastMC repository. Not Geant4 cross-sections; computed by the script from
these tables.*

![Compton deposit spectra](img/physics_gamma_compton_spectrum.png)

*Deposit spectra per atom of xenon. Right: the low-deposit region on a
logarithmic scale, free Klein–Nishina (dashed) and with $S(x)$ (solid).*

Fraction of Compton scatters with a deposit below $T$, with $S(x)$ and
(in brackets) for free electrons:

| Gamma energy (keV) | $T$ < 1 keV | $T$ < 10 keV | $T$ < 100 keV | $\sigma$ bound / free |
| --- | --- | --- | --- | --- |
| 238.6 | 6.2×10⁻³ (1.2×10⁻²) | 0.093 (0.112) | 0.818 (0.825) | 0.962 |
| 609.3 | 1.3×10⁻³ (2.6×10⁻³) | 0.021 (0.026) | 0.233 (0.241) | 0.990 |
| 1332.5 | 4.1×10⁻⁴ (7.9×10⁻⁴) | 6.4×10⁻³ (7.9×10⁻³) | 0.075 (0.078) | 0.997 |
| 2614.5 | 1.5×10⁻⁴ (3.0×10⁻⁴) | 2.4×10⁻³ (3.0×10⁻³) | 0.029 (0.030) | 0.999 |

Binding halves the rate of deposits below 1 keV and lowers that below 10 keV
by about 20 %; it hardly changes the total cross-section above 500 keV.

**Doppler broadening.** The bound electron also moves. At a fixed angle the
deposit is then not one value but is smeared around the free value. In the
impulse approximation the double-differential cross-section is

$$
\frac{d^2\sigma}{d\Omega\,dE'} \approx \left(\frac{d\sigma}{d\Omega}\right)_{\text{KN}}
\sum_{\text{shells } i} n_i\, J_i(p_z)\,\frac{dp_z}{dE'}\;
\Theta(E - E' - B_i),
$$

with $n_i$ the number of electrons in shell $i$, $B_i$ its binding energy,
$J_i$ its Compton profile, and $p_z$ the projection of the electron momentum
on the momentum transfer,

$$
p_z = m_ec\;\frac{E E'(1-\cos\theta) - m_ec^2 (E - E')}
{m_ec^2\,\sqrt{E^2 + E'^2 - 2EE'\cos\theta}} .
$$

$p_z = 0$ gives back the free Compton formula. The step function makes the
steps in the deposit spectrum at the shell binding energies (1, 5 and 35 keV
in xenon). Integrated over $E'$, the sum gives back $S(x)$ approximately.
fastmc has this as an option; see "Shell binding and Doppler broadening"
below.

### Rayleigh scattering

The gamma scatters on the atom as a whole, without energy transfer:

$$
\frac{d\sigma}{d\Omega} = \frac{r_e^2}{2}\,(1+\cos^2\theta)\,F(x, Z)^2 ,
$$

with the atomic form factor $F$, which goes from $Z$ at $x = 0$ to 0 at large
$x$. At MeV energies $F$ confines the scatter to a few degrees. Rayleigh
scattering leaves no energy; it only changes the direction and so the path
to the fiducial volume. It is 2 % of the interactions at 1 MeV and 8 % at
239 keV in xenon. The kernel can include it; see
[Rayleigh scattering](rayleigh.md).

### Pair production

Above $2m_ec^2$ the gamma can convert in the field of a nucleus (threshold
1.022 MeV) or of an electron (threshold $4m_ec^2$ = 2.04 MeV, a factor about
$1/Z$ smaller). The cross-section grows with $Z^2$ and, at high energy, as
$\ln(2k)$. The electron and positron deposit $E - 2m_ec^2$ near the point of
conversion; the two annihilation gammas of 511 keV leave in opposite
directions and usually make further sites or escape. In the kernel a
conversion is treated as full absorption unless electrons are followed.

## What this means for backgrounds

- **Self-shielding.** A gamma from outside reaches a depth $z$ in the xenon
  without interaction with probability $e^{-z/\lambda}$, with $\lambda$ = 7 cm
  at 1.3 MeV. After 30 cm only 1.3 % is left, after 60 cm 0.016 %. The
  fiducial volume is chosen deep enough that these few gammas are the
  background, which is what makes it expensive to simulate.
- **A background event is one low-energy Compton scatter and an escape.** The
  gamma must reach the fiducial volume, scatter there once at a small angle
  (deposit below about 10 keV for a dark matter search: 0.6 % of the
  scatters at 1.3 MeV), and leave without a further interaction. Each of the
  three steps is improbable; the kernel forces all three and keeps their
  probabilities as weights.
- **Photoabsorption does not give low-energy single sites** above a few
  hundred keV: it takes the whole energy.
- **Rayleigh scattering** changes paths only by small angles at MeV
  energies; it matters little for the rate but can be switched on.
- **Higher energies penetrate further.** The lines of Tl-208 (2.6 MeV) and
  Bi-214 (1.76, 2.2 MeV) dominate the background deep in the xenon.

## How fastmc computes it

Inside the fiducial volume the kernel uses the physics of the Python FastMC
code and of the paper: photoelectric absorption, and Compton scattering on
bound electrons. This part describes what is implemented and how it
was checked.

### Compton scattering with the scattering function

The differential cross-section per atom is the Klein-Nishina cross-section
times the incoherent scattering function $S(x, Z)$ of Hubbell et al.
(J. Phys. Chem. Ref. Data 4 (1975) 471), read for every element from the Geant4 data set
G4EMLOW (`comp/ce-sf-<Z>.dat`, EPDL97, the same values):

$$
\frac{d\sigma}{d\Omega} = \frac{r_e^2}{2}\,P^2\left(P + \frac{1}{P} - \sin^2\theta\right) S(x,Z),
\qquad P = \frac{E'}{E} = \frac{1}{1 + k\,(1-\cos\theta)},\quad k = \frac{E}{m_e c^2}
$$

$$
x = \frac{\sin(\theta/2)}{\lambda} = 20.60774 \cdot 2k\,\sqrt{\frac{1-\cos\theta}{2}}\ \ [\text{Å}^{-1}],
\qquad T = E - E' = E\,(1-P)
$$

$T$ is the energy deposit. $S$ goes to zero at small $x$: small scattering
angles, and so small deposits, are suppressed because the electrons are bound.

Class `FmcCompton` tabulates the cumulative distribution of this cross-section
and provides, for a photon energy $E$ and a deposit window $[T_{lo}, T_{hi}]$:

- `WindowProbability`: the probability that one scatter deposits an energy in
  the window. This is the weight $p_3$ of the paper for the Compton part.
- `SampleOneMinusCos`: a scattering angle drawn only from the window.

The relation between deposit and angle is
$1-\cos\theta = m_e c^2\,(1/(E-T) - 1/E)$.

Tables are built once for 1 keV to 20 MeV (50 per decade) and interpolated in
energy. The class is read-only after construction. Its only use of Geant4 is
to find the data set: the scattering function is read from the directory that
`G4FindDataDir("G4LEDATA")` gives.

#### Angular grid

| Grid | Definition | Use |
| --- | --- | --- |
| `accurate` (default) | 3000 points logarithmic in $1-\cos\theta$ from $10^{-12}$ to 2, trapezoidal integral | all physics results |
| `python` | 10001 points uniform in $\cos\theta$, cumulative sum, as in `physics.py` `do_compton` | one-to-one comparison with the Python code |

Select with `/fastmc/gamma/comptonGrid accurate|python`.

The uniform grid of the Python code is too coarse for small deposits of
high-energy gammas, because the whole window then lies within a few grid
points next to $\cos\theta = 1$. Probability of a deposit below $T$ on the
Python grid, relative to the accurate result:

| Gamma energy | T < 1 keV | T < 5 keV | T < 10 keV | T < 50 keV | T < 250 keV |
| --- | --- | --- | --- | --- | --- |
| 0.2 MeV | 0.990 | 0.998 | 0.999 | 1.000 | 1.000 |
| 0.5 MeV | 0.925 | 0.987 | 0.994 | 0.999 | 1.000 |
| 1.0 MeV | 0.655 | 0.940 | 0.972 | 0.995 | 0.999 |
| 2.6 MeV | 0 | 0.505 | 0.766 | 0.958 | 0.993 |

For the selection of the paper (deposit below 250 keV, gammas of 1 to 1.5 MeV)
the two grids agree to better than 0.1 %. For keV windows the accurate grid is
needed. The physics formula is the same in both.

#### Effect of the scattering function

Probability of a deposit below $T$ with $S(x)$, relative to free
Klein-Nishina, for xenon and gamma energies from 0.2 to 2.6 MeV:

| T < 1 keV | T < 5 keV | T < 10 keV | T < 50 keV |
| --- | --- | --- | --- |
| 0.51 to 0.54 | 0.73 to 0.76 | 0.81 to 0.84 | 0.93 to 0.97 |

Not included by default, as in the paper: Doppler broadening, the smearing
of $T$ at a fixed angle by the momentum of the bound electron. See the option
"Shell binding and Doppler broadening in the kernel" below.

### Attenuation coefficients in the kernel

Class `FmcGammaPhysics` gives the attenuation coefficients per material, split
as in the Python code:

| Part | Processes |
| --- | --- |
| incoherent | Compton scattering |
| absorption | photoelectric effect plus pair production, both treated as full absorption |

Rayleigh (coherent) scattering is left out by default, as in the Python code
(option: [Rayleigh scattering](rayleigh.md)).

| Source | Command | Definition |
| --- | --- | --- |
| Geant4 (default) | `/fastmc/gamma/xsec geant4` | `G4EmCalculator`, processes `phot`, `compt`, `conv` of the physics list in use, tabulated at 200 points per decade |
| XCOM | `/fastmc/gamma/xsec xcom` | NIST XCOM table with linear interpolation, as in the Python code; only for xenon (Z = 54, table `data/xcom_Z54.txt`) |

`/fastmc/gamma/dump <material> <file>` writes the coefficients to a CSV file.

The XCOM table has few energies (for example 0.1, 0.15, 0.2 MeV). Linear
interpolation between them, as in the Python code, overestimates the
attenuation where it falls steeply:

| Energy (MeV) | 0.07 | 0.09 | 0.125 | 0.175 | 0.25 | 0.35 | 0.7 | 0.9 | 1.75 | 2.6 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| XCOM linear / Geant4 | 1.11 | 1.07 | 1.22 | 1.09 | 1.14 | 1.05 | 1.02 | 1.01 | 1.01 | 1.02 |

At the energies of the XCOM table itself, Geant4 and XCOM agree within 0.4 %.
The XCOM option therefore reproduces the Python code, including this
interpolation effect, and is meant for comparison only. Physics results use
the Geant4 coefficients.

### Validation

| Test | Check | Result |
| --- | --- | --- |
| `step1_compton` | window probabilities, accurate grid, against an independent fine-grid numpy calculation | agree within 0.02 % (tolerance 1 %) |
| | window probabilities, Python grid, against the Python procedure in numpy | agree within 0.02 % |
| | interpolation between energy tables against tables built at the exact energy | largest deviation 0.01 % |
| | integrated cross-section against the NIST XCOM incoherent cross-section, 20 keV to 10 MeV | within 1 % (tolerance 2 %) |
| | 10 sampled deposit spectra of 10^6 scatters each, against the expected spectra | chi-square per degree of freedom 0.7 to 1.4 |
| `step1_attenuation` | Geant4 against XCOM in liquid xenon at the XCOM energies, 40 keV to 10 MeV | largest deviation 0.39 % (tolerance 1 %) |

The integrated cross-section test is independent of the Python code: XCOM
computes its incoherent cross-section from the same formula, so agreement
confirms both the formula and the scattering function table.

Run the tests with `ctest` in the build directory, or the scripts in `tests/`
directly to see the tables.

### Shell binding and Doppler broadening (study V3)

The kernel fixes the deposit by the scattering angle. In reality the electron
is bound and moves: a shell contributes only when the deposit exceeds its
binding energy, and the deposit at a fixed angle is smeared by the electron
momentum (Doppler broadening). To see how much this matters, single Compton
scatters in liquid xenon were sampled from five Geant4 Compton models
(2×10⁷ scatters per energy) and compared with the fastmc calculation.

Probability of a deposit in a window, ratio of the Geant4 model to fastmc
(Klein-Nishina × S, no Doppler), for 1 MeV gammas:

| Window (keV) | Livermore | Monash | Penelope | KleinNishinaModel | Free Klein-Nishina |
| --- | --- | --- | --- | --- | --- |
| 0 to 1 | 0.99 | 1.01 | 0.99 | 1.00 | 1.93 |
| 1 to 2 | 1.15 | 1.13 | 1.15 | 1.15 | 1.41 |
| 2 to 5 | 1.02 | 1.01 | 1.03 | 1.02 | 1.23 |
| 5 to 10 | 1.08 | 1.06 | 1.08 | 1.09 | 1.12 |
| 10 to 20 | 1.02 | 1.03 | 1.03 | 1.03 | 1.06 |
| 20 to 50 | 1.01 | 1.02 | 1.01 | 1.01 | 1.03 |
| 0 to 50 | 1.02 | 1.02 | 1.02 | 1.02 | 1.07 |

Statistical errors are below 1 %. The results at 0.2 and 2.6 MeV are the same
within 1 to 4 %.

![Deposit spectrum at 1 MeV](img/doppler_1p0MeV.png)

Findings:

- The four models with bound electrons agree with each other within a few
  percent and show steps at the xenon shell binding energies: near 1 keV
  (M shells), 5 keV (L shells) and 35 keV (K shell).
- fastmc follows the average but smooths over these steps. It is low by 12 to
  17 % between 1 and 2 keV and by 5 to 9 % between 5 and 10 keV, and within
  3 % elsewhere and for windows wider than about 10 keV.
- Without the scattering function (free Klein-Nishina) the rate below 1 keV is
  too high by a factor 1.9. The scattering function is the dominant correction.
- The selection of the paper (deposits below 250 keV) is not affected.

Reproduce with `tests/compton_models/` (program `compton_models`, script `analyse.py`).

### Shell binding and Doppler broadening in the kernel

Switch: `/fastmc/gamma/doppler true`. Default `false`: the deposit is fixed by
the angle, exactly the method of the paper and of the Python code.

With the option on, the scattering angle is drawn as before, from
Klein-Nishina × S(x). The deposit then follows from the angle and from the
state of the electron (class `FmcDoppler`):

1. a shell is chosen in proportion to its number of electrons;
2. the momentum $p_z$ of the electron along the scattering vector is drawn
   from the Compton profile of that shell;
3. the energy $E'$ of the scattered photon follows from the angle and $p_z$;
4. if $E'$ is above $E$ minus the binding energy of the shell, the procedure
   starts again: that shell cannot take so small a deposit.

This is the impulse approximation as in `G4LivermoreComptonModel`, with the
same data from the Geant4 data set G4EMLOW: shell occupancies, binding
energies, and the Compton profiles of Biggs et al. The deposit $E - E'$
includes the binding energy.

#### With a recoil window

The deposit is no longer a function of the angle, so a deposit limit cannot be
turned into an angle limit exactly. The kernel draws the angle in a range that
is widened on both sides by the largest Doppler shift it takes into account,

$$
\Delta T = \frac{\sqrt{2\, m_e c^2\, T}}{m_e c^2}\; p_{max} c ,\qquad p_{max} = 30\ \text{atomic units}
$$

(at least 2 keV), with $T$ the limit. The weight $p_3$ is the probability of
the widened range. An event whose deposit ends outside the true limits is
dropped. The estimate stays correct; only events with an electron momentum
above $p_{max}$ that cross the limit from outside the widened range are
missed. In xenon only the two K-shell electrons reach such momenta.

The price is that some kernel calls give no event: for a window of 0 to
250 keV the widened range is 0 to 360 keV.

#### Validation

Test `step5a_doppler`. Probability of a deposit in a window for one Compton
scatter in liquid xenon, fastmc with the option on divided by Geant4
Livermore, 10⁷ scatters each:

| Window (keV) | 0.2 MeV | 1 MeV | 2.6 MeV | option off, 1 MeV (study V3) |
| --- | --- | --- | --- | --- |
| 0 to 1 | 0.998 ± 0.005 | 1.027 ± 0.018 | 0.96 ± 0.04 | 1.01 |
| 1 to 2 | 0.995 ± 0.004 | 0.999 ± 0.014 | 0.96 ± 0.03 | 0.87 |
| 2 to 5 | 0.999 ± 0.002 | 0.995 ± 0.008 | 1.019 ± 0.017 | 0.98 |
| 5 to 10 | 1.003 ± 0.002 | 1.005 ± 0.006 | 1.000 ± 0.012 | 0.93 |
| 10 to 20 | 1.005 ± 0.001 | 1.004 ± 0.004 | 1.006 ± 0.008 | 0.98 |
| 20 to 50 | 1.000 ± 0.001 | 0.995 ± 0.002 | 1.008 ± 0.005 | 0.99 |
| 0 to 50 | 1.001 ± 0.001 | 0.998 ± 0.002 | 1.006 ± 0.004 | 0.98 |

The steps at the shell edges are reproduced. At 0.2 MeV, where the statistics
are best, the agreement is 0.5 % or better in every window. Both use the same
scattering function data (G4EMLOW); the cause of the remaining differences at
that level has not been identified.

![Deposit spectra with shell binding and Doppler broadening](img/doppler_step5a.png)

Kernel with the option on, 1 MeV, large fiducial volume: sampling in a window
against selection afterwards.

| Window (keV) | interactions | sampled in window | no window, selected | difference / error |
| --- | --- | --- | --- | --- |
| 0 to 250 | 1 | (3.721 ± 0.038)×10⁻⁴ | (3.774 ± 0.037)×10⁻⁴ | −0.99 |
| 0 to 250 | 2 | (5.62 ± 0.07)×10⁻⁵ | (5.71 ± 0.13)×10⁻⁵ | −0.58 |
| 1 to 10 | 1 | (1.269 ± 0.021)×10⁻⁵ | (1.285 ± 0.068)×10⁻⁵ | −0.22 |
| 1 to 10 | 2 | (5.4 ± 0.2)×10⁻⁸ | (1.4 ± 0.6)×10⁻⁷ | −1.26 |

With the option off no Compton deposit exceeds the Compton edge (796.5 keV at
1 MeV); with the option on deposits up to 949 keV occur.

Not followed: fluorescence photons and Auger electrons after the ionisation
of an inner shell. Their energy is part of the local deposit.
