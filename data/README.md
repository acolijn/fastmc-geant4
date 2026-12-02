# Data files

| File | Content | Source |
| --- | --- | --- |
| `xcom_Z54.txt` | photon cross-sections of xenon (coherent and incoherent scattering, photoabsorption, pair production, total attenuation), cm²/g, against energy in MeV | NIST XCOM: M.J. Berger et al., *XCOM: Photon Cross Sections Database*, NIST Standard Reference Database 8, https://www.nist.gov/pml/xcom-photon-cross-sections-database (U.S. government work) |
| `hubbell_Z54.txt` | atomic form factor F(x, Z) and incoherent scattering function S(x, Z) of xenon, x = sin(θ/2)/λ in 1/Å | J.H. Hubbell et al., *Atomic form factors, incoherent scattering functions, and photon scattering cross sections*, J. Phys. Chem. Ref. Data 4 (1975) 471 |

Both tables are the ones of the Python FastMC code of JCAP 03 (2021) 071. The library uses
them for the Compton sampling (S(x)) and, as an option, for the attenuation coefficients;
by default the attenuation comes from the Geant4 physics list.
