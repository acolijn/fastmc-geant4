#!/usr/bin/env python
"""Test of the Russian roulette on kernel calls (/fastmc/roulette/...).

Kernel runs of a gamma source in the titanium inner vessel of the cryostat geometry, with and
without the roulette (different seeds):

 1. Off (default): the macro has no roulette command, every p_roulette is 1, no call is skipped.
 2. On: calls are skipped, and p_roulette is 1 or 1/q.
 3. On: an event with p_roulette = 1/q comes from a start point below the threshold, so its weight
    without the roulette factor is below the threshold too (p1 is an upper bound of the weight).
 4. On: the rate (sum of weights per primary) for one and for two interactions agrees with the run
    without roulette within 4 standard deviations.
 5. Neutrons: a short run with the roulette finishes, skips calls and has p_roulette 1 or 1/q.

The threshold in this test is far above the default, so that many calls take part in the roulette
and the rate comparison is sensitive to it.
"""

import argparse
import sys
import tempfile
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "webapp"), str(ROOT / "analysis")]
import backend  # noqa: E402
import fmc  # noqa: E402
import fmcrun  # noqa: E402

THRESHOLD = 1e-3
Q = 0.25


def rate(events, primaries, nscatter):
    """Sum of weights per primary and its standard error, events of one number of interactions."""
    chosen = events[events.nscatter == nscatter]
    per_primary = chosen.groupby("event").weight.sum().values
    totals = np.zeros(primaries)
    totals[: len(per_primary)] = per_primary
    return totals.mean(), totals.std(ddof=1) / np.sqrt(primaries)


def run(exe, directory, name, form):
    out = Path(directory) / f"{name}.h5"
    settings = backend.settings_of(backend.validate(form))
    fmcrun.run(exe, out, log=Path(directory) / f"{name}.log", **settings)
    loaded = fmc.load(out)
    return loaded.events, loaded.meta[0], fmcrun.macro(out, **settings)[0]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--exe", required=True)
    args = parser.parse_args()
    results = {}

    gamma = dict(preset="cryostat-innervessel", particle="gamma", energy_MeV=2.615, mode="kernel",
                 window=True, window_min=1.0, window_max=100.0, nscatter=[1, 2], n=3000)
    roulette = dict(roulette=True, roulette_threshold=THRESHOLD, roulette_survival=Q)
    with tempfile.TemporaryDirectory() as directory:
        off, off_meta, off_macro = run(args.exe, directory, "off", dict(gamma, seed=11))
        on, on_meta, on_macro = run(args.exe, directory, "on", {**gamma, **roulette, "seed": 12})

        results["off: no roulette command, p_roulette 1, nothing skipped"] = (
            "roulette" not in off_macro and bool((off.p_roulette == 1.0).all())
            and off_meta.get("roulette_skipped", 0) == 0)
        results["on: calls skipped"] = on_meta.get("roulette_skipped", 0) > 0
        values = on.p_roulette.values
        results["on: p_roulette is 1 or 1/q"] = bool(
            np.all(np.isclose(values, 1.0) | np.isclose(values, 1.0 / Q)))
        played = on[np.isclose(on.p_roulette, 1.0 / Q)]
        results["on: events of the roulette below the threshold"] = (
            len(played) > 0 and bool((played.weight / played.p_roulette < THRESHOLD).all()))
        for k in (1, 2):
            a, da = rate(off, off_meta["primaries"], k)
            b, db = rate(on, on_meta["primaries"], k)
            pull = (b - a) / np.hypot(da, db)
            print(f"nscatter {k}: off {a:.4g} +- {da:.2g}, on {b:.4g} +- {db:.2g}, pull {pull:+.2f}")
            results[f"on: rate of {k} interaction(s) agrees"] = a > 0 and abs(pull) < 4.0
        print(f"skipped calls: {on_meta.get('roulette_skipped', 0):.0f} of {on_meta['kernel_calls']:.0f}")

        neutron = dict(preset="cryostat-innervessel", particle="neutron", energy_MeV=2.0,
                       mode="kernel", window=False, nscatter=[1], n=100, seed=13)
        nev, nmeta, _ = run(args.exe, directory, "neutron", {**neutron, **roulette})
        values = nev.p_roulette.values
        results["neutron: runs, skips calls, p_roulette 1 or 1/q"] = (
            nmeta.get("roulette_skipped", 0) > 0
            and bool(np.all(np.isclose(values, 1.0) | np.isclose(values, 1.0 / Q))))

    for name, ok in results.items():
        print(f"{'PASS' if ok else 'FAIL'}  {name}")
    return 0 if all(results.values()) else 1


if __name__ == "__main__":
    sys.exit(main())
