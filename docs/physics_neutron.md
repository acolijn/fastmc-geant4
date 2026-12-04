# Neutron physics

For gammas the kernel has its own physics ([Gamma physics](physics_gamma.md)).
For neutrons it has none: cross-sections and final states are taken from the
Geant4 physics list of the application, so that the kernel and plain Geant4
use the same neutron physics by construction. This page describes that
physics, what matters of it for a liquid xenon detector, and what is left out.
How the kernel uses it is on the page [Neutrons](neutrons.md); the overview
of the chapter is on [Physics overview](physics_overview.md).

All curves and numbers on this page are Geant4 values (physics list
`Shielding`, high-precision neutron models with G4NDL below 20 MeV), read from
the `physics` group of a run output file, unless marked otherwise. Numbers
marked "measured" come from the tests of this repository. Script:
`docs/scripts/physics_figures.py`.

## Why neutrons are a background

A neutron scatters elastically on a xenon nucleus and gives a nuclear recoil
of a few keV to a few tens of keV, the same signal as a WIMP. The background
event is a neutron that makes **exactly one** such recoil in the fiducial
volume and nothing else that the detector sees: no second site, no energy in
the xenon outside the fiducial volume, no signal in a veto. Most neutrons do
make something else, so the background is the small remainder, and its
estimate needs the rate of single scatters and of the events that are
rejected.

## Sources

Neutrons in the detector materials come from two reactions on the uranium and
thorium chains:

- **Spontaneous fission of U-238.** The spectrum is close to a Watt spectrum,

    $$
    \frac{dN}{dE} \propto e^{-E/a}\,\sinh\sqrt{bE},
    $$

    with $a$ = 0.648 MeV and $b$ = 6.81 /MeV for U-238 (mean energy 1.69 MeV,
    computed from these parameters). About two neutrons per fission, emitted
    together with several gammas.

- **(α,n) reactions.** The alphas of the chains react with light nuclei of
    the material (F in PTFE, C, O, Al, B in glass). Yield and spectrum depend on
    the material, with energies up to about 10 MeV; they are computed with
    dedicated codes (SOURCES-4A, NeuCBOT) and given to fastmc as a spectrum file
    ([Sources](sources.md)).

Muon-induced neutrons have energies up to GeV and are outside the scope of
this page.

![Recoil limits and fission spectrum](img/physics_neutron_kinematics.png)

*Left: largest recoil energy for neutrons on various nuclei; grey band:
recoils of a dark matter search. Right: Watt spectrum of U-238 spontaneous
fission (formula above, not a Geant4 value).*

## Cross-sections

The macroscopic cross-section $\Sigma$ (1/cm) and the mean free path follow
from the cross-sections per atom as for gammas:

$$
\Sigma = \sum_{\text{isotopes } j} n_j\,\sigma_j(E),\qquad
\lambda = \frac{1}{\Sigma},\qquad
P_{\text{none}} = e^{-\int \Sigma\,dl}.
$$

The difference with gammas is that $\sigma_j$ depends on the isotope, not only
on the element, and that it has resonances.

![Neutron cross-sections of natural xenon](img/physics_neutron_xs_xe.png)

*Cross-sections per atom of natural xenon. Top: 1 meV to 20 MeV; dotted: the
1/v law through the thermal capture cross-section (24.9 b at 0.0253 eV). Bottom: 10 keV to 20 MeV.
The curve is drawn through the grid points (100 per decade): narrow
resonances are not fully resolved.*

Per atom of natural xenon (Geant4):

| Energy | elastic (b) | inelastic (b) | capture (b) | mean free path in LXe, 3.0 g/cm³ (cm) |
| --- | --- | --- | --- | --- |
| 0.0253 eV (thermal) | 4.7 | 0 | 24.9 | 2.5 |
| 1 keV | 7.0 | 0 | 1.4 | 8.7 |
| 100 keV | 5.5 | 0.20 | 0.12 | 12.5 |
| 1 MeV | 5.5 | 1.11 | 0.023 | 10.9 |
| 2 MeV | 4.4 | 1.74 | 0.016 | 11.8 |
| 5 MeV | 2.0 | 2.48 | 0.003 | 16.1 |
| 10 MeV | 2.4 | 2.26 | 0.0007 | 15.5 |
| 14 MeV | 2.7 | 2.14 | 0.0007 | 15.1 |

