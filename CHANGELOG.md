# Changelog

## Unreleased

- Neutron runs from the web form and `fmc` leave out Doppler broadening of the Geant4 neutron
  cross-sections by default (`hp_doppler` off: `/process/had/particle_hp/neglect_Doppler_broadening
  true`), 5 to 8 times less CPU time per primary with the same recoil rates 1-100 keV (2 and 10 MeV
  neutrons from the inner vessel of the XENONnT-size preset, plain Geant4 and kernel).
  The command is written for neutron runs only. Forms of runs made before the setting existed read
  as on, as they ran. The library itself still follows the Geant4 default.
- Builds again with Geant4 11.0: the S(x) loader uses `G4FindDataDir` from 11.1 on and
  `$G4LEDATA` before (only 11.3.2 is tested).
- Dashboard weight histograms also show the factors `pm` and `p_roulette`, so every factor of the
  weight can be checked on its own. `fmc.read_tables` reads the run counters `incomplete_rays` and
  `roulette_skipped` of ROOT files.
- Texts of the web form and the example say "target" instead of "LXe"; warning codes are unique
  (`fastmc005`, `fastmc093` new); comments brought up to date.
- Follow-out (`/fastmc/followOut neutron|all`): the second and later interactions are forced
  only up to the first segment on their line that is not active, where the follow-out hands
  the particle to Geant4. Before, they were forced along the whole line, and a history in which
  the particle crosses passive material and interacts in the fiducial volume again (through the
  PTFE wall into the skin) was counted by the kernel and again by the followed particle. Affects
  only fiducial volumes that a line can leave through passive material and enter again; in the
  cryostat preset with a fiducial volume reaching into the skin the two-site rate was 9 % too
  high. Test `step6f_followout`.
- Argon target in the example detector: `/detector/targetElement Ar` (liquid argon, 1.396 g/cm3, in
  target and skin); `fmcrun` setting `target_element`, web form "Target liquid". Test
  `step6a_argon` (kernel runs for gammas and neutrons, kernel against plain Geant4 in argon).
- The incoherent scattering function S(x) of the Compton sampling is read from the Geant4 data
  set G4EMLOW (`comp/ce-sf-<Z>.dat`, EPDL97) for every element of a one-element material in the
  geometry, instead of the xenon table `data/hubbell_Z54.txt` (removed; same values at its 45
  points). Kernel interactions are now possible in any one-element target, for example argon.
- Generic names in the example detector: target volume `Target` (was `LXe`), skin `Skin` (was
  `LXeSkin`), commands `/detector/targetRadius`, `targetHeight`, `targetDensity` (were `lxe...`).
  The old names still work, with a warning: volume aliases in the library
  (`FmcConfig::AddVolumeAlias`, used by `/fastmc/active/add`, `/fastmc/fv/volume` and
  `/fastmc/vetoThreshold`), the old commands in the example, and old volume names in the veto
  thresholds of dashboard forms. New output files carry the new volume names. Test `step6n_old_names`.
- Companions: a decay whose particles with kernel events of their own (for example both gamma
  rays of Co-60) leave sites in the fiducial volume was counted once per such particle. Each of
  these kernel events now gets the weight factor `pm` = 1/m, stored as a new column of the
  events table. Affects only events with sites of more than one particle; rates of releases up
  to 1.0.0 for such events are too high by that factor.
- Kernel Rayleigh scattering about 7.6 times faster (2.615 MeV gammas from the inner vessel of the
  XENONnT-size preset, all kernel options on): no more Rayleigh
  scatters on a path once the optical depth of the other processes in active volumes passes
  `/fastmc/gamma/rayleighCut` (default 50; changes a kernel call by at most exp(-50)), and the
  first ray of a start point is drawn once for all numbers of interactions. Path statistics per
  phase printed at the end of the run. Web form setting. Test `step10r_rayleigh_cut`.
- Russian roulette on kernel calls (option, off by default): `/fastmc/roulette/use`,
  `/fastmc/roulette/threshold`, `/fastmc/roulette/survival`; weight factor `p_roulette` and
  run counter `roulette_skipped` in the output; settings in the web form. Test `step10_roulette`.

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
neutron final states for the documentation), documentation, tests, CI and tools. Also since then:

- Settings of a batch site (`site.sh`, `condor.extra`) are read from a folder outside the
  checkout: `$FASTMC_SITE`, by default `<base>/site`. `install/install_stbc.sh` makes it from the
  examples in `cluster/`.
- The scripts of the paper's runs and figures moved to their own repository, `fastmc-paper`.
- Removed: `spikes/` and an old study; the Compton model program of the test `step5a_doppler`
  is in `tests/compton_models/`.
- CI: quick tests in parallel; documentation-only changes skip the build; the whole suite runs
  every night.
