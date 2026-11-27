#!/usr/bin/env python
"""Step 4 test: recoil window and several forced interactions.

Runs the kernel for 1 MeV gammas in the paper geometry with 1, 2 and 3 forced
interactions, without window and with three windows on the summed deposit.

1. Consistency. Sampling inside a window with weight p3 must give the same
   number of events as sampling without window and selecting the events in
   the window afterwards. Checked per window and per number of interactions.
2. Python. Window 0 to 250 keV (the selection of the paper), 1 and 2
   interactions: event numbers and distributions against the unmodified
   Python FastMC code (make_python_reference.py). For 2 interactions this
   includes the positions of both sites and their distance (paper Fig. 6).
3. Every event made with a window lies inside it; weight = p1*p2*p3*p4.
"""

import argparse
import json
import os
import subprocess
import sys
import tempfile

import numpy as np
import pandas as pd

MAX_PULL = 3.5
# Event weights span many orders of magnitude (p4), so the error of a bin from
# the sum of squared weights is itself uncertain and the chi-square is wider
# than a true chi-square distribution. The limit allows for this.
MAX_CHI2_PER_BIN = 2.0
WINDOWS = [(0.0, 250.0), (50.0, 250.0), (900.0, 1100.0)]
CLASSES = [1, 2, 3]


def load(path):
    """One row per weighted event: summed deposit, weight factors, site positions."""
    rows = pd.read_csv(path)
    rows["r2"] = (rows.x_mm**2 + rows.y_mm**2) / 100.0
    rows["z"] = rows.z_mm / 10.0
    group = rows.groupby(["nscatter", "event"], sort=False)
    events = group.agg(weight=("weight", "first"), p1=("p1", "first"), p2=("p2", "first"),
                       p3=("p3", "first"), p4=("p4", "first"), edep=("edep_keV", "sum"),
                       nsites=("site", "size"), r2=("r2", "first"), z=("z", "first"),
                       r2_last=("r2", "last"), z_last=("z", "last"),
                       x0=("x_mm", "first"), y0=("y_mm", "first"), z0=("z_mm", "first"),
                       x1=("x_mm", "last"), y1=("y_mm", "last"), z1=("z_mm", "last"),
                       absorbed=("process", lambda p: p.iloc[-1] == "phot")).reset_index()
    events["distance"] = np.sqrt((events.x1 - events.x0) ** 2 + (events.y1 - events.y0) ** 2
                                 + (events.z1 - events.z0) ** 2) / 10.0
    return events


