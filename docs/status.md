# Development status

| Step | Content | Status |
| --- | --- | --- |
| 0 | Build system, example detector with preset `paper`, plain Geant4 run, technical spikes | done |
| 1 | Gamma physics: attenuation, scattering function, Compton sampling, recoil window | done |
| 2 | Ray tracer through the geometry, volume classes, fiducial volume | done |
| 3 | Kernel for gammas, single scatter, direct term | done |
| 4 | Recoil window and multiple scatters | done |
| 5 | Plain Geant4 reference mode, uncertainties, kernel against plain Geant4 | done |
| 5o | Output file formats: HDF5, ROOT, CSV | done |
| 5a | Shell binding and Doppler broadening in the Compton sampler (switchable) | done |
| 5b | Web application, first version (Streamlit; replaced in step 5d) | done |
| 5d | Dashboard (Flask), program `fmc`, run document and summary file per run; local runs | done |
| 5e | Runs on the STBC cluster from the same dashboard: jobs per seed, merge, HTCondor, store over ssh | done; the production of the paper ran this way on STBC |
| 5c | Electrons and positrons of the forced interactions followed by Geant4 (switchable) | done |
| 6 | Scatters in passive materials | done |
| 7 | Neutrons | done; validated against plain Geant4 in the cryostat geometries ([Neutrons](neutrons.md), paper) |
| 8 | Importance splitting and combined mode | open |
| 9 | Large detector preset and an independent geometry | open |
| 10 | Multithreading checks, documentation, release | release 1.0.0 (2 December 2026); documentation online |

Each step is closed by an automated test.

## Tests

| Test | Step | What it checks |
| --- | --- | --- |
| `step0_paper_gamma_runs` | 0 | the example builds and runs 1000 gammas of 1 MeV in the paper geometry |
| `step1_compton` | 1 | Compton window probabilities, sampling and integrated cross-section against independent calculations |
| `step1_attenuation` | 1 | attenuation in liquid xenon, Geant4 against NIST XCOM |
| `step2_raytracer_paper`, `_layers`, `_asymmetric` | 2 | segments and fiducial volume intervals along rays, in the paper geometry, the layered detector and a geometry without symmetry |
| `step3_kernel_python` | 3 | kernel with one forced interaction against the original Python FastMC code: event numbers, deposit spectrum, position of the interaction |
| `step4_window` | 4 | window sampling against selection afterwards for 1, 2, 3 interactions and three windows; single and double scatters below 250 keV against the Python FastMC code |
| `step5_geant4` | 5 | kernel against plain Geant4 with matched physics; plain Geant4 reference mode; analysis module |
| `step5o_output` | 5o | same run written as CSV, HDF5 and ROOT gives identical tables; run information stored |
| `step5a_doppler` | 5a | deposit spectrum of single Compton scatters with shell binding and Doppler broadening against Geant4 Livermore; window sampling with the option on |
| `step5e_stbc` | 5e | run of M jobs equals M single runs; merge; c² against the spread over jobs; HTCondor and a store over ssh through stand-ins: lost job and resubmit, job limit, stop, fetch with checksums, version check, store not reachable, update; run management from the pages |
| `step5d_dashboard` | 5d | run from the dashboard equals the macro of `run.json` run by hand; copy of a run; unique run numbers; pages and routes, token; pages equal `fmc summary` and `fmc figure`; Compare from summary files equals Compare from event files; stores and their check; conversion of old run folders |
| `step5c_electrons` | 5c | kernel with electrons followed against plain Geant4 with real deposits at 2.6 MeV; identity with the option off |
| `step6_passive` | 6 | shielded geometry: kernel with passive scatters against plain Geant4; pure kernel lower; no double counting with thick PTFE |
| `step6g_guards` | F1 | guards against silent wrong results: window margin, general gamma process, two runs, fiducial solid in passive material, unsupported Rayleigh model |
| `step6s_start` | F2 | start rule: Co-60 as radioactive ion against its two gamma lines; primaries counted per decay |
| `step6c_companions` | F5, F6 | companions: Co-60 in the steel against plain Geant4 with real deposits; electrons from passive materials; veto threshold |
| `step9_framework` | F7, F8, F9 | analysis volume smaller than the sampling volume; preset cryostat with neutrons and gammas; source spectrum from a file |
| `step9p_physics_tables` | physics tables | cross-sections of Geant4 stored with every run: values against the kernel, all run modes, three formats |
| `step9s_size_presets` | presets of four target sizes | fiducial masses, gamma and neutron runs in every size, sources in inner and outer vessel, electron threshold and window margin in the form |
| `step7c_neutron_cryostat` | walker rule, companions | neutrons of 10 MeV in the preset cryostat against plain Geant4 with real deposits; kernel starts behind the xenon skin |
| `step7_neutron` | 7 (F3, F4) | neutrons: attenuation, matched and realistic comparison with plain Geant4 in a large fiducial volume, forced elastic scattering, follow-out in the shielded geometry |
| `step6r_rayleigh` | Rayleigh option | kernel with Rayleigh scattering against plain Geant4 with Rayleigh scattering: chord close to the surface, large fiducial volume, shielded geometry |
