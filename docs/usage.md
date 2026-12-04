# Use in your own application

The library is an add-on to an existing Geant4 application: your geometry,
your primary generator and your physics list stay as they are.

## 1. Build and link

```cmake
find_package(Geant4 REQUIRED)
add_subdirectory(fastmc-geant4)          # or link an installed copy
target_link_libraries(myapp PRIVATE fastmc)
```

Geant4 11.0 or later. HDF5 is used for the output by default
(`-DFMC_WITH_HDF5=OFF` to build without, `-DFMC_WITH_ROOT=ON` to add ROOT files).

## 2. One line of C++

```cpp
#include "fastmc/FmcPhysics.hh"

auto* physicsList = new Shielding;            // your physics list
physicsList->RegisterPhysics(new FmcPhysics); // adds the /fastmc/ commands and the process
runManager->SetUserInitialization(physicsList);
```

`FmcPhysics` adds no particles and changes no physics. With
`/fastmc/enable false` the application runs exactly as before.

Use a physics list whose gamma processes are separate
(`/process/em/UseGeneralProcess false` before `/run/initialize`), with
low-energy electromagnetic physics (Livermore or `option4`).

## 3. The macro

```
/process/em/UseGeneralProcess false

/fastmc/enable true
/fastmc/active/addMaterial LXe             # volumes where a deposit is seen
/fastmc/fv/cylinder 57 134 0 0 0 cm        # fiducial volume: radius, height, centre
/fastmc/window 0 250 keV                   # summed deposit in the fiducial volume
/fastmc/nscatter 1 2 3                     # numbers of interactions to simulate
/fastmc/output/file events.h5

/run/initialize
/run/beamOn 1000000
```

## All commands

