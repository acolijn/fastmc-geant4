# Data files

| File | Content | Source |
| --- | --- | --- |
| `xcom_Z54.txt` | photon cross-sections of xenon (coherent and incoherent scattering, photoabsorption, pair production, total attenuation), cm²/g, against energy in MeV | NIST XCOM: M.J. Berger et al., *XCOM: Photon Cross Sections Database*, NIST Standard Reference Database 8, https://www.nist.gov/pml/xcom-photon-cross-sections-database (U.S. government work) |

This is the attenuation table of the Python FastMC code of JCAP 03 (2021) 071. The library uses
it only with the option `/fastmc/gamma/xsec xcom` (as in the Python code); by default the
attenuation comes from the Geant4 physics list.

The incoherent scattering function S(x) of the Compton sampling is read from the Geant4 data
set G4EMLOW (`$G4LEDATA/comp/ce-sf-<Z>.dat`, EPDL97), for every element. These are the values of
J.H. Hubbell et al., *Atomic form factors, incoherent scattering functions, and photon
scattering cross sections*, J. Phys. Chem. Ref. Data 4 (1975) 471, which the Python code read
from its own copy of the table for xenon.