At the real density of 2.86 g/cm³ the mean free path is 5 % longer. Between
about 3.5 and 8 MeV inelastic scattering is more likely than elastic
scattering.

The regions of the curve:

- **Thermal and epithermal (below 1 eV).** Elastic scattering is nearly
    constant, close to the potential-scattering value $4\pi R^2$ with
    $R \approx 1.35\,A^{1/3}$ fm ≈ 6.9 fm, which gives 6.0 b. Capture follows
    the $1/v$ law: the probability of the neutron being near the nucleus is
    proportional to the time it spends there.

- **Resolved resonances (10 eV to about 20 keV).** The compound nucleus
    formed by the neutron has discrete levels. Near a level at $E_r$ the
    capture cross-section of one isotope has the Breit–Wigner form

    $$
    \sigma_{\gamma}(E) = \pi \bar\lambda^2\, g\, \frac{\Gamma_n \Gamma_\gamma}
    {(E - E_r)^2 + \Gamma^2/4},
    $$

    with $\bar\lambda$ the reduced wavelength of the neutron in the
    centre-of-mass frame, $g$ a spin factor, and $\Gamma_n$, $\Gamma_\gamma$,
    $\Gamma$ the neutron, gamma and total widths. The elastic cross-section has
    the same resonances, with interference against potential scattering.

- **Unresolved and continuum region (above about 20 keV).** Resonances overlap
    and the cross-sections become smooth. Inelastic scattering starts at the
    first excited level (39.6 keV in Xe-129, threshold $E_x(A+1)/A$ = 39.9 keV).

- **Above a few MeV** elastic scattering becomes strongly forward-peaked
    (diffraction on the nucleus) and inelastic scattering to many levels takes
    a large share.

Geant4 can include the thermal motion of the target nuclei (Doppler broadening
of the resonances at the temperature of the material, 165 K for liquid xenon in
the example geometry, $kT$ = 14 meV). It does so at every step, which makes
neutron tracking several times slower. Runs started from the web form or with
`fmc` leave it out by default (form setting "Doppler broadening of the Geant4
neutron cross-sections", off since release 1.1.0; the macro then has
`/process/had/particle_hp/neglect_Doppler_broadening true`). For fast neutrons
and recoils of 1 to 100 keV this changes no rate: runs D1 to D4 (2 and 10 MeV,
plain Geant4 and kernel) gave rate ratios off / on between 0.98 and 1.03, all
within 2.3 standard deviations, at 5 to 8 times less CPU time per primary.
Studies of slow neutrons (captures, activation) should turn it on. Neutron runs
made before the setting existed ran with it on, and their forms say so.

### Other materials

![Mean free path of neutrons](img/physics_neutron_mfp.png)

*Mean free path of neutrons in the materials of the example geometries.*

| Energy | liquid xenon | PTFE | titanium | stainless steel | water |
| --- | --- | --- | --- | --- | --- |
| thermal | 2.5 | 3.2 | 1.7 | 0.87 | 0.47 |
| 100 keV | 12.5 | 0.72 | 1.8 | 1.7 | 1.0 |
| 1 MeV | 10.9 | 4.2 | 6.2 | 4.3 | 1.8 |
| 2 MeV | 11.8 | 4.4 | 4.7 | 3.3 | 4.1 |
| 10 MeV | 15.5 | 8.1 | 6.5 | 3.8 | 9.4 |

(cm.) Water has a short path at all energies below a few MeV because of
hydrogen (20 b at 1 eV), the shortest at thermal energy and at 1 MeV. At a
resonance another material can be shorter (PTFE at 100 keV), and from about
2 MeV on steel is. Titanium, steel and PTFE show strong resonance
structure from 1 keV to 1 MeV.

## Elastic scattering and the recoil energy

**Kinematics.** Take a neutron of mass 1 and energy $E_n$ on a nucleus of mass
$A$ at rest (masses in neutron masses). In the centre-of-mass frame both
particles keep their speed and only turn, by the angle $\theta^*$. Back in the
lab frame the recoil energy of the nucleus and the energy of the neutron are

$$
E_R = E_n\,\frac{2A}{(1+A)^2}\,(1-\cos\theta^*),\qquad
E_n' = E_n\,\frac{A^2 + 2A\cos\theta^* + 1}{(1+A)^2},
$$

so that $E_R + E_n' = E_n$. The largest recoil, at $\theta^* = 180^\circ$, and
the smallest neutron energy after the scatter are

