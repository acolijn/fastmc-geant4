# Physics overview

This chapter describes the physics of the two kinds of background that fastmc
simulates, gammas and neutrons, in a liquid xenon detector: which
interactions happen, with which cross-sections, and what follows from that
for the background and for the method.

| Page | Contents |
| --- | --- |
| [Gamma physics](physics_gamma.md) | attenuation, photoabsorption, Compton scattering with bound electrons, Rayleigh scattering, pair production; what fastmc computes itself and how it was checked |
| [Neutron physics](physics_neutron.md) | sources, cross-sections and resonances, elastic kinematics and recoil spectra, inelastic scattering, capture; taken from Geant4 |

## Where the backgrounds come from

| Source | Where | Gammas | Neutrons |
| --- | --- | --- | --- |
| U-238 chain | all materials | Bi-214 (609, 1120, 1765, 2204 keV), Pb-214 (295, 352 keV) | spontaneous fission; (α,n) |
| Th-232 chain | all materials | Tl-208 (583, 2615 keV), Ac-228 (911, 969 keV), Pb-212 (239 keV) | (α,n) |
| K-40 | glass, ceramics, PMTs | 1461 keV | none |
| Co-60 | steel, titanium (cosmogenic) | 1173 + 1333 keV in cascade | none |
| Muons | rock, shield | high-energy showers | GeV neutrons |

The background of a dark matter search is the small part of these particles
that makes a single low-energy deposit deep inside the xenon: for gammas a
Compton scatter at a small angle, for neutrons an elastic scatter on a xenon
nucleus. That part is rare, which is why plain Monte Carlo spends almost all
its time on particles that never contribute, and why the kernel forces the
rare steps and carries their probabilities as weights.

## Gammas and neutrons side by side

![Mean free path of gammas and neutrons in liquid xenon](img/physics_mfp_gamma_neutron.png)

*Mean free path in liquid xenon (3.0 g/cm³), Geant4. Gammas: all
electromagnetic processes. Neutrons: all hadronic processes.*

| | Gammas | Neutrons |
| --- | --- | --- |
| Interaction that gives the background | Compton scatter with a small deposit | elastic scatter on a nucleus |
| Recoil | electron (electronic recoil) | nucleus (nuclear recoil) |
| Mean free path in LXe at 1–2 MeV | 6 to 8 cm | 11 to 12 cm |
| Share of deposits in the search range | small: 0.6 % of the scatters of a 1.3 MeV gamma give less than 10 keV | most: a 1 MeV neutron gives at most 30 keV |
| Energy after the interaction | the gamma keeps $E - T$ | the neutron keeps 97 % or more |
| Where the physics in fastmc comes from | own implementation (Klein–Nishina × S(x), XCOM or Geant4 attenuation) | Geant4 physics list, nothing modelled in fastmc |
| What the kernel forces | transport to the FV, the interaction, the deposit window, the escape | transport to the FV, the interaction, the escape; the recoil energy is not biased |

## Notation

| Symbol | Meaning |
| --- | --- |
| $E$, $E'$ | energy of the incoming and outgoing gamma or neutron |
| $T$ | energy given to an electron (gamma deposit) |
| $E_R$ | recoil energy of a nucleus |
| $\theta$, $\theta^*$ | scattering angle in the lab and in the centre-of-mass frame |
| $\sigma$ | cross-section per atom (b = 10⁻²⁴ cm²) |
| $\mu$, $\Sigma$ | attenuation coefficient (gammas) and macroscopic cross-section (neutrons), 1/cm |
| $\lambda = 1/\mu$ | mean free path |
| $\tau = \int \mu\, dl$ | optical depth along a path |
| $k = E/m_ec^2$ | gamma energy in units of the electron mass |
| $A$ | mass number (neutron masses) |

Energies in keV or MeV, lengths in cm, densities in g/cm³. Unless stated,
liquid xenon has the density of the example geometries, 3.0 g/cm³ (as in the
first paper); the real density at 165 K is 2.86 g/cm³, which makes all
lengths 5 % longer.

## How the figures are made

All Geant4 curves of this chapter come from the cross-section tables that
every fastmc run stores in its output (group `physics`, see
[Output files](output.md)). Two short plain runs with the macros
`docs/scripts/physics_tables_cryostat.mac` and
`docs/scripts/physics_tables_shielded.mac` give the materials of the example
geometries; `docs/scripts/physics_figures.py` turns them into the figures and
prints the numbers quoted in the tables. The sampled neutron final states
come from `/fastmc/physics/sample` with `docs/scripts/physics_samples.mac`.

For the figures, the script takes the NIST XCOM table and the Hubbell coherent
form factor of xenon from the Python FastMC repository (`--xcom-dir`). The
incoherent scattering function $S(x)$ it reads from the Geant4 data set
G4EMLOW (`$G4LEDATA/comp/ce-sf-54.dat`), the same file the kernel reads. The
kernel itself needs no file of the Python repository: $S(x)$ comes from
G4EMLOW, and the XCOM table of the option `/fastmc/gamma/xsec xcom` is shipped
with fastmc in `data/xcom_Z54.txt`.

```
cd examples/detector
../../build/examples/detector/detector ../../docs/scripts/physics_tables_cryostat.mac
../../build/examples/detector/detector ../../docs/scripts/physics_tables_shielded.mac
../../build/examples/detector/detector ../../docs/scripts/physics_samples.mac
cd ../..
python docs/scripts/physics_figures.py \
    --cryostat examples/detector/physics_tables_cryostat.h5 \
    --shielded examples/detector/physics_tables_shielded.h5 \
    --xcom-dir ../FastMC/data/xenon_cross_section \
    --samples-dir examples/detector
```

The script finds G4EMLOW through `G4LEDATA` (set in the `fastmc` conda
environment), or with `--g4ledata <directory>`.
