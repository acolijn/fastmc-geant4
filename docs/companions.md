# Companions, veto and the selection volume

The other particles of an event, the energy threshold of a veto, the volume
of the analysis and the merging of sites. Comparisons with standard Geant4 for
⁶⁰Co and for neutrons: [Validation](validation.md).

## The problem

The kernel treats the particles of an event one by one. A real event is seen
as a whole: if a decay sends out two gammas and one makes a single site in the
fiducial volume (FV), the event is a single-site event only if the other gamma
leaves nothing in the active volumes. The same holds for the electron that a
scatter in the PTFE sends into the target, for the beta of a decay inside the
target, and for the gammas that come with an (α,n) neutron.

## The option

```
/fastmc/companions auto            # true | false | auto (default)
/fastmc/companionWindow 1 ms       # default
```

`auto` (default): on for events
whose primary particles include a neutron, off otherwise. A neutron makes
gammas in the passive materials (inelastic scattering, capture) that veto its
own events; without the option the neutron rate is 15 to 25 % too high in a
cryostat geometry ([Neutrons](neutrons.md)). For gamma sources the default
stays off: a single gamma has no companion but the electrons of its own
scatters (0.7 % in the test below); set `true` for isotopes with more than one
gamma per decay. `auto` looks at the primary particles only: for a neutron
source written as an isotope or made by a generator of several particles, set
`true`.

With the option every particle of the event has two roles in the same event:

1. It starts the kernel as before (gammas and neutrons): weighted events.
2. It is followed by plain Geant4 all the way, also into the active volumes
   (without the option a walker is stopped at its first interaction in an
   active volume). What it deposits in an active volume is kept until the end
   of the event, with its time.

At the end of the event every kernel event of particle A gets the deposits of
the **other** particles that fall within the time window of it:

- a deposit in an active volume outside the FV vetoes the event;
- a deposit inside the FV is added to the event as a site (coincidence).

The veto is 0 or 1 from the real fate of the companions. The weight of the
kernel event is not changed, except in one case: when other particles that
start kernel events of their own leave sites in the FV, the event gets the
factor `pm` (below).

### Why this is unbiased

The particles of a decay move independently of each other. The probability of
"A makes these sites and B leaves nothing" is P(A makes the sites) ×
P(B leaves nothing). The kernel event of A carries the first factor as its
weight; the Geant4 fate of B is a fair sample of the second. A decay with two
gammas enters twice: events where the first gamma makes the sites, vetoed by
the fate of the second, and the other way round. These are different events;
they add.

**Sites of two particles in the FV (factor `pm`).** If both gammas of a decay
leave sites in the FV, the same configuration of sites is held twice: by the
kernel event of A, with the real sites of B added, and by the kernel event of
B, with the real sites of A added. Each has the expectation P(A sites) ×
P(B sites), so together they would count the decay twice. Each of them
therefore gets the factor `pm` = 1/m, where m is the number of particles with
kernel events of their own (this one included) that leave sites in the FV.
Sites of particles without kernel events (the beta of the decay, an electron
from a passive material) do not count in m: no other kernel event holds them.
`pm` is stored per event, as the other weight factors.

### No deposit is counted twice

The fate of a particle after a start point of the kernel is **replaced** by
its kernel event. So the Geant4 fate of that particle after that point must
not be applied to its own kernel event. The rule, kept per deposit:

- Every walker has a number. Its start points are counted: 0 at birth, k
  after its k-th scatter in a passive material.
- Every followed track carries its ancestry: the walkers it descends from,
  each with the number of start points that walker had when the line branched
  off. The walker itself, followed on, counts as branched off after its last
  start point.
- A deposit is a companion of the kernel event (walker w, start point k)
  unless its ancestry holds (w, b) with b > k.

Examples. The walker itself in the target: b is larger than every k, so it
never vetoes its own events. The Compton electron of the walker's scatter
number 2 in the PTFE, entering the target: b = 2. It vetoes the events started
after scatter 2, 3, ... (k ≥ 2): the gamma that goes on exists together with
that electron. It does not veto the events started at k = 0 and 1: in those
the gamma went to the FV instead of scattering there. A gamma of another
decay branch, or the beta: no entry for w, always a companion.

Particles handed to Geant4 by one kernel event (followed electrons, particles
of a neutron interaction, the outgoing neutron) belong to that event only, as
before; they are not companions of other events.

The same mechanism gives the veto by electrons that a scatter in a passive
material sends into the target.

### Time window

