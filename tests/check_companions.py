#!/usr/bin/env python
"""Companions (items F5 and F6): the other particles of an event veto or add sites.

Preset "shielded", realistic physics (Livermore; plain Geant4 with real
deposits, clustered), fiducial volume R = 60 cm, h = 140 cm.

1. Co-60 as radioactive ion in the steel. Two gammas per decay: the event with
   a site from one gamma is vetoed if the other gamma leaves energy in the
   xenon. Kernel with /fastmc/companions true against plain Geant4, summed
   deposit below 500 keV, one and two sites. Without the option the kernel is
   far above plain Geant4.
2. A veto threshold (/fastmc/vetoThreshold) lets more events pass. It acts on
   the deposits of particles that Geant4 follows only; the particle of the
   kernel itself still may not interact outside the fiducial volume at all.
   A comparison with plain Geant4 with a threshold is therefore not made.
3. One gamma per event (1 MeV from the steel), same seed with and without the
   option: the only companions are the electrons that the scatters of the
   gamma in the passive materials send into the xenon. The rate goes down by
   the share of such events (item F6).
"""

import argparse
import sys
import tempfile
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "analysis"))
import fmc  # noqa: E402
import fmcrun  # noqa: E402

WINDOW = (0.0, 500.0)
MAX_PULL = 3.5


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--exe", required=True)
    parser.add_argument("--data", required=True)
    parser.add_argument("--n-geant4", type=int, default=1200000)
    parser.add_argument("--n-kernel", type=int, default=80000)
    args = parser.parse_args()
    ok = True

    def report(passed, text):
        nonlocal ok
        print(f"{'pass' if passed else 'FAIL'}  {text}")
        ok &= bool(passed)

    with tempfile.TemporaryDirectory() as directory:
        directory = Path(directory)
        common = dict(data=args.data, preset="presets/shielded.mac",
                      source="presets/shielded_source.mac", fv=("cylinder", 60.0, 140.0, 0.0, 0.0, 0.0),
                      window_keV=WINDOW)
        cobalt = dict(ion=(27, 60), **common)
        # Gammas of low energy scatter and are absorbed within millimetres: the
        # sites of the kernel are clustered as the deposits of plain Geant4 are.
        kernel = dict(mode="kernel", nscatter=(1, 2, 3, 4, 5), n=args.n_kernel, cluster_sites=True)
        fmcrun.run(args.exe, directory / "g4.h5", mode="analog-deposits", n=args.n_geant4, seed=91,
                   threads=4, **cobalt)
        fmcrun.run(args.exe, directory / "on.h5", seed=92, companions=True, **kernel, **cobalt)
        fmcrun.run(args.exe, directory / "off.h5", seed=92, **kernel, **cobalt)
        fmcrun.run(args.exe, directory / "on_t.h5", seed=94, companions=True,
                   veto_threshold_keV=100.0, **kernel, **cobalt)
        single = dict(energy_MeV=1.0, mode="kernel", nscatter=(1,), n=args.n_kernel, seed=95,
                      cluster_sites=True, **common)
        fmcrun.run(args.exe, directory / "single_on.h5", companions=True, **single)
        fmcrun.run(args.exe, directory / "single_off.h5", **single)
        runs = {name: fmc.load(directory / f"{name}.h5")
                for name in ("g4", "on", "off", "on_t", "single_on", "single_off")}

    def compare(geant4, kernel, title):
        print(f"\n### {title}\n")
        print("| sites | plain Geant4 | kernel | ratio | difference / error |")
        print("| --- | --- | --- | --- | --- |")
        result = []
        for k in (1, 2):
            g = fmc.score(geant4, geant4.select(nsites=k))
            a = fmc.score(kernel, kernel.select(nsites=k))
            ratio = a["rate"] / g["rate"]
            error = ratio * np.hypot(a["error"] / a["rate"], g["error"] / g["rate"])
            pull = fmc.compare(a, g)
            result.append((ratio, error, pull))
            print(f"| {k} | {g['rate']:.4e} ± {g['error']:.1e} | {a['rate']:.4e} ± {a['error']:.1e} | "
                  f"{ratio:.3f} ± {error:.3f} | {pull:+.2f} |")
        return result

    result = compare(runs["g4"], runs["on"], "Co-60 in the steel, deposit below 500 keV, companions on")
    report(all(abs(pull) < MAX_PULL and abs(ratio - 1.0) < 0.10 + 2.0 * error
               for ratio, error, pull in result),
           "kernel with companions agrees with plain Geant4")
    result = compare(runs["g4"], runs["off"], "the same, companions off (particles independent)")
    report(all(ratio > 1.15 and pull > 5.0 for ratio, _, pull in result),
           "without the option the kernel is far above plain Geant4 (the veto by the other gamma)")
    low, high = fmc.score(runs["on"], runs["on"].select(nsites=1)), fmc.score(
        runs["on_t"], runs["on_t"].select(nsites=1))
    report(high["rate"] > low["rate"],
           f"veto threshold 100 keV for followed particles: {low['rate']:.3e} -> {high['rate']:.3e} "
           f"(1 site)")

    # A decay whose two gamma rays both leave sites in the fiducial volume is held by the kernel
    # events of both; each counts 1/2 (factor pm). A photon made by the gamma in a passive material
    # (fluorescence, annihilation) is a particle with kernel events of its own as well.
    events = runs["on"].events
    shared = events[events.pm < 1.0]
    product = events.p1 * events.p2 * events.p3 * events.p4 * events.pm
    report(len(shared) > 0 and set(np.round(1.0 / shared.pm).astype(int)) <= {2, 3, 4},
           f"Co-60: {len(shared)} of {len(events)} kernel events hold sites of another particle with kernel "
           f"events in the fiducial volume and have pm = 1/m (values {sorted(set(np.round(1.0 / shared.pm).astype(int)))}; "
           f"share of the rate {shared.weight.sum() / events.weight.sum():.4f})")
    report(np.allclose(events.weight[events.npassive == 0], product[events.npassive == 0], rtol=1e-6),
           "weight = p1 p2 p3 p4 pm for events started at the emission point")

    on, off = fmc.score(runs["single_on"]), fmc.score(runs["single_off"])
    ratio = on["rate"] / off["rate"]
    report(0.85 < ratio <= 1.0 + 1e-9,
           f"one gamma per event, same seed: rate with companions / without = {ratio:.4f} "
           f"(electrons from the passive materials into the xenon, and returns of the gamma)")

    print("\nPASS" if ok else "\nFAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
