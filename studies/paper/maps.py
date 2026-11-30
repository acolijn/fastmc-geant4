#!/usr/bin/env python
"""Per-bin sums of the per-primary scores of finished runs, for the acceleration factor per bin.

    python maps.py OUT.npz LABEL=NUMBER [LABEL=NUMBER ...] [--runs FOLDER]

Reads the event files of each run (one job file at a time) and, for the events with the given
number of sites and summed deposit in the window of the run, makes per bin
    s1 = sum over primaries of x,  s2 = sum over primaries of x^2,  n = number of primaries
with x the summed weight of one primary in that bin (so several events of one primary in one bin
are added before squaring, as for the rate). Bins:
    map_*    r^2 and z of the first site, 20 x 20 over the fiducial cylinder of the run
    depth_*  distance of the first site to the surface of the fiducial cylinder, 1 cm bins
Per run and selection (1 site, 2 sites) the arrays are stored as <LABEL>_<k>_<kind>_<s1|s2>.
Nothing is simulated: this only reads event files of runs in the run list.
The acceleration factor per bin is c^2(plain) / c^2(kernel), c^2 = n s2 / s1^2 - 1.
"""
import argparse
import glob
import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "analysis"))
import fmc  # noqa: E402

MAP_BINS = 20
DEPTH_STEP = 1.0   # cm


def per_bin(primary, index, weight, bins):
    """Sums over primaries of x and x^2 per bin, x = summed weight of a primary in a bin."""
    key = primary.astype(np.int64) * bins + index
    unique, inverse = np.unique(key, return_inverse=True)
    x = np.bincount(inverse, weights=weight)
    where = (unique % bins).astype(np.int64)
    return np.bincount(where, weights=x, minlength=bins), np.bincount(where, weights=x**2, minlength=bins)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("out")
    parser.add_argument("runs", nargs="+", help="LABEL=NUMBER")
    parser.add_argument("--folder", default="/data/xenon/acolijn/fastmc/runs")
    args = parser.parse_args()
    arrays, info = {}, {}
    for item in args.runs:
        label, number = item.split("=")
        folder = Path(args.folder) / number
        document = json.loads((folder / "run.json").read_text())
        form = document["settings"]["form"]
        radius, height = float(form["fv_radius"]), float(form["fv_height"])
        low, high = float(form["window_min"]), float(form["window_max"])
        r2_edges = np.linspace(0.0, radius**2, MAP_BINS + 1)
        z_edges = np.linspace(-height / 2, height / 2, MAP_BINS + 1)
        depth_edges = np.arange(0.0, min(radius, height / 2) + DEPTH_STEP, DEPTH_STEP)
        nmap, ndepth = MAP_BINS * MAP_BINS, len(depth_edges) - 1
        sums = {(k, kind, s): np.zeros(nmap if kind == "map" else ndepth)
                for k in (1, 2) for kind in ("map", "depth") for s in ("s1", "s2")}
        primaries = 0
        files = [folder / job["events"] for job in document["execution"]["jobs"] if job["state"] == "done"]
        for path in files:
            run = fmc.load([path])
            primaries += int(run.primaries)
            events = run.events
            for k in (1, 2):
                mask = run.select(nsites=k, edep=(low, high))
                e = events[mask]
                if not len(e):
                    continue
                r2, z = e.r2.values, e.z.values
                i = np.clip(np.searchsorted(r2_edges, r2, side="right") - 1, 0, MAP_BINS - 1)
                j = np.clip(np.searchsorted(z_edges, z, side="right") - 1, 0, MAP_BINS - 1)
                depth = np.minimum(radius - np.sqrt(r2), height / 2 - np.abs(z))
                d = np.clip(np.searchsorted(depth_edges, depth, side="right") - 1, 0, ndepth - 1)
                weight, primary = e.weight.values, e.primary.values
                for kind, index, bins in (("map", i * MAP_BINS + j, nmap), ("depth", d, ndepth)):
                    s1, s2 = per_bin(primary, index, weight, bins)
                    sums[(k, kind, "s1")] += s1
                    sums[(k, kind, "s2")] += s2
            del run, events
        for (k, kind, s), value in sums.items():
            arrays[f"{label}_{k}_{kind}_{s}"] = value
        arrays[f"{label}_primaries"] = np.array(primaries)
        arrays[f"{label}_r2_edges"], arrays[f"{label}_z_edges"] = r2_edges, z_edges
        arrays[f"{label}_depth_edges"] = depth_edges
        info[label] = dict(id=document["identity"]["id"], files=len(files), primaries=primaries)
        print(label, info[label], flush=True)
    arrays["info"] = np.array(json.dumps(info))
    np.savez_compressed(args.out, **arrays)
    return 0


if __name__ == "__main__":
    sys.exit(main())
