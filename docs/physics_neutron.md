# Neutron physics

For gammas the kernel has its own physics ([Gamma physics](physics_gamma.md)).
For neutrons it has none: cross-sections and final states are taken from the
Geant4 physics list of the application, so that the kernel and plain Geant4
use the same neutron physics by construction. This page describes that
physics, what matters of it for a liquid xenon detector, and what is left out.
How the kernel uses it is on the page [Neutrons](neutrons.md).

Numbers marked "typical" are rounded values from evaluated nuclear data, given
for orientation. Numbers marked "measured" come from the tests of this
repository. A figure of the cross-sections as Geant4 gives them is still to be
made (see "Open points").

## Why neutrons are a background

A neutron scatters elastically on a xenon nucleus and gives a nuclear recoil
of a few keV to a few tens of keV, the same signal as a WIMP. The background
event is a neutron that makes **exactly one** such recoil in the fiducial
volume and nothing else that the detector sees: no second site, no energy in
the xenon outside the fiducial volume, no signal in a veto. Most neutrons do
make something else, so the background is the small remainder, and its
estimate needs the rate of single scatters and of the events that are
rejected.

Sources are (α,n) reactions and spontaneous fission of U-238 in the detector
materials, with energies up to about 10 MeV, and neutrons made by muons.

## Processes

| Process | What happens in xenon | Seen as |
| --- | --- | --- |
| Elastic scattering | the nucleus recoils, the neutron goes on with slightly less energy | nuclear recoil |
| Inelastic scattering | the nucleus is left in an excited state and emits gammas; a recoil as well | nuclear recoil plus electronic energy at or near the same place |
| Capture | the neutron is absorbed; a gamma cascade of several MeV in total | electronic energy, often far from the capture point |
| (n,2n), (n,p), (n,α) | thresholds of several MeV; small for the sources above | further neutrons or light ions |

Process fractions in liquid xenon at 1 MeV, typical: elastic about 0.75,
inelastic about 0.25, capture below 0.01. In the test of step 7 the events
with exactly one interaction in a large fiducial volume have the fractions
0.726, 0.244 and 0.030 (plain Geant4; kernel 0.722, 0.252, 0.026). Capture is
higher there than its share of the cross-section because a capture ends the
neutron, while after a scatter the neutron must still leave without a second
interaction.

## Elastic scattering and the recoil energy

For a nucleus of mass number $A$ and a scattering angle $\theta^*$ in the
centre-of-mass frame, the recoil energy is

$$
E_R = E_n\,\frac{2A}{(1+A)^2}\,(1-\cos\theta^*),
\qquad E_R^{max} = \frac{4A}{(1+A)^2}\,E_n .
$$

| Nucleus | $E_R^{max}/E_n$ | Mean logarithmic energy loss per collision $\xi$ | Collisions from 2 MeV to 10 keV |
| --- | --- | --- | --- |
| H | 1.00 | 1.00 | 5 |
| C | 0.28 | 0.158 | 34 |
| O | 0.22 | 0.120 | 44 |
| F | 0.19 | 0.102 | 52 |
| Ti | 0.080 | 0.041 | 130 |
| Fe | 0.069 | 0.035 | 150 |
| Xe | 0.030 | 0.015 | 350 |

($\xi \approx 2/(A + 2/3)$ for heavy nuclei; the number of collisions is
$\ln(E_0/E)/\xi$, for isotropic scattering in the centre-of-mass frame.)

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

At MeV energies elastic scattering on xenon is not isotropic: forward angles
dominate (diffraction on the nucleus), so small recoils are favoured and the
mean recoil is well below half the maximum. The angular distributions come
from the evaluated data, per isotope.

## Cross-section and mean free path

Measured with the kernel and with plain Geant4 (test `step7_neutron`, liquid
xenon of 3.0 g/cm³ as in the paper geometry):

