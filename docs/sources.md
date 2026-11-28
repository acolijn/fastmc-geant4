# Sources and the start rule

## Which particles start the kernel

Since 28 November 2026 (item F2 of the build list):

- **Every gamma and every neutron of the event starts the kernel where it is
  born**, whatever made it: a primary, a gamma of a radioactive decay, of
  bremsstrahlung, of annihilation, of a neutron capture.
- Excepted, because they are already in kernel events:
    - the descendants of a walker. In a passive material they carry the
      history of the walker (they are walkers, with the scatters of their
      parent in the path table), or with `/fastmc/passiveSecondaries false`
      they are ignored. In an active volume they are always ignored.
    - the particles handed to Geant4 by the kernel (followed electrons,
      particles of neutron interactions, the outgoing particle of the
      follow-out).
- **Rates are per event**: the number of primaries in the output is the number
  of Geant4 events (decays), not the number of gammas.
- The particles of one event are treated as **independent**. The rate of an
  event class is the sum over the particles. A companion particle that would
  veto the event in a real detector is not yet taken into account (item F5):
  for a cascade such as Co-60 the single-site rate is an upper limit.

Before this date only a gamma without a parent started the kernel; an isotope
as primary particle gave no events.

To make this work the process of fastmc is attached to all particles. For
particles other than gammas, neutrons, electrons and positrons it only notes
the start of a new event.

## Isotope as source

```
/gps/particle ion
/gps/ion 27 60 0 0
/gps/ene/mono 0 keV
/process/had/rdm/thresholdForVeryLongDecayTime 1.0e+60 year    # after /run/initialize
```

The last line is needed from Geant4 11.2 on, which by default does not decay
nuclides with a mean life above one year. In the run helper: `ion=(27, 60)`.

## Energy spectrum from a file

A file with two columns, energy in MeV and intensity (points of the spectrum,
interpolated linearly), for example an (α,n) spectrum:

```
/gps/ene/type Arb
/gps/hist/type arb
/gps/hist/file spectrum.txt
/gps/hist/inter Lin
```

In the run helper: `spectrum="spectrum.txt"`. Checked in test `step9_framework`.

## Decay chains and time

Geant4 follows a whole chain in one event, with the real times between the
decays. Rates are per event, so per chain. With `/fastmc/companions true` only
what falls within `/fastmc/companionWindow` of a kernel event is seen with it
([Companions](companions.md)); without the option every particle is alone
anyway. Sources with several neutrons per event (spontaneous fission) work
through the start rule if the generator of the application makes them; there
is no fission generator in fastmc.

## Test `step6s_start`

Co-60 as an ion at rest in the steel of the preset `shielded` against the same
source written as its two gamma lines, one gamma per event. Expected: rate per
decay = (0.9985 + 0.9998) × rate per gamma of the two-line source.

| interactions in FV | ion source / expected (1.5×10⁵ decays) |
| --- | --- |
| 1 | 1.001 ± 0.014 |
| 2 | 1.001 ± 0.009 |
| 3 | 1.003 ± 0.008 |

Kernel calls per decay / per gamma: 1.996 (expected 1.998). The number of
primaries in the file equals the number of decays.

## Guards (item F1)

Seven small changes after a code review of `src/`; test `step6g_guards`.

| Situation | Behaviour now |
| --- | --- |
| electron tracking with `/fastmc/windowMargin` | an event without a followed particle is written only if its deposit is inside the window |
| general gamma process of Geant4 active | the run stops with a message (kernel and plain Geant4 gamma mode); before, the cross-sections fell back to model values without a warning |
| settings changed between two runs in one program | tables, fiducial volume, volume classes and kernel are rebuilt at the start of every run |
| fiducial volume from `/fastmc/fv/cylinder` or `box` in a multithreaded run | the solid is made once and shared |
| a ray on which the navigator does not reach the world boundary | no event; counted (`incomplete_rays` in the run information); the run stops above 1 % of the kernel calls |
| fiducial solid that reaches into a passive material | interactions are forced in active volumes only |
| Rayleigh option with a Rayleigh model without angular generator (Penelope) | the run stops and names the model |

Also: a material that is not in the geometry gets no cross-section table (the
Penelope models can read data for a new element only in the master thread).