$$
E_R^{\max} = \frac{4A}{(1+A)^2}\,E_n,\qquad
E_n'^{\min} = \alpha E_n,\quad \alpha = \left(\frac{A-1}{A+1}\right)^2 .
$$

The scattering angle of the neutron in the lab follows from
$\tan\theta_{\text{lab}} = \sin\theta^* / (\cos\theta^* + 1/A)$; for xenon
$\theta_{\text{lab}} \approx \theta^*$.

**Recoil spectrum.** $E_R$ is linear in $\cos\theta^*$, so the recoil spectrum
has the shape of the angular distribution in the centre-of-mass frame. The
evaluated data give that distribution as a Legendre series,

$$
\frac{d\sigma}{d\Omega^*} = \frac{\sigma_{\text{el}}}{4\pi}
\sum_{l} (2l+1)\, a_l(E_n)\, P_l(\cos\theta^*),\qquad a_0 = 1,
$$

and therefore

$$
\frac{d\sigma}{dE_R} = \frac{\sigma_{\text{el}}}{E_R^{\max}}
\sum_l (2l+1)\, a_l(E_n)\, P_l\!\left(1 - \frac{2E_R}{E_R^{\max}}\right).
$$

Isotropic scattering ($a_l = 0$ for $l \geq 1$) gives a flat spectrum from 0
to $E_R^{\max}$ with mean $E_R^{\max}/2$. Xenon is never quite isotropic in
the range of interest: already at 100 keV the forward part ($a_1 > 0$) gives
$\langle\cos\theta_{\text{lab}}\rangle$ = 0.18, where isotropy in the
centre-of-mass frame would give $2/(3A)$ = 0.005. At MeV energies diffraction
on the nucleus ($a_1, a_2, \dots > 0$, with minima in the angular
distribution) pushes the recoils towards small energies.

**Moderation.** The mean logarithmic energy loss per collision (for isotropic
scattering in the centre-of-mass frame) is