| Neutron energy | Macroscopic cross-section | Mean free path | Per atom |
| --- | --- | --- | --- |
| 1 MeV | 0.0913 /cm | 11.0 cm | 6.6 b |
| 5 MeV | 0.0618 /cm | 16.2 cm | 4.5 b |

At the real density of 2.86 g/cm³ the mean free path is 5 % longer. For
comparison, a 1 MeV gamma has an attenuation length of about 6 cm in liquid
xenon and a 2.6 MeV gamma of about 9 cm.

Consequences for the method:

- The fiducial volume is only a few mean free paths from the wall. The
  transport weight $p_1$ is much less extreme than for gammas, and the gain of
  the kernel is expected to be smaller. It has not been measured yet.
- Several scatters in the detector are common. The ratio of single to multiple
  scatters is used in experiments to measure the neutron background, so the
  classes with 2 and 3 interactions matter as much as the single scatters.

In the keV to 100 keV range the cross-sections of the xenon isotopes have
many resonances. They change the path of slowed-down neutrons and the capture
rate, not the recoils of interest.

## Inelastic scattering

The nucleus is left in an excited state. The neutron loses the excitation
energy on top of the recoil, and the state decays by gamma emission or
internal conversion.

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

In the kernel the gammas and electrons of an inelastic scatter are handed to
Geant4 as real particles. Their deposits become sites in the fiducial volume
or a veto outside it. Each site stores the total energy (`edep`) and the part
carried by nuclei (`edep_nr`), so that pure nuclear recoils can be selected.

## Capture

Typical thermal capture cross-sections: natural xenon about 24 b, dominated
by Xe-131 (about 85 b) and Xe-129 (about 21 b); Xe-124 is large (about 165 b)
but rare; Xe-136 is small (about 0.26 b). At MeV energies capture is of the
order of millibarns. A neutron is therefore captured in xenon only after it
has been slowed down elsewhere, or it is captured in the materials around it:
on hydrogen (one gamma of 2.22 MeV), titanium, iron, or a loaded veto.

- The capture gammas, several MeV in total, are the signal of a neutron veto,
  and a background in the electronic-recoil range.
- Capture makes radioactive xenon isotopes: Xe-125, Xe-127, Xe-133, Xe-135,
  and Xe-137 (half-life 3.8 min, beta decay with 4.2 MeV), which is a
  background for the search for neutrinoless double beta decay of Xe-136.
  These decays are outside the time window of the event.

A capture ends the chain of forced interactions: it can only be the last
interaction of a kernel event.

## Neutrons that come back

Because xenon takes so little energy, a neutron that leaves the xenon often
scatters in PTFE, the vessel or the water and returns. The straight-line
escape weight of the first paper ignores this. With the option follow-out
(default for neutrons) Geant4 follows the neutron from the point where it
leaves the xenon; a return gives a further site or a veto.

Measured (test of step 7, small sample, geometry `shielded`, 2 MeV neutrons
from the steel, one forced interaction): with the outgoing neutron followed,
the rate is 0.58 of that with the straight-line weight. About four neutrons in
ten come back. There is no plain Geant4 reference for this number yet.

## Where the data come from

- Physics list of the example application: `Shielding`. Below 20 MeV it uses
  the high-precision neutron package (`G4ParticleHP`) with the evaluated data
  library G4NDL, per isotope: cross-sections, angular distributions, and the
  energies of the outgoing particles.
- The thermal motion of the target nuclei is included (Doppler broadening of
  the cross-sections, at the temperature of the material).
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

- Figure of the cross-sections (total, elastic, inelastic, capture) of natural
  xenon against energy, read from Geant4, to replace the typical numbers on
  this page.
- Validation with large plain Geant4 samples on the cluster: more energies, a
  shielded geometry, an (α,n) spectrum.
- The acceleration factor for neutrons.
- Capture gammas for veto studies: check the cascade model of the physics
  list (correlated gammas, total energy).
