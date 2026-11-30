#!/usr/bin/env python
"""Position distributions of finished runs, for the figures of single and double sites.

    python positions.py OUT.npz LABEL=NUMBER [LABEL=NUMBER ...] [--folder RUNS]

Reads the event files of each run (one job file at a time). Events with a summed deposit in the
window of the run; per bin the sums over primaries of x and x^2 (x = summed weight of one
primary in that bin, as in maps.py), stored as <LABEL>_<name>_s1 and <LABEL>_<name>_s2:
    map       single sites: r^2 and z of the site, MAP_R2 x MAP_Z bins over the fiducial cylinder
    distance  double sites: distance between the two sites (cm)
    dz        double sites: |z1 - z2| (cm)
Nothing is simulated: this only reads event files of runs in the run list.
"""
import argparse
import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "analysis"), str(Path(__file__).resolve().parent)]
import fmc  # noqa: E402
from maps import per_bin  # noqa: E402

MAP_R2, MAP_Z = 30, 40
DISTANCE_EDGES = np.arange(0.0, 60.5, 1.0)   # cm
DZ_EDGES = np.arange(0.0, 60.5, 1.0)         # cm


def events_of(path):
    """One row per weighted event: summed deposit, number of sites, weight, first and last site."""
    rows, meta = fmc._rows(path)
    if "index" not in rows.columns:
        rows["index"] = rows.groupby(["nscatter", "event"], sort=False).ngroup()
    events = rows.groupby("index", sort=False).agg(
        event=("event", "first"), weight=("weight", "first"), edep=("edep_keV", "sum"),
        nsites=("site", "size"), x0=("x_mm", "first"), y0=("y_mm", "first"), z0=("z_mm", "first"),
        x1=("x_mm", "last"), y1=("y_mm", "last"), z1=("z_mm", "last")).reset_index()
    return events, int(meta["primaries"])


def bin_index(values, edges):
    return np.clip(np.searchsorted(edges, values, side="right") - 1, 0, len(edges) - 2)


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
        r2_edges = np.linspace(0.0, radius**2, MAP_R2 + 1)
        z_edges = np.linspace(-height / 2, height / 2, MAP_Z + 1)
        sizes = dict(map=MAP_R2 * MAP_Z, distance=len(DISTANCE_EDGES) - 1, dz=len(DZ_EDGES) - 1)
        sums = {(name, s): np.zeros(size) for name, size in sizes.items() for s in ("s1", "s2")}
        primaries, files = 0, [folder / job["events"] for job in document["execution"]["jobs"]
                               if job["state"] == "done"]
        for path in files:
            events, n = events_of(path)
            primaries += n
            window = (events.edep.values >= low) & (events.edep.values < high)
            for k in (1, 2):
                e = events[window & (events.nsites.values == k)]
                if not len(e):
                    continue
                weight, primary = e.weight.values, e.event.values
                if k == 1:
                    r2 = (e.x0.values**2 + e.y0.values**2) / 100.0
                    z = e.z0.values / 10.0
                    parts = [("map", bin_index(r2, r2_edges) * MAP_Z + bin_index(z, z_edges))]
                else:
                    d = np.sqrt((e.x1.values - e.x0.values) ** 2 + (e.y1.values - e.y0.values) ** 2
                                + (e.z1.values - e.z0.values) ** 2) / 10.0
                    dz = np.abs(e.z1.values - e.z0.values) / 10.0
                    parts = [("distance", bin_index(d, DISTANCE_EDGES)), ("dz", bin_index(dz, DZ_EDGES))]
                for name, index in parts:
                    s1, s2 = per_bin(primary, index, weight, sizes[name])
                    sums[(name, "s1")] += s1
                    sums[(name, "s2")] += s2
            del events
        for (name, s), value in sums.items():
            arrays[f"{label}_{name}_{s}"] = value
        arrays[f"{label}_primaries"] = np.array(primaries)
        arrays[f"{label}_r2_edges"], arrays[f"{label}_z_edges"] = r2_edges, z_edges
        info[label] = dict(id=document["identity"]["id"], files=len(files), primaries=primaries,
                           window=[low, high], fiducial=[radius, height])
        print(label, info[label], flush=True)
    arrays["distance_edges"], arrays["dz_edges"] = DISTANCE_EDGES, DZ_EDGES
    arrays["info"] = np.array(json.dumps(info))
    np.savez_compressed(args.out, **arrays)
    return 0


if __name__ == "__main__":
    sys.exit(main())
