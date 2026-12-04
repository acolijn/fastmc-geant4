#!/usr/bin/env python
"""Follow-out in a geometry where a line from the fiducial volume crosses passive material and
enters the fiducial volume again.

Cryostat preset (Target R = 65 cm, PTFE 1.5 cm to R = 66.5 cm, Skin 4 cm; Target and Skin active)
with a fiducial cylinder of R = 70 cm, h = 140 cm: it holds the outer part of the target, the PTFE
(passive) and most of the skin (active). A photon from a site in the target can cross the PTFE
without interaction and interact in the skin part of the fiducial volume.

That history must be counted once. With the follow-out of the photon (/fastmc/followOut all) the
kernel forces interaction 2..n only up to the first passive segment; beyond it Geant4 follows the
photon, and its interactions in the fiducial volume are added as sites. Before this was fixed the
kernel also forced them beyond the PTFE, and those histories were counted twice.

Kernel with follow-out against plain Geant4 with matched physics (standard electromagnetic
physics, no Rayleigh scattering, Klein-Nishina without S(x)), 1 MeV gammas from the inner vessel.
An event whose photon Geant4 followed has as sites its deposits clustered within 3 mm, so the
reference is plain Geant4 with deposits clustered the same way, and the kernel clusters its own
sites too. Checked: the rate of events with two sites on opposite sides of the PTFE (one in the
target, one in the skin), where the double count lands (before the fix 1.5 times too high),
agrees within 3.5 standard deviations. The rates of 1, 2 and 3 sites are printed for
information only: without electrons followed in the kernel its sites are not the deposits of
plain Geant4 (photoelectric and fluorescence deposits further than 3 mm apart).
"""

import argparse
import sys
import tempfile
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "analysis"))
import fmc  # noqa: E402
import fmcrun  # noqa: E402

MAX_PULL = 3.5
FV = ("cylinder", 70.0, 140.0, 0.0, 0.0, 0.0)
TARGET_R2, SKIN_R2 = 65.0**2, 66.5**2   # cm2: inner and outer radius of the PTFE


def row(name, a, b):
    pull = fmc.compare(a, b)
    ratio = a["rate"] / b["rate"]
    error = ratio * np.hypot(a["error"] / a["rate"], b["error"] / b["rate"])
    print(f"| {name} | {a['rate']:.4e} ± {a['error']:.1e} | {b['rate']:.4e} ± {b['error']:.1e} "
          f"| {ratio:.3f} ± {error:.3f} | {pull:+.2f} |")
    return pull


def across(run):
    """Events with two sites, one in the target and one in the skin."""
    events = run.events
    low = np.minimum(events.r2.values, events.r2_last.values)
    high = np.maximum(events.r2.values, events.r2_last.values)
    return run.select(nsites=2) & (low < TARGET_R2) & (high > SKIN_R2)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--exe", required=True)
    parser.add_argument("--data", required=True)
    parser.add_argument("--n-geant4", type=int, default=400000)
    parser.add_argument("--n-kernel", type=int, default=40000)
    args = parser.parse_args()
    common = dict(data=args.data, preset="presets/cryostat.mac",
                  source="presets/cryostat_source_innervessel.mac", active=("Target", "Skin"),
                  em="standard", rayleigh=False, fv=FV, energy_MeV=1.0)
    with tempfile.TemporaryDirectory() as directory:
        directory = Path(directory)
        fmcrun.run(args.exe, directory / "geant4.csv", mode="analog-deposits", n=args.n_geant4, seed=61,
                   **common)
        fmcrun.run(args.exe, directory / "kernel.csv", mode="kernel", scattering_function=False,
                   nscatter=(1, 2, 3), cluster_sites=True,
                   follow_out="all", n=args.n_kernel, seed=62, **common)
        geant4 = fmc.load(directory / "geant4.csv")
        kernel = fmc.load(directory / "kernel.csv")

    print("| selection | kernel, follow-out all | plain Geant4 | kernel / Geant4 | difference / error |")
    print("| --- | --- | --- | --- | --- |")
    pull = row("2 sites, target and skin", fmc.score(kernel, across(kernel)),
               fmc.score(geant4, across(geant4)))
    for k in (1, 2, 3):
        row(f"{k} site(s), all (information)", fmc.score(kernel, kernel.select(nsites=k)),
            fmc.score(geant4, geant4.select(nsites=k)))
    results = {"2 sites on opposite sides of the PTFE: kernel = plain Geant4": abs(pull) < MAX_PULL}
    print()
    for name, ok in results.items():
        print(f"{'PASS' if ok else 'FAIL'}  {name}")
    return 0 if all(results.values()) else 1


if __name__ == "__main__":
    sys.exit(main())
