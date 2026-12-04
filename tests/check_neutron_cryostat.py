#!/usr/bin/env python
"""Neutrons in the preset "cryostat" against plain Geant4 (found 29 November 2026).

10 MeV neutrons from the inner vessel; between the source and the target are a
xenon skin (active) and PTFE (passive). Plain Geant4 with real deposits against
the kernel with companions and clustered sites. Selection: nuclear recoils
only, summed deposit 1 to 100 keV, 1 to 3 sites. (Below 0.3 keV plain Geant4
has recoils of neutrons slower than /fastmc/neutron/minEnergy, 10 keV, for
which the kernel is not called: 6 % of the single-site events without a lower
limit.)

Two things are tested that the tests in bare xenon and in the preset
"shielded" do not see:

1. The walker is not stopped when it enters an active volume, only when it
   interacts there. A neutron that crosses the skin without an interaction and
   scatters in the PTFE behind it starts the kernel again. Direct check: the
   path table holds scatters in the PTFE. (Stopped at the skin, the kernel was
   20 % low.)
2. The gammas that a neutron makes by inelastic scattering in the passive
   materials veto the event in a real detector. The kernel needs
   /fastmc/companions true for this. (Without it the kernel is 15 to 20 % high
   at 10 MeV; printed, not tested.)
"""

import argparse
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "analysis"))
import fmc  # noqa: E402
import fmcrun  # noqa: E402

MAX_PULL = 3.0


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--exe", required=True)
    parser.add_argument("--data", required=True)
    parser.add_argument("--n-geant4", type=int, default=800000)
    parser.add_argument("--n-kernel", type=int, default=80000)
    parser.add_argument("--jobs", type=int, default=8)
    args = parser.parse_args()
    ok = True

    with tempfile.TemporaryDirectory() as directory:
        directory = Path(directory)
        base = dict(data=args.data, preset="presets/cryostat.mac",
                    source="presets/cryostat_source_innervessel.mac", active=("Target", "Skin"),
                    fv=("cylinder", 57.0, 134.0, 0.0, 0.0, 0.0), particle="neutron", energy_MeV=10.0,
                    window_keV=(0, 100))
        kernel = dict(mode="kernel", nscatter=(1, 2, 3), follow_out="neutron",
                      passive_secondaries=False, cluster_sites=True, **base)
        jobs = []
        for i in range(args.jobs):
            jobs.append((directory / f"geant4_{i}.h5",
                         dict(mode="analog-deposits", n=args.n_geant4 // args.jobs, seed=120 + i, **base)))
            jobs.append((directory / f"on_{i}.h5",
                         dict(n=args.n_kernel // args.jobs, seed=140 + i, **kernel)))  # default: auto
        jobs.append((directory / "off.h5",
                     dict(n=args.n_kernel // args.jobs, seed=160, companions=False, **kernel)))
        with ThreadPoolExecutor(args.jobs) as pool:
            list(pool.map(lambda job: fmcrun.run(args.exe, job[0], **job[1]), jobs))
        geant4 = fmc.load(sorted(directory.glob("geant4_*.h5")))
        on = fmc.load(sorted(directory.glob("on_*.h5")))
        off = fmc.load(directory / "off.h5")
        path = fmc.read_tables(directory / "on_0.h5")[2]

    def select(run, sites, neutron):
        mask = run.select(nsites=sites, edep=(1.0, 100.0), extra=run.events.nsites_er.values == 0)
        return mask & (run.events.particle.values == "neutron") if neutron else mask

    print(f"plain Geant4 {geant4.primaries} primaries, kernel {on.primaries} primaries\n")
    print("| sites | plain Geant4 | kernel, companions on | ratio | difference / error |")
    print("| --- | --- | --- | --- | --- |")
    for sites in (1, 2, 3, [1, 2, 3]):
        g = fmc.score(geant4, select(geant4, sites, False))
        a = fmc.score(on, select(on, sites, True))
        ratio = a["rate"] / g["rate"]
        error = ratio * np.hypot(a["error"] / a["rate"], g["error"] / g["rate"])
        pull = fmc.compare(a, g)
        label = "1 to 3" if isinstance(sites, list) else sites
        print(f"| {label} | {g['rate']:.3e} ± {g['error']:.1e} ({g['events']}) | "
              f"{a['rate']:.3e} ± {a['error']:.1e} | {ratio:.3f} ± {error:.3f} | {pull:+.2f} |")
    passed = abs(pull) < MAX_PULL and abs(ratio - 1.0) < 0.15
    print(f"\n{'pass' if passed else 'FAIL'}  1 to 3 sites: kernel with companions = plain Geant4 "
          f"({ratio:.3f} ± {error:.3f})")
    ok &= passed

    b = fmc.score(off, select(off, [1, 2, 3], True))
    print(f"for information, companions off (small sample): {b['rate']:.3e} ± {b['error']:.1e}, "
          f"{b['rate'] / g['rate']:.2f} of plain Geant4")

    ptfe = int((path.volume == "PTFE").sum()) if len(path) else 0
    passed = ptfe > 0
    print(f"{'pass' if passed else 'FAIL'}  kernel starts after scatters in the PTFE behind the "
          f"xenon skin: {ptfe} in the path table of one job; volumes "
          f"{sorted(path.volume.unique()) if len(path) else []}")
    ok &= passed

    print("\nPASS" if ok else "\nFAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
