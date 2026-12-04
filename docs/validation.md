# Validation

The accelerated simulation is checked against standard Geant4 in two ways: large
comparisons made for the paper, and automated tests that run with `ctest`.

## Comparisons with standard Geant4

The results are in the paper, section "Validation" (A.P. Colijn, *Accelerated Monte
Carlo simulation of gamma and neutron backgrounds in liquid xenon detectors with
Geant4*, in preparation), and the computing time in its section "Performance".
They are not repeated here, so that there is one place for each number. In short:

- **Identical physics** (bare xenon cylinder, 1 and 1.5 MeV, standard electromagnetic
  models without Rayleigh scattering on both sides, free Compton kinematics in the
  kernel): the weights alone reproduce standard Geant4 for one to three sites.
- **Physics options** (same cylinder, Livermore models, all particles followed,
  deposits closer than 3 mm merged): shell binding and Doppler broadening
  (`/fastmc/gamma/doppler`) and electrons followed by Geant4
  (`/fastmc/gamma/trackElectrons`) are needed for double-site events.
- **A detector with a cryostat** (preset `size_xenonnt`, [Example
  geometries](geometries.md); sources in the inner or outer vessel; all physics
  options, scatters in passive materials, companions, `/fastmc/followOut all`):
  gamma rays of 1 and 2.615 MeV, ⁶⁰Co decayed by Geant4, and neutrons of 2, 5 and
  10 MeV. All single- and double-site ratios of accelerated to standard agree with
  one within 1 to 3 %, the statistical precision of the comparison. Without scatters
  in passive materials or without companions they do not.

![Single-site spectrum, 1 MeV](img/validation_full_spectrum.png)

Single-site spectrum of 1 MeV gamma rays from the inner vessel of the cryostat
geometry, without energy window: standard Geant4 and accelerated, whole target and
fiducial volume.

How to make such a comparison for your own geometry, and what α and the gain in
computing time mean: [Plain Geant4 reference and analysis](analysis.md).

## Automated tests

`ctest` in the build folder runs them; `ctest -L quick` runs the short ones, as GitHub
Actions does on every pull request.

| Test | What it checks |
| --- | --- |
| `python_unit` | Python code without Geant4 (pytest): rates and errors of `fmc.py` on events made by hand, the run form of the dashboard, helpers of the run store |
| `step0_paper_gamma_runs` | the example builds and runs 1000 gammas of 1 MeV in the bare cylinder |
| `step1_compton` | Compton window probabilities, sampling and integrated cross-section against independent calculations |
| `step1_attenuation` | attenuation in liquid xenon, Geant4 against NIST XCOM |
| `step2_raytracer_paper`, `_layers`, `_asymmetric` | segments and fiducial volume intervals along rays, also in a geometry without symmetry |
| `step3_kernel_python` | kernel with one forced interaction against the Python FastMC code of the first paper |
| `step4_window` | window sampling against selection afterwards; single and double scatters below 250 keV against the Python code |
| `step5_geant4` | kernel against standard Geant4 with the same physics; reference mode; analysis module |
| `step5o_output` | the same run written as CSV, HDF5 and ROOT gives identical tables |
| `step5a_doppler` | single Compton scatters with shell binding and Doppler broadening against Geant4 Livermore |
| `step5c_electrons` | electrons followed by Geant4 at 2.6 MeV against standard Geant4 with real deposits |
| `step5d_dashboard` | runs from the dashboard equal the macro run by hand; pages equal `fmc` output |
| `step5d_hp_doppler` | form setting `hp_doppler`: the macro gets the Geant4 command only when it is off, and Geant4 accepts it |
| `step5e_stbc` | runs split in jobs on a batch cluster, merge, resubmit, store over ssh (with stand-ins) |
| `step6_passive` | scatters in passive materials against standard Geant4; no double counting |
| `step6f_followout` | follow-out: a history that crosses the PTFE into the skin of the fiducial volume is counted once |
| `step6r_rayleigh` | kernel with Rayleigh scattering against standard Geant4 |
| `step6g_guards` | guards against silent wrong results |
| `step6n_old_names` | old names of the example detector (`LXe`, `LXeSkin`, `/detector/lxe...`) still work and give the same events as the new ones |
| `step6a_argon` | liquid argon target: gamma and neutron kernel runs, kernel against plain Geant4 with matched physics |
| `step6s_start` | ⁶⁰Co as a radioactive ion against its two gamma lines; primaries counted per decay |
| `step6c_companions` | companions: ⁶⁰Co in a steel vessel against standard Geant4; veto threshold |
| `step7_neutron` | neutron attenuation, interactions and follow-out against standard Geant4 |
| `step7c_neutron_cryostat` | neutrons of 10 MeV in the cryostat geometry against standard Geant4 |
| `step9_framework` | analysis volume smaller than sampling volume; cryostat preset; source spectrum from a file |
| `step9p_physics_tables` | Geant4 cross-sections stored with every run, in every output format |
| `step9q_physics_sample` | `/fastmc/physics/sample`: energy conservation and kinematics of Geant4 neutron final states; the run itself is not touched |
| `step9s_size_presets` | the four detector sizes: fiducial masses, gamma and neutron runs |
| `step10r_rayleigh_cut` | optical-depth cut on the Rayleigh scatters of the kernel: same rates, far fewer scatters |