def rate(weights, n):
    return weights.sum() / n, np.sqrt((weights**2).sum()) / n


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--exe", required=True)
    parser.add_argument("--macro", required=True)
    parser.add_argument("--data", required=True)
    parser.add_argument("--reference-dir", required=True)
    parser.add_argument("--n", type=int, default=2000000)
    parser.add_argument("--plot", help="write a plot of the double scatters to this file")
    parser.add_argument("--python-only", action="store_true",
                        help="only the comparison with Python (macro with the 0-250 keV run only)")
    args = parser.parse_args()
    exe, macro, data = (os.path.abspath(p) for p in (args.exe, args.macro, args.data))
    n = args.n
    ok = True

    with tempfile.TemporaryDirectory() as directory:
        subprocess.run([exe, macro], check=True, cwd=directory, capture_output=True,
                       env={**os.environ, "FASTMC_DATA": data, "FASTMC_TEST_N": str(n)})
        windows = WINDOWS[:1] if args.python_only else WINDOWS
        free = None if args.python_only else load(os.path.join(directory, "window_none.csv"))
        windowed = {w: load(os.path.join(directory, f"window_{w[0]:.0f}_{w[1]:.0f}.csv"))
                    for w in windows}

    print(f"{n} primaries per run, 1 MeV gammas, paper geometry\n")

    # --- 3. basic properties ---------------------------------------------------
    for label, events in ([] if free is None else [("no window", free)]) + [
            (f"{a:.0f}-{b:.0f} keV", e) for (a, b), e in windowed.items()]:
        product = events.p1 * events.p2 * events.p3 * events.p4
        ok &= float(np.max(np.abs(events.weight / product - 1.0))) < 1e-6
        ok &= bool(np.all(events.nsites == events.nscatter))
    for (low, high), events in windowed.items():
        inside = (events.edep >= low - 1e-6) & (events.edep <= high + 1e-6)
        print(f"window {low:.0f}-{high:.0f} keV: {len(events)} events, "
              f"{(~inside).sum()} outside the window")
        ok &= bool(inside.all())

    # --- 1. consistency ----------------------------------------------------------
    print("\n### Events per primary: sampled in the window against selected afterwards\n")
    print("| Window (keV) | interactions | sampled in window (p3) | no window, selected | "
          "difference / error | error ratio |")
    print("| --- | --- | --- | --- | --- | --- |")
    for (low, high), events in ({} if free is None else windowed).items():
        for k in CLASSES:
            a, ea = rate(events.weight[events.nscatter == k], n)
            select = (free.nscatter == k) & (free.edep >= low) & (free.edep <= high)
            b, eb = rate(free.weight[select], n)
            pull = (a - b) / np.hypot(ea, eb)
            print(f"| {low:.0f} to {high:.0f} | {k} | {a:.4e} ± {ea:.1e} | {b:.4e} ± {eb:.1e} | "
                  f"{pull:+.2f} | {eb / ea:.1f} |")
            ok &= abs(pull) < MAX_PULL

    if free is not None:
        absorbed = windowed[(900.0, 1100.0)]
        fraction = absorbed.weight[absorbed.absorbed].sum() / absorbed.weight.sum()
        print(f"\nwindow 900-1100 keV: fraction of the weight from events ending in absorption: {fraction:.4f}")
        ok &= fraction > 0.5
    ok &= not bool(windowed[(0.0, 250.0)].absorbed.any())

    # --- 2. Python ---------------------------------------------------------------
    paper = windowed[(0.0, 250.0)]
    shapes = {}
    for k in (1, 2):
        with open(os.path.join(args.reference_dir, f"python_gamma_1MeV_n{k}_emax250_fixphi.json")) as handle:
            ref = json.load(handle)
        n_ref = ref["primaries"]
        events = paper[paper.nscatter == k]
        a, ea = rate(events.weight, n)
        b, eb = ref["sum_w"] / n_ref, np.sqrt(ref["sum_w2"]) / n_ref
        pull = (a - b) / np.hypot(ea, eb)
        print(f"\n### Window 0 to 250 keV, {k} interaction{'s' if k > 1 else ''}: kernel against Python FastMC\n")
        print(f"events per primary: kernel {a:.4e} ± {ea:.1e}, Python {b:.4e} ± {eb:.1e}, "
              f"difference / error {pull:+.2f}\n")
        ok &= abs(pull) < MAX_PULL
        print("| Distribution | bins used | chi-square | chi-square per bin |")
        print("| --- | --- | --- | --- |")
        keys = [("edep", "summed deposit"), ("r2", "r^2 of the first site"), ("z", "z of the first site")]
        if k == 2:
            keys += [("r2_last", "r^2 of the second site"), ("z_last", "z of the second site"),
                     ("distance", "distance between the sites")]
        for key, label in keys:
            edges = np.array(ref[key]["edges"])
            sums, _ = np.histogram(events[key], bins=edges, weights=events.weight)
            squares, _ = np.histogram(events[key], bins=edges, weights=events.weight**2)
            x, vx = sums / n, squares / n**2
            y, vy = np.array(ref[key]["sum_w"]) / n_ref, np.array(ref[key]["sum_w2"]) / n_ref**2
            with np.errstate(divide="ignore", invalid="ignore"):
                use = (x**2 / vx > 25) & (y**2 / vy > 25)
            chi2 = float(np.sum((x[use] - y[use]) ** 2 / (vx[use] + vy[use])))
            print(f"| {label} | {use.sum()} of {len(x)} | {chi2:.1f} | {chi2 / max(use.sum(), 1):.2f} |")
            ok &= use.sum() >= len(x) // 2 and chi2 / use.sum() < MAX_CHI2_PER_BIN
            shapes[(k, key)] = (edges, x, np.sqrt(vx), y, np.sqrt(vy), label, n_ref)

    print("\n### Mean weight factors, window 0 to 250 keV\n")
    print("| interactions | p1 | p2 | p3 | p4 | events per primary |")
    print("| --- | --- | --- | --- | --- | --- |")
    for k in sorted(paper.nscatter.unique()):
        e = paper[paper.nscatter == k]
        a, ea = rate(e.weight, n)
        print(f"| {k} | {e.p1.mean():.4f} | {e.p2.mean():.4f} | {e.p3.mean():.4e} | {e.p4.mean():.4e} | "
              f"{a:.4e} ± {ea:.1e} |")

    if args.plot:
        import matplotlib

        matplotlib.use("Agg")
        import matplotlib.pyplot as plt

        figure, axes = plt.subplots(2, 3, figsize=(15, 8))
        panels = [(1, "edep"), (2, "edep"), (2, "distance"), (2, "r2"), (2, "r2_last"), (2, "z_last")]
        units = {"edep": "summed deposit (keV)", "distance": "distance between the two sites (cm)",
                 "r2": "r$^2$ of the first site (cm$^2$)", "r2_last": "r$^2$ of the second site (cm$^2$)",
                 "z_last": "z of the second site (cm)"}
        for axis, (k, key) in zip(axes.flat, panels):
            edges, x, ex, y, ey, _, n_ref = shapes[(k, key)]
            centres = 0.5 * (edges[1:] + edges[:-1])
            axis.errorbar(centres, y, yerr=ey, fmt="o", ms=3, color="black", label=f"Python FastMC, {n_ref:.1e} primaries")
            axis.errorbar(centres, x, yerr=ex, fmt=".", ms=3, color="tab:red",
                          label=f"fastmc kernel (C++), {n:.1e} primaries")
            axis.set_yscale("log")
            axis.set_xlabel(units[key])
            axis.set_ylabel("weighted events per primary per bin")
            axis.set_title(f"{k} interaction{'s' if k > 1 else ''} in the FV, deposit < 250 keV", fontsize=10)
            axis.legend(fontsize=8)
        figure.tight_layout()
        figure.savefig(args.plot, dpi=130)

    print("\nPASS" if ok else "\nFAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