`/fastmc/companionWindow`: a deposit counts for an event only if it comes
within this time of the kernel call. It is needed because Geant4 puts a whole
decay chain into one event, with times of years between the decays. The same
window is applied to the deposits of the particles a kernel event hands to
Geant4 (a neutron captured long after its scatter does not veto).

Rates are per Geant4 event. For an isotope with a chain that is one chain.

## Veto threshold

```
/fastmc/vetoThreshold 0 keV          # all active volumes outside the FV; default 0
/fastmc/vetoThreshold 100 keV Skin     # one logical volume
```

An event is vetoed if the summed energy in an active volume outside the FV is
above the threshold of that volume. **Limit**: the threshold
acts on the deposits of particles that Geant4 follows (companions, followed
electrons, particles of neutron interactions, the outgoing neutron). The
particle of the kernel itself still may not interact outside the FV at all on
its way in and out: the weights p1 and p4 are the probabilities of no
interaction. A small scatter of that particle in the skin, below the
threshold, is therefore still counted as a veto, and the rate with a threshold
is too low by the share of such events. Plain Geant4 with a threshold
(`/fastmc/vetoThreshold` acts there too) is not comparable for this reason.
A full treatment needs event classes with scatters below threshold outside
the FV; they are not part of fastmc.

## Sampling volume and analysis volume

The kernel forces the interactions into the FV given by `/fastmc/fv/...`
(sampling volume). The analysis may select a smaller volume: keep the events
with all sites inside it. `fmc.inside_cylinder(run, radius, height)` does this
for a cylinder along the z axis, centred at the origin; for any other analysis
volume make the mask from the sites table yourself. This is unbiased: an event with all sites in the smaller volume has the right weight
for it, and the escape weight covers everything outside. It is needed when
the selection is made on a reconstructed position, because deposits just
outside the analysis volume then are in the file instead of being vetoed. The
price is statistics: the events with a site in the shell are lost.

Test (`step9_framework`, 1 MeV gammas, deposit 0 to 250 keV, 10⁵ primaries
each): sampled in R = 62 cm, h = 144 cm and selected in R = 57 cm, h = 134 cm,
against sampled directly in the smaller volume: ratio 0.98 ± 0.07 (one
interaction), 1.01 ± 0.08 (two). The price: c² is 5.5 times larger, so 5.5
times more primaries for the same error. The forced interactions go where the
attenuation is smallest, which is the outer shell that the selection throws
away. A margin of 5 cm is therefore far too large; the margin should be the
range that matters for the position (millimetres).

## Clustering of kernel sites

`/fastmc/clusterSites true` clusters the sites of every kernel event with
`/fastmc/analog/clusterRadius`, as the deposits of plain Geant4 are: two
forced interactions closer than the radius count as one site. Without it the
number of sites is the number of forced interactions, which moves a few
percent of the double scatters (those within 3 mm) into the wrong class when
compared with clustered deposits. Events with deposits from Geant4 are always
clustered.

## Test `step6c_companions`

Preset `shielded`, realistic physics (Livermore; plain Geant4 with real
deposits, clustered), FV R = 60 cm, h = 140 cm, summed deposit below 500 keV.
Kernel with `/fastmc/clusterSites true`, up to five interactions.

Co-60 as radioactive ion in the steel (10⁶ plain Geant4 decays, 6×10⁴ kernel
decays), kernel / plain Geant4:

| sites | companions on | companions off |
| --- | --- | --- |
| 1 | 1.05 ± 0.03 | 1.77 ± 0.05 |
| 2 | 0.99 ± 0.04 | 1.66 ± 0.05 |

Without the option the single-site rate of Co-60 is 77 % too high: the other
gamma of the decay vetoes four events in ten.

One gamma per event (1 MeV from the steel), same seed: rate with the option /
without = 0.993. The 0.7 % are the electrons that the scatters of the gamma in
the passive materials send into the xenon.

Veto threshold 100 keV for followed particles: single-site rate
2.18×10⁻³ → 2.20×10⁻³ per decay.

### Sites must be merged in the same way on both sides

Without `/fastmc/clusterSites` the single-site rate of the kernel in this test
is 19 % below standard Geant4 (0.81 ± 0.02), with and without companions, while
the double-site rate agrees. Gammas that reach the xenon with low energy after
scatters in the steel and the water scatter once and are absorbed within a
millimetre or two: standard Geant4 with merged deposits sees one site, the
kernel two forced interactions. With the kernel sites merged the difference is
gone. For a source at the surface of bare xenon the effect is about 1 % of the
single-site rate.
