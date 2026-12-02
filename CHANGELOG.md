# Changelog

## 1.0.0 (2026-12-02)

First public release, the version of the paper *Accelerated Monte Carlo simulation of gamma and
neutron backgrounds in liquid xenon detectors with Geant4* (A.P. Colijn).

- Transport kernel for gammas: forced transport to the fiducial volume, interaction, recoil
  window on the total deposit and escape, with the weights p1 to p4 of JCAP 03 (2021) 071 stored
  separately; Compton sampling with Klein-Nishina times the incoherent scattering function,
  optional shell binding and Doppler broadening, optional Rayleigh scattering.
- Scatters in passive materials: plain Geant4 walker, kernel started at emission and after every
  passive scatter; walker stopped when it interacts in an active volume.
- Neutrons: forced transport and interaction with Geant4 cross-sections and final states;
  recoil energy not biased. Companion particles and veto.
- Any Geant4 geometry: fiducial, active and passive volumes classed by name in a macro.
- Plain Geant4 reference mode, output as HDF5, ROOT or CSV with Geant4 cross-section tables,
  analysis module.
- Example detector application with presets (paper, cryostat, shielded, LZ, XENONnT, XLZD sizes).
- Run store and dashboard (program `fmc`), local and on an HTCondor cluster.
- Documentation (MkDocs) with a physics chapter, a tutorial (three runs of the example
  detector and an analysis script, `examples/analysis/tutorial.py`) and a validation page;
  CI for docs, Python tests and a Geant4 build.

The simulations of the paper were made with tag `paper-v1` (9106c39). Since then the transport
and weights are unchanged; added are the command `/fastmc/physics/sample` (sampling of Geant4
neutron final states for the documentation), documentation, tests, CI and tools.