$$
\xi = \left\langle \ln\frac{E_n}{E_n'} \right\rangle
= 1 + \frac{\alpha \ln\alpha}{1-\alpha} \approx \frac{2}{A + 2/3},
$$

and the number of collisions to go from $E_0$ to $E$ is $\ln(E_0/E)/\xi$.

| Nucleus | $E_R^{max}/E_n$ | $\xi$ | Collisions from 2 MeV to 10 keV |
| --- | --- | --- | --- |
| H | 1.00 | 1.00 | 5 |
| C | 0.28 | 0.158 | 34 |
| O | 0.22 | 0.120 | 44 |
| F | 0.19 | 0.102 | 52 |
| Ti | 0.080 | 0.041 | 130 |
| Fe | 0.069 | 0.035 | 150 |
| Xe | 0.030 | 0.015 | 350 |

Consequences:

- A 1 MeV neutron gives at most 30 keV to a xenon nucleus. The recoils of
  MeV neutrons fall in the range of a dark matter search without any
  selection. This is why the kernel does not bias the recoil energy.
- Xenon hardly slows a neutron down. A neutron crosses the detector, scatters
  a few times, and leaves with almost all its energy. It can come back after a
  scatter in the materials around the xenon (see "Neutrons that come back").
- Hydrogen stops neutrons: water and polyethylene moderate in a few
  collisions. PTFE (C and F) moderates poorly, steel and titanium hardly.
- Below a neutron energy of about 10 keV the largest xenon recoil is 0.3 keV,
  below any threshold. The kernel is therefore not called below
  `/fastmc/neutron/minEnergy` (10 keV by default). The neutron is still
  followed by Geant4, because its capture gives gammas.

**What Geant4 gives.** Final states sampled from the Geant4 processes with
`/fastmc/physics/sample` (100 000 elastic and 50 000 inelastic scatters per
energy; macro `docs/scripts/physics_samples.mac`):

![Sampled neutron final states](img/physics_neutron_recoils.png)

*Top left: xenon recoil spectra from elastic scattering, as a fraction of the
largest recoil; dotted: isotropic in the centre-of-mass frame. Top right:
direction of the outgoing neutron. Bottom left: energy of a 1 MeV neutron
after one elastic scatter in xenon (all in the last bin), titanium, PTFE and
water (flat part: hydrogen). Bottom right: summed energy of the gammas of an
inelastic scatter on xenon.*

Elastic scattering on xenon:

| $E_n$ (MeV) | $E_R^{\max}$ (keV) | mean $E_R$ (keV) | mean / max | $\langle\cos\theta_{\text{lab}}\rangle$ | $E_R$ < 1 keV | $E_R$ < 10 keV |
| --- | --- | --- | --- | --- | --- | --- |
| 0.1 | 3.0 | 1.25 | 0.42 | 0.18 | 0.45 | 1 |
| 0.5 | 15.0 | 4.66 | 0.31 | 0.39 | 0.18 | 0.87 |
| 1 | 30.0 | 8.45 | 0.28 | 0.44 | 0.12 | 0.71 |
| 2 | 60.0 | 13.5 | 0.22 | 0.56 | 0.10 | 0.63 |
| 5 | 150 | 24.5 | 0.16 | 0.68 | 0.12 | 0.62 |
| 10 | 300 | 25.5 | 0.085 | 0.84 | 0.11 | 0.64 |

The mean recoil saturates near 25 keV above 5 MeV: the forward peak narrows as
fast as $E_R^{\max}$ grows. Two thirds of all elastic recoils are below 10 keV
at every energy above 1 MeV, and about one in nine below 1 keV.

Mean logarithmic energy loss for 1 MeV neutrons in Geant4: xenon 0.0085,
titanium 0.037, PTFE 0.108, water 0.57. For xenon this is below the isotropic
value 0.015 of the table above, again because of the forward peak.

## Inelastic scattering

The nucleus is left in an excited state of energy $E_x$. The threshold is
$E_x (A+1)/A$; the neutron loses $E_x$ on top of the recoil, and the state
decays by gamma emission or internal conversion.

| Isotope | Abundance | Lowest levels |
| --- | --- | --- |
| Xe-129 | 26.4 % | 39.6 keV; 236.1 keV (isomer, half-life 8.9 d) |
| Xe-131 | 21.2 % | 80.2 keV; 163.9 keV (isomer, half-life 11.8 d) |
| Xe-128, 130, 132, 134, 136 | 1.9, 4.1, 26.9, 10.4, 8.9 % | first excited state at 443, 536, 668, 847, 1313 keV |

- The 39.6 keV and 80.2 keV states decay promptly and within millimetres: the
  event has a nuclear recoil plus 40 or 80 keV of electronic energy at one
  site. It is not a WIMP-like event, and it is a known calibration signal.
- The gammas of the higher levels travel centimetres and make a second site
  or a deposit outside the fiducial volume.
- The two isomers decay days later. In the simulation their decay is outside
  the time window of the event.
- Inelastic scatters in the materials around the xenon (Ti, Fe, F) also emit
  gammas, which can reach the xenon and veto the event. In the kernel this
  needs the companion option, on by default for events with a primary neutron
  (`/fastmc/companions auto`; measured: 15 to 20 % of the single-scatter
  rate at 10 MeV in the cryostat geometry).

Inelastic scattering on xenon in Geant4 (sampled, see the figure above):

| $E_n$ (MeV) | mean summed gamma energy (MeV) | mean number of gammas | mean neutron energy after (MeV) |
| --- | --- | --- | --- |
| 1 | 0.53 | 1.5 | 0.46 |
| 2 | 1.05 | 1.8 | 0.93 |
| 5 | 3.50 | 3.5 | 1.45 |
| 10 | 4.77 | 4.0 | 2.38 |

At 1 MeV 9 % of the inelastic scatters emit less than 100 keV of gammas (the
39.6 and 80.2 keV levels). In 0.4 % of the samples at 5 MeV neutron, recoil
and gammas together exceed the incoming energy by up to 3 MeV: the
high-precision models do not conserve energy in every event (see "Not
included, and limits").

In the kernel the gammas and electrons of an inelastic scatter are handed to
Geant4 as real particles. Their deposits become sites in the fiducial volume
or a veto outside it. Each site stores the total energy (`edep`) and the part
carried by nuclei (`edep_nr`), so that pure nuclear recoils can be selected.

## Capture

Thermal capture cross-section of natural xenon in Geant4: 24.9 b, dominated
by Xe-131 (about 85 b) and Xe-129 (about 21 b); Xe-124 is large (about 165 b)
but rare; Xe-136 is small (about 0.26 b) (isotope values typical, from
evaluated data). At MeV energies capture is a few tens of mb and less. A
neutron is therefore captured in xenon only after it has been slowed down
elsewhere, or it is captured in the materials around it: on hydrogen (one
gamma of 2.22 MeV), titanium, iron, or a loaded veto.

The capture releases the neutron separation energy of the new nucleus as a
gamma cascade: 9.3 MeV for capture on Xe-129, 8.9 MeV on Xe-131, 4.0 MeV on
Xe-136.

- The capture gammas are the signal of a neutron veto, and a background in
  the electronic-recoil range.
- Capture makes radioactive xenon isotopes: Xe-125, Xe-127, Xe-133, Xe-135,
  and Xe-137 (half-life 3.8 min, beta decay with 4.2 MeV), which is a
  background for the search for neutrinoless double beta decay of Xe-136.
  These decays are outside the time window of the event.

A capture ends the chain of forced interactions: it can only be the last
interaction of a kernel event.

Measured (test `step7_neutron`, events with exactly one interaction in a large
fiducial volume): elastic 0.726, inelastic 0.244, capture 0.030 (plain
Geant4; kernel 0.722, 0.252, 0.026), against cross-section shares at 1 MeV of
0.83, 0.17 and 0.003. Inelastic and capture are higher than their share because the
event ends there, or the gammas stay near, while after an elastic scatter the
neutron must still leave without a second interaction.

## Neutrons that come back

Because xenon takes so little energy, a neutron that leaves the xenon often
scatters in PTFE, the vessel or the water and returns. The straight-line
escape weight of the first paper ignores this. With the option follow-out
(default for neutrons) Geant4 follows the neutron from the point where it
leaves the xenon; a return gives a further site or a veto.

Measured (test `step7_neutron`, small sample, geometry `shielded`, 2 MeV neutrons
from the steel, one forced interaction): with the outgoing neutron followed,
the rate is 0.58 of that with the straight-line weight. About four neutrons in
ten come back.

## Comparison with gammas

| | Gammas, 1.3 MeV | Neutrons, 1 to 10 MeV |
| --- | --- | --- |
| Mean free path in LXe | 6.8 cm | 11 to 16 cm |
| Deposit per interaction | 0 to 1118 keV (Compton), all at once (photoabsorption) | 0 to 30–300 keV (elastic) |
| Fraction of low-energy deposits | small (0.6 % of scatters below 10 keV) | most recoils are in the search range |
| Energy after interaction | much less | almost all (elastic) |
| What the kernel saves | transport to a deep point and the rare low deposit | transport only |

So the gain of the kernel for neutrons comes only from the transport, which
is less extreme than for gammas, and multiple scatters are common. See
[Neutrons](neutrons.md) for how the kernel handles them.

## Where the data come from

- Physics list of the example application: `Shielding`. Below 20 MeV it uses
  the high-precision neutron package (`G4ParticleHP`) with the evaluated data
  library G4NDL, per isotope: cross-sections, angular distributions, and the
  energies of the outgoing particles.
- The kernel sums the macroscopic cross-sections of all hadronic processes of
  the neutron for the transport weights, chooses the process in proportion to
  its cross-section, and lets the real Geant4 process make the final state at
  the forced point. Nothing of the neutron physics is modelled in fastmc.
- With another physics list in the application, the kernel uses that list.
  Only `Shielding` has been tested.

## Not included, and limits

| Item | Effect |
| --- | --- |
| Quenching | the recoil is stored as energy, not as signal. The conversion to light and charge (Lindhard factor, NEST) belongs to the detector simulation |
| Thermal scattering on bound hydrogen ($S(\alpha,\beta)$, below about 4 eV) | not switched on in `Shielding`. Matters for the capture time and place in water and polyethylene, not for recoils in xenon |
| Energy conservation | the high-precision inelastic and capture models do not conserve energy in every single event (they sample each outgoing particle from its own distribution). The same holds for plain Geant4 |
| Delayed decays | isomers and activation products decay outside the time window of the event |
| Recoil energy not biased | events are spread over all recoil energies; the range is selected in the analysis |
| Temperature of the materials | the Doppler broadening uses the temperature given to the Geant4 material. The example geometry sets liquid xenon to 165 K; a material without a temperature gets the Geant4 default of 293 K |

## Open points

- Validation with large plain Geant4 samples on the cluster: more energies, a
  shielded geometry, an (α,n) spectrum.
- Capture gammas for veto studies: check the cascade model of the physics
  list (correlated gammas, total energy).
