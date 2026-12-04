# Use in your own application

The library is an add-on to an existing Geant4 application: your geometry,
your primary generator and your physics list stay as they are.

## 1. Build and link

Put the checkout into the source tree of your application and include it with
`add_subdirectory`. There are no install rules, so an installed copy cannot be linked.

```cmake
find_package(Geant4 REQUIRED)
set(FASTMC_BUILD_EXAMPLES OFF CACHE BOOL "" FORCE)   # not the example application
set(FASTMC_BUILD_TESTS OFF CACHE BOOL "" FORCE)      # not the tests
add_subdirectory(fastmc-geant4)
target_link_libraries(myapp PRIVATE fastmc)
```

Geant4 11.0 or newer; tested with 11.3.2. HDF5 is used for the output by default
(`-DFMC_WITH_HDF5=OFF` to build without, `-DFMC_WITH_ROOT=ON` to add ROOT files;
[Installation](installation.md#build)).

## 2. The physics list

```cpp
#include "fastmc/FmcPhysics.hh"
#include "G4EmLivermorePhysics.hh"
#include "Shielding.hh"

auto* physicsList = new Shielding;                         // your modular physics list
physicsList->ReplacePhysics(new G4EmLivermorePhysics);     // low-energy EM physics
physicsList->RegisterPhysics(new FmcPhysics);              // last: /fastmc/ commands and the process
runManager->SetUserInitialization(physicsList);
```

This is what the example application does (`examples/detector/src/Application.cc`). The
physics list must be a modular one (`G4VModularPhysicsList`), and `FmcPhysics` is registered
after the other constructors. `FmcPhysics` adds no particles and changes no physics. With
`/fastmc/enable false` the application runs exactly as before.

Use a physics list whose gamma processes are separate
(`/process/em/UseGeneralProcess false` before `/run/initialize`), with
low-energy electromagnetic physics (Livermore or `option4`).

## 3. Classes of volumes

Every logical volume is active or passive ([Volumes and ray tracing](raytracer.md)):

- **active**: a deposit there is seen by the detector, for example all liquid xenon. Set by
  name of the logical volume (`/fastmc/active/add`), by a name pattern, or by material.
- **passive**: every volume that is not active. A gamma that scatters there is followed by
  plain Geant4, and the kernel starts again after the scatter.

The fiducial volume (FV) is not a volume of the geometry but a region of space. The kernel
forces interactions only on the parts of the FV that lie inside active volumes; put the FV
inside them. Deposits in active volumes outside the FV veto the event.

The FV can have any shape:

- `/fastmc/fv/cylinder` and `/fastmc/fv/box` for a cylinder along z or a box, anywhere;
- `/fastmc/fv/volume <name>` for any other solid: the FV takes the solid and placement of
  that volume, which must be placed exactly once. For example, place a daughter volume of
  the target material with the shape of the FV inside the target, and give its name.

The material of the active volumes where interactions are forced must be a single element:
the Compton sampling is built for every one-element material of the geometry.

## 4. The macro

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

## 5. The plain Geant4 reference mode

The reference mode (`/fastmc/analog/enable true`) writes an ordinary Geant4 run in the format
of the kernel. The library does not take over the actions of the application, so the
application calls the scorer from its own actions (the example does this in
`examples/detector/include/Actions.hh`):

```cpp
#include "fastmc/FmcAnalogScorer.hh"

FmcAnalogScorer scorer;                     // one per thread, for example in the event action
// BeginOfEventAction:  if (FmcAnalogScorer::IsActive()) scorer.BeginOfEvent();
// UserSteppingAction:  scorer.Step(step);
// EndOfEventAction:    scorer.EndOfEvent(event);
```

Call `Step` and `EndOfEvent` only in events where `IsActive()` was true at the start.
Details: [Plain Geant4 reference and analysis](analysis.md).

## Data

The incoherent scattering functions S(x) come from the Geant4 data set G4EMLOW (environment
variable `G4LEDATA`), the cross-sections from the physics list. The `data/` folder of the
checkout holds only the NIST XCOM table of xenon, used with `/fastmc/gamma/xsec xcom`; for
other elements that option has no table and the Geant4 values are used. The library finds
`data/` in the source tree it was built from; set `FASTMC_DATA` if that folder has moved.

## Units

Commands with a length, an energy or a time take a unit as last value. Without it:

| Quantity | Commands | Default unit |
| --- | --- | --- |
| length | `/fastmc/fv/cylinder`, `/fastmc/fv/box`, `/fastmc/analog/clusterRadius` | mm |
| energy | `/fastmc/window`, `/fastmc/gamma/electronThreshold`, `/fastmc/windowMargin`, `/fastmc/vetoThreshold` | keV |
| energy | `/fastmc/neutron/minEnergy` | MeV |
| time | `/fastmc/companionWindow` | ns |

`/fastmc/physics/sample` always needs its unit. Give the unit every time: the defaults differ.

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
| `/fastmc/followOut none|neutron|all` | neutron | particle after the last interaction followed by Geant4 |
| `/fastmc/companions true|false|auto` | auto | the other particles of the event veto or add sites ([Companions](companions.md)). auto: on for events whose primary particles include a neutron |
| `/fastmc/companionWindow t unit` | 1 ms | time window for companions and followed particles |
| `/fastmc/vetoThreshold E unit [volume]` | 0 | energy outside the FV that vetoes, for all volumes or one (followed particles only) |
| `/fastmc/clusterSites <bool>` | false | sites of kernel events clustered as plain Geant4 deposits |
| `/fastmc/gamma/trackElectrons <bool>` | false | electrons above the threshold, and positrons, followed by Geant4 |
| `/fastmc/gamma/electronThreshold E unit` | 200 keV | |
| `/fastmc/windowMargin E unit` | 0 | extra sampling range above Emax with electron tracking |
| `/fastmc/roulette/use <bool>` | false | Russian roulette on kernel calls that can only give small weights ([kernel](kernel.md#russian-roulette)) |
| `/fastmc/roulette/threshold w` | 1e-12 | largest possible event weight (walker weight × p1) below which the roulette is played |
| `/fastmc/roulette/survival q` | 0.1 | probability to keep such a call; its events get the factor 1/q |
| `/fastmc/gamma/xsec geant4|xcom` | geant4 | source of the attenuation coefficients |
| `/fastmc/gamma/comptonGrid accurate|python` | accurate | angular grid of the Compton distribution |
| `/fastmc/gamma/scatteringFunction <bool>` | true | false: free Klein-Nishina (comparison only) |
| `/fastmc/gamma/dump <material> <file>` | | write attenuation coefficients to CSV |
| `/fastmc/physics/sample neutron <process> <material> <E> <unit> <n> <file> [seed]` | seed 20261130 | final states of a Geant4 neutron process (`hadElastic`, `neutronInelastic`, `nCapture`, ...) in a material of the geometry, to CSV; done at the start of the next run with the kernel or the analog scorer on; own random engine (the run is not touched). Columns: `Z,A,recoil_keV,cos_theta,neutron_MeV,n_gamma,gamma_sum_MeV,gamma_MeV,others_MeV` |
| `/fastmc/output/file <name>` | fastmc_events.h5 | `.h5`, `.root`, or other for CSV |
| `/fastmc/output/format hdf5|root|csv` | from the extension | |
| `/fastmc/analog/enable <bool>` | false | plain Geant4 reference mode (kernel off) |
| `/fastmc/analog/mode gamma|deposits|neutron` | gamma | sites from the interactions of the primary gamma, real deposits clustered, or the interactions of the primary neutron ([Neutrons](neutrons.md)) |
| `/fastmc/analog/clusterRadius r unit` | 3 mm | |

Python-faithful configuration (reproduces the Python FastMC code):
`/fastmc/gamma/xsec xcom`, `/fastmc/gamma/comptonGrid python`,
`/fastmc/passiveScatters false`.

## What to check in a new geometry

- The material of the active volumes inside the FV must be a single element (xenon, argon,
  ...); the scattering function S(x) of that element is read from G4EMLOW.
- Run the plain Geant4 reference mode with a relaxed selection (larger
  fiducial volume, wider window) and compare with the kernel: see
  [Plain Geant4 reference and analysis](analysis.md).
- With material behind the active volumes (vessels, water, shield), use
  `/fastmc/followOut all` for gammas. With `neutron` (the default) a gamma
  that leaves the target after its last site, scatters back and deposits
  energy in an active volume outside the fiducial volume does not veto the
  event. In the XENONnT-size cryostat at 2.615 MeV this made the kernel rate
  1.36 times the standard Geant4 rate; with `all` the two agree
  ([Validation](validation.md) uses `all`). Cost: about 20 % more CPU.
- Look at the variance of the variance of every result
  (`fmc.score(...)["vov"]`): above 0.1 the error is not reliable.

## Limits

- The library sets its own `G4VUserTrackInformation` on the tracks it
  follows. An application that sets its own track information on gammas,
  electrons or positrons will conflict with it.
- The plain Geant4 reference mode needs three calls from the actions of the
  application (section 5 above).
