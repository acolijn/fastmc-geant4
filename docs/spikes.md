# Technical spikes of step 0

Two questions had to be answered before the design could be trusted. Both were
tested with throw-away code in `spikes/` on Geant4 11.3.2. Both passed.

## Spike A: a second navigator during tracking

**Question.** The kernel needs the materials and path lengths along a straight
ray. Can a second `G4Navigator` be used for this from inside the stepping,
without disturbing the tracking of Geant4, also with several threads?

**Test.** 20000 gammas of 1 MeV in the paper geometry. After every step of a
gamma a ray was traced from the post-step point along the direction of flight,
with one navigator per thread. The path length in the LXe was compared with the
analytic chord through the cylinder. The run was repeated with the spike off,
and with 1 and 4 threads.

| Quantity | Result |
| --- | --- |
| Rays traced | 24005 |
| Largest difference to the analytic chord | 9.4e-8 micrometre |
| Rays off by more than 1 micrometre | 0 |
| Time per ray | 0.12 microseconds |
| Summed deposit in the LXe, spike off / on, 1 thread | 8751671.51408 keV / 8751671.51408 keV |
| Summed deposit in the LXe, spike off / on, 4 threads | 8751671.51408 keV / 8751671.51408 keV |

**Verdict.** Pass. The tracking result is identical to the last digit with the
spike on and off, so the second navigator does not disturb Geant4. It works with
several threads and its cost is negligible.

## Spike B: neutron final states outside tracking

**Question.** The kernel forces a neutron interaction at a chosen point. Can the
final state be sampled by the real Geant4 hadronic process, by calling
`G4HadronicProcess::PostStepDoIt` on a scratch track placed in the LXe?

**Test.** Scratch track at the centre of the LXe, `Shielding` physics list
(neutron high-precision data). The cross-section store is primed with
`ComputeCrossSection` before each call, as `GetMeanFreePath` does in normal
tracking.

| Process, energy | Calls | Primary | Secondaries per call | Mean / max recoil | Energy balance | Time per call |
| --- | --- | --- | --- | --- | --- | --- |
| `hadElastic`, 1 MeV | 100000 | alive | 1 (recoil nucleus) | 8.5 / 31.9 keV | within 0.008 keV | 1.5 microseconds |
| `hadElastic`, 5 MeV | 100000 | alive | 1 | 24.5 / 155 keV | within 0.04 keV | 2.7 microseconds |
| `neutronInelastic`, 1 MeV | 20000 | killed | 3.5 (neutron, recoil, 1.5 gammas) | 11.3 / 30.2 keV | within 0.4 keV | 25 microseconds |
| `neutronInelastic`, 5 MeV | 20000 | killed | 5.5 (neutron, recoil, 3.5 gammas) | 48 / 150 keV | up to 3.2 MeV off | 32 microseconds |

Further observations:

- The maximum elastic recoil agrees with the kinematic limit 4A/(1+A)^2 E
  (30.0 keV at 1 MeV for A = 131.3; up to 31.7 keV for the lightest isotope).
- The recoil nuclei are the xenon isotopes, in proportion to abundance times
  cross-section. No inelastic scattering on Xe-136 at 1 MeV, as expected from
  its first excited state at 1.3 MeV.
- A second series of 100000 elastic calls gave the same distributions within
  statistics.
- The macroscopic cross-sections are 0.076 /cm (elastic) and 0.015 /cm
  (inelastic) at 1 MeV: a mean free path of about 11 cm in total.

**Verdict.** Pass. Two points for the implementation:

1. For inelastic scattering the outgoing neutron is a secondary and the primary
   is killed. The kernel must pick the neutron from the secondaries.
2. The high-precision inelastic model does not conserve energy event by event
   (gammas are sampled independently). This is a property of the Geant4 model
   and also holds for plain Geant4.

Side effect to respect: `PostStepDoIt` resets the interaction length that the
process sampled for the real track. This is statistically harmless, because the
exponential law has no memory, but the kernel is called only after the real
process has finished its step.
