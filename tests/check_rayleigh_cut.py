#!/usr/bin/env python
"""Test of the optical-depth cut on Rayleigh scatters of the kernel (/fastmc/gamma/rayleighCut).

Kernel runs with Rayleigh scattering on the photon path, gamma source in the titanium inner vessel
of the cryostat geometry:

 1. A cut that is never reached (1e9) gives the same events as no cut (0), same seed.
 2. The default cut (50) draws far fewer Rayleigh scatters per primary than no cut (from the path
    statistics in the log).
 3. The rate (sum of weights per primary) for one and for two interactions with the default cut
    agrees with no cut within 4 standard deviations (different seeds).
"""

import argparse
import re
import sys
import tempfile
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "webapp"), str(ROOT / "analysis")]
import backend  # noqa: E402
import fmc  # noqa: E402
import fmcrun  # noqa: E402


def rate(events, primaries, nscatter):
    """Sum of weights per primary and its standard error, events of one number of interactions."""
    per_primary = events[events.nscatter == nscatter].groupby("event").weight.sum().values
    totals = np.zeros(primaries)
    totals[: len(per_primary)] = per_primary
    return totals.mean(), totals.std(ddof=1) / np.sqrt(primaries)


def run(exe, directory, name, form):
    out = Path(directory) / f"{name}.h5"
    log = Path(directory) / f"{name}.log"
    fmcrun.run(exe, out, log=log, **backend.settings_of(backend.validate(form)))
    kinks = sum(int(k) for k in re.findall(r"fastmc: paths .*?, (\d+) kinks", log.read_text(errors="replace")))
    loaded = fmc.load(out)
    return loaded.events, loaded.primaries, kinks


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--exe", required=True)
    args = parser.parse_args()
    results = {}

    form = dict(preset="cryostat-innervessel", particle="gamma", energy_MeV=2.615, mode="kernel",
                kernel_rayleigh=True, window=True, window_min=0.0, window_max=250.0, nscatter=[1, 2],
                n=1500)
    with tempfile.TemporaryDirectory() as directory:
        none, n_none, kinks_none = run(args.exe, directory, "none", {**form, "kernel_rayleigh_cut": 0.0, "seed": 31})
        far, _, _ = run(args.exe, directory, "far", {**form, "kernel_rayleigh_cut": 1e9, "seed": 31})
        cut, n_cut, kinks_cut = run(args.exe, directory, "cut", {**form, "kernel_rayleigh_cut": 50.0, "seed": 32})

        columns = ["weight", "p1", "p2", "p3", "p4", "edep", "nsites", "nrayleigh"]
        results["cut never reached: same events as no cut"] = (
            len(none) == len(far) and all(np.array_equal(none[c].values, far[c].values) for c in columns))
        print(f"Rayleigh scatters per primary: no cut {kinks_none / n_none:.1f}, cut 50 {kinks_cut / n_cut:.1f}")
        results["cut 50: fewer Rayleigh scatters"] = kinks_cut < 0.5 * kinks_none
        for k in (1, 2):
            a, da = rate(none, n_none, k)
            b, db = rate(cut, n_cut, k)
            pull = (b - a) / np.hypot(da, db)
            print(f"nscatter {k}: no cut {a:.4g} +- {da:.2g}, cut 50 {b:.4g} +- {db:.2g}, pull {pull:+.2f}")
            results[f"cut 50: rate of {k} interaction(s) agrees"] = a > 0 and abs(pull) < 4.0

    for name, ok in results.items():
        print(f"{'PASS' if ok else 'FAIL'}  {name}")
    return 0 if all(results.values()) else 1


if __name__ == "__main__":
    sys.exit(main())