| Command | Default | Meaning |
| --- | --- | --- |
| `/fastmc/enable <bool>` | false | accelerated simulation on or off |
| `/fastmc/active/add <volume>` | | logical volume is active |
| `/fastmc/active/addPattern <pattern>` | | active volumes by name pattern (`*`, `?`) |
| `/fastmc/active/addMaterial <material>` | | all volumes of a material are active |
| `/fastmc/active/clear` | | remove the rules |
| `/fastmc/fv/cylinder r h x y z unit` | | fiducial volume: cylinder along z |
| `/fastmc/fv/box dx dy dz x y z unit` | | fiducial volume: box |
| `/fastmc/fv/volume <name>` | | fiducial volume: solid and placement of an existing volume |
| `/fastmc/window Emin Emax unit` | no window | recoil window on the summed deposit |
| `/fastmc/nscatter n [n ...]` | 1 | numbers of forced interactions |
| `/fastmc/passiveScatters <bool>` | true | kernel also after scatters in passive materials |
| `/fastmc/passiveSecondaries <bool>` | true | also for gammas made by secondaries there |
| `/fastmc/gamma/doppler <bool>` | false | shell binding and Doppler broadening |
| `/fastmc/gamma/rayleigh <bool>` | false | Rayleigh scattering followed on the photon path ([Rayleigh scattering](rayleigh.md)) |
| `/fastmc/gamma/rayleighCut tau` | 50 | no more Rayleigh scatters on a path once the optical depth of the other processes in active volumes passes tau; 0 = no cut |
| `/fastmc/neutron/minEnergy E unit` | 10 keV | no kernel call for neutrons below E ([Neutrons](neutrons.md)) |
| `/fastmc/neutron/secondaries <bool>` | true | particles of a forced neutron interaction followed by Geant4 |
| `/fastmc/neutron/forceElastic <bool>` | false | forced neutron interactions elastic, with weight |
| `/fastmc/followOut none\|neutron\|all` | neutron | particle after the last interaction followed by Geant4 |
| `/fastmc/companions true\|false\|auto` | auto | the other particles of the event veto or add sites ([Companions](companions.md)). auto: on for events whose primary particles include a neutron |
| `/fastmc/companionWindow t unit` | 1 ms | time window for companions and followed particles |
| `/fastmc/vetoThreshold E unit [volume]` | 0 | energy outside the FV that vetoes, for all volumes or one (followed particles only) |
| `/fastmc/clusterSites <bool>` | false | sites of kernel events clustered as plain Geant4 deposits |
| `/fastmc/gamma/trackElectrons <bool>` | false | electrons above the threshold, and positrons, followed by Geant4 |
| `/fastmc/gamma/electronThreshold E unit` | 200 keV | |
| `/fastmc/windowMargin E unit` | 0 | extra sampling range above Emax with electron tracking |
| `/fastmc/roulette/use <bool>` | false | Russian roulette on kernel calls that can only give small weights ([kernel](kernel.md#russian-roulette)) |
| `/fastmc/roulette/threshold w` | 1e-12 | largest possible event weight (walker weight × p1) below which the roulette is played |
| `/fastmc/roulette/survival q` | 0.1 | probability to keep such a call; its events get the factor 1/q |
| `/fastmc/gamma/xsec geant4\|xcom` | geant4 | source of the attenuation coefficients |
| `/fastmc/gamma/comptonGrid accurate\|python` | accurate | angular grid of the Compton distribution |
| `/fastmc/gamma/scatteringFunction <bool>` | true | false: free Klein-Nishina (comparison only) |
| `/fastmc/gamma/dump <material> <file>` | | write attenuation coefficients to CSV |
| `/fastmc/physics/sample neutron <process> <material> <E> <unit> <n> <file> [seed]` | seed 20261130 | final states of a Geant4 neutron process (`hadElastic`, `neutronInelastic`, `nCapture`, ...) in a material of the geometry, to CSV; done at the start of the next run with the kernel or the analog scorer on; own random engine (the run is not touched). Columns: `Z,A,recoil_keV,cos_theta,neutron_MeV,n_gamma,gamma_sum_MeV,gamma_MeV,others_MeV` |
| `/fastmc/output/file <name>` | fastmc_events.h5 | `.h5`, `.root`, or other for CSV |
| `/fastmc/output/format hdf5\|root\|csv` | from the extension | |
| `/fastmc/analog/enable <bool>` | false | plain Geant4 reference mode (kernel off) |
| `/fastmc/analog/mode gamma\|deposits` | gamma | sites from gamma interactions, or real deposits clustered |
| `/fastmc/analog/clusterRadius r unit` | 3 mm | |

Python-faithful configuration (reproduces the Python FastMC code):
`/fastmc/gamma/xsec xcom`, `/fastmc/gamma/comptonGrid python`,
`/fastmc/passiveScatters false`.

## What to check in a new geometry

- The fiducial volume material must be a single element with a scattering
  function table (xenon at present).
- Run the plain Geant4 reference mode with a relaxed selection (larger
  fiducial volume, wider window) and compare with the kernel: see
  [Plain Geant4 reference and analysis](analysis.md).
- With material behind the active volumes (vessels, water, shield), use
  `/fastmc/followOut all` for gammas. With `neutron` (the default) a gamma
  that leaves the xenon after its last site, scatters back and deposits
  energy in an active volume outside the fiducial volume does not veto the
  event: in the XENONnT-size cryostat at 2.615 MeV the kernel rate is then
  1.36 times the standard Geant4 rate, and agrees with `all`
  ([Validation](validation.md)). Cost: about 20 % more CPU.
- Look at the variance of the variance of every result
  (`fmc.score(...)["vov"]`): above 0.1 the error is not reliable.

## Limits

- The library sets its own `G4VUserTrackInformation` on the tracks it
  follows. An application that sets its own track information on gammas,
  electrons or positrons will conflict with it.
- The plain Geant4 reference mode needs three calls from the actions of the
  application (see [Plain Geant4 reference and analysis](analysis.md)).
