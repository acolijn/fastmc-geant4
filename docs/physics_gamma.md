# Gamma physics

Inside the fiducial volume the kernel uses the physics of the Python FastMC
code and of the paper: photoelectric absorption, and Compton scattering on
bound electrons. This page describes what is implemented (step 1) and how it
was checked.

## Compton scattering with the scattering function

The differential cross-section per atom is the Klein-Nishina cross-section
times the incoherent scattering function $S(x, Z)$ of Hubbell et al.
(J. Phys. Chem. Ref. Data 4 (1975) 471):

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
energy. The class has no Geant4 dependence and is read-only after construction.

### Angular grid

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

### Effect of the scattering function

Probability of a deposit below $T$ with $S(x)$, relative to free
Klein-Nishina, for xenon and gamma energies from 0.2 to 2.6 MeV:

| T < 1 keV | T < 5 keV | T < 10 keV | T < 50 keV |
| --- | --- | --- | --- |
| 0.51 to 0.54 | 0.73 to 0.76 | 0.81 to 0.84 | 0.93 to 0.97 |

Not included, as in the paper: Doppler broadening, the smearing of $T$ at a
fixed angle by the momentum of the bound electron.

## Attenuation

Class `FmcGammaPhysics` gives the attenuation coefficients per material, split
as in the Python code:

| Part | Processes |
| --- | --- |
| incoherent | Compton scattering |
| absorption | photoelectric effect plus pair production, both treated as full absorption |

Rayleigh (coherent) scattering is left out, as in the Python code.

| Source | Command | Definition |
| --- | --- | --- |
| Geant4 (default) | `/fastmc/gamma/xsec geant4` | `G4EmCalculator`, processes `phot`, `compt`, `conv` of the physics list in use, tabulated at 200 points per decade |
| XCOM | `/fastmc/gamma/xsec xcom` | NIST XCOM table with linear interpolation, as in the Python code; for materials of one element with a table (xenon) |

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

## Validation (step 1)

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

## Shell binding and Doppler broadening (study V3)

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

Reproduce with `studies/doppler/` (program `compton_models`, script `analyse.py`).

## Shell binding and Doppler broadening in the kernel (step 5a)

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

### With a recoil window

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

### Validation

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
are best, the agreement is 0.5 % or better in every window. The remaining
differences at that level come from the scattering function: Hubbell's table
here, the EPDL parametrisation in the Livermore model.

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
