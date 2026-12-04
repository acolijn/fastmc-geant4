# Validation

The accelerated simulation is checked against standard Geant4 in two ways: large
comparisons made for the paper, and automated tests that run with `ctest`.

## Comparisons with standard Geant4

Rates of the accelerated simulation relative to standard Geant4 with the same
selection; errors are statistical. α is the acceleration factor: the ratio of the
numbers of primaries the two simulations need for the same relative error
([Plain Geant4 reference and analysis](analysis.md)).

### The weights: identical physics

Bare liquid xenon cylinder (radius 65 cm, height 150 cm), fiducial volume 8 cm inside
the surface, photons from the surface, summed deposit 0 to 250 keV. Both sides use the
Geant4 standard electromagnetic models without Rayleigh scattering, and the kernel
uses free Compton kinematics; a site is an interaction of the photon. Standard: 2 to
4×10⁹ primaries; accelerated: 10⁸.

| | 1 site | 2 sites | 3 sites |
| --- | --- | --- | --- |
| 1 MeV, accelerated / standard | 0.999 ± 0.005 | 0.998 ± 0.014 | 1.05 ± 0.04 |
| 1 MeV, α | 740 | 4 300 | 28 000 |
| 1.5 MeV, accelerated / standard | 1.003 ± 0.003 | 0.982 ± 0.010 | 1.01 ± 0.04 |
| 1.5 MeV, α | 670 | 7 000 | 79 000 |

### Physics options

Same cylinder at 1.5 MeV, standard Geant4 with the Livermore models and all particles
followed, energy deposits closer than 3 mm merged into one site on both sides.

| kernel | 1 site | 2 sites | 3 sites |
| --- | --- | --- | --- |
| Klein-Nishina × S(x), local deposits (method of the first paper) | 0.996 ± 0.004 | 0.950 ± 0.013 | 0.91 ± 0.05 |
| + shell binding and Doppler broadening (`/fastmc/gamma/doppler`) | 1.001 ± 0.004 | 0.965 ± 0.013 | 0.94 ± 0.05 |
| + electrons above 10 keV followed (`/fastmc/gamma/trackElectrons`) | 0.997 ± 0.004 | 0.977 ± 0.014 | 0.96 ± 0.06 |

For double-site events both options are needed. They cost a factor of about 2 in α.

### A detector with a cryostat

Target of the size of XENONnT (preset `size-xenonnt`, [Example geometries](geometries.md)):
5.8 t of xenon, 1 cm PTFE, 7 cm xenon skin, a double-walled titanium cryostat and
water. Fiducial volume of 4 t, 7.8 cm of xenon to every face of the target. Sources
uniform in the inner or outer vessel. The accelerated simulation has all physics
options, scatters in passive materials, companions and `/fastmc/followOut all`.

![Single-site spectrum, 1 MeV](img/validation_full_spectrum.png)

Single-site spectrum of 1 MeV gamma rays without energy window: whole target and
fiducial volume. Ratio of the single-site rates: 1.012 ± 0.005 (target), 0.989 ± 0.012
(fiducial volume).

**Gamma rays of 2.615 MeV**, summed deposit 0 to 250 keV (standard 4×10⁹, accelerated
2×10⁷ primaries):

| source | | 1 site | 2 sites |
| --- | --- | --- | --- |
| inner vessel | accelerated / standard | 1.023 ± 0.014 | 1.02 ± 0.06 |
| | without passive scatters / standard | 0.907 ± 0.013 | 0.70 ± 0.04 |
| | α | 1 600 | 6 400 |
| outer vessel | accelerated / standard | 1.000 ± 0.015 | 1.04 ± 0.07 |
| | without passive scatters / standard | 0.778 ± 0.012 | 0.58 ± 0.04 |
| | α | 1 800 | 6 900 |

![Positions of single-site events](img/validation_map_tl.png)

Positions of single-site events from the outer vessel: standard Geant4 (left,
mirrored) and accelerated (right).

**⁶⁰Co** as a radioactive ion, decayed by Geant4 (standard 2×10⁹, accelerated 2×10⁷
decays):

| source | | 1 site | 2 sites |
| --- | --- | --- | --- |
| inner vessel | accelerated / standard | 0.987 ± 0.030 | 0.99 ± 0.08 |
| outer vessel | accelerated / standard | 0.940 ± 0.029 | 0.97 ± 0.08 |
| inner vessel | without companions / standard | 2.35 ± 0.07 | 2.30 ± 0.19 |

![Co-60](img/validation_co60.png)

**Neutrons** from the inner vessel, nuclear recoils only, summed deposit 1 to 100 keV
(standard 2×10⁷, accelerated 2×10⁶ neutrons):

| energy | 1 site | 2 sites | 3 sites | α (1 site) |
| --- | --- | --- | --- | --- |
| 2 MeV | 0.974 ± 0.019 | 1.029 ± 0.022 | 0.945 ± 0.025 | 28 |
| 5 MeV | 1.006 ± 0.018 | 0.979 ± 0.023 | 1.02 ± 0.04 | 26 |
| 10 MeV | 1.012 ± 0.019 | 1.000 ± 0.023 | 0.930 ± 0.028 | 31 |
| 10 MeV, without companions | 1.253 ± 0.029 | 1.23 ± 0.04 | 1.23 ± 0.05 | |

![Neutrons](img/validation_neutrons.png)

### Computing time

α counts primaries. In the cryostat a primary of the accelerated simulation costs
more time than a standard one: 0.86 ms against 0.22 ms for 2.615 MeV gamma rays, 29 ms
against 4.3 ms for neutrons (with Doppler broadening of the neutron cross-sections),
because the kernel is called at every scatter of the walker. The gain in computing
time is α divided by that ratio: about 400 (single-site) and 1600 (double-site) for
gamma rays from the inner vessel, about 4 for neutrons, for the rate in the whole
fiducial volume. Deeper inside the fiducial volume the gain per event is much larger.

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
| `step10_roulette` | Russian roulette on kernel calls: off changes nothing, on keeps the rate (gammas and neutrons) |
| `step10r_rayleigh_cut` | optical-depth cut on the Rayleigh scatters of the kernel: same rates, far fewer scatters |
