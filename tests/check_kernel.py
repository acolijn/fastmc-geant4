#!/usr/bin/env python
"""Step 3 test: the kernel against the original Python FastMC code.

Runs the example application with the kernel switched on (1 MeV gammas from the
surface of the LXe cylinder of the paper, one forced interaction in the
fiducial volume, XCOM attenuation and Python angular grid) and compares with
reference histograms made by make_python_reference.py from the unmodified
Python code.

Compared, all per primary and with the statistical errors of both:
- number of weighted events in the fiducial volume: total, Compton, absorption;
- deposit spectrum of the Compton events (paper Fig. 2), chi-square;
- distribution of the interaction point in r^2 and z, chi-square.
Also checked: weight = p1 * p2 * p3 * p4 for every event.
"""

import argparse
import json
import os
import subprocess
import sys
import tempfile

import numpy as np

MAX_PULL = 3.5
MAX_CHI2_PER_BIN = 1.6


def load_events(path):
    names = open(path).readline().strip().split(",")
    process = np.loadtxt(path, delimiter=",", skiprows=1, usecols=[names.index("process")], dtype=str)
    values = np.loadtxt(path, delimiter=",", skiprows=1, usecols=range(len(names) - 1))
    table = {name: values[:, i] for i, name in enumerate(names[:-1])}
    table["compton"] = process == "compt"
    return table


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--exe", required=True)
    parser.add_argument("--macro", required=True)
    parser.add_argument("--data", required=True)
    parser.add_argument("--reference", required=True)
    parser.add_argument("--n", type=int, default=3000000)
    parser.add_argument("--plot", help="write a comparison plot to this file")
    args = parser.parse_args()
    exe, macro, data = (os.path.abspath(p) for p in (args.exe, args.macro, args.data))

    with open(args.reference) as handle:
        ref = json.load(handle)

    with tempfile.TemporaryDirectory() as directory:
        subprocess.run([exe, macro], check=True, cwd=directory, capture_output=True,
                       env={**os.environ, "FASTMC_DATA": data, "FASTMC_TEST_N": str(args.n)})
        events = load_events(os.path.join(directory, "kernel_events.csv"))

    w = events["weight"]
    compton = events["compton"]
    n, n_ref = args.n, ref["primaries"]
    ok = True

    product = events["p1"] * events["p2"] * events["p3"] * events["p4"]
    factors = np.max(np.abs(w / product - 1.0))
    print(f"{n} primaries, {len(w)} weighted events (reference: {n_ref} primaries, {ref['events']} events)")
    print(f"largest deviation of weight from p1*p2*p3*p4: {factors:.1e}")
    ok &= factors < 1e-6
    p3 = np.max(np.abs(events["p3"] - 1.0))
    print(f"largest deviation of p3 from 1 (no window): {p3:.1e}")
    ok &= p3 < 1e-9 and bool(np.all(events["p4"][~compton] == 1.0))

    print("\n| Quantity per primary | kernel | Python FastMC | difference / error |")
    print("| --- | --- | --- | --- |")

    def compare(label, select, key):
        nonlocal ok
        value = w[select].sum() / n
        error = np.sqrt((w[select] ** 2).sum()) / n
        value_ref = ref["sum_w" + key] / n_ref
        error_ref = np.sqrt(ref["sum_w2" + key]) / n_ref
        pull = (value - value_ref) / np.hypot(error, error_ref)
        print(f"| {label} | {value:.4e} ± {error:.1e} | {value_ref:.4e} ± {error_ref:.1e} | {pull:+.2f} |")
        ok &= abs(pull) < MAX_PULL

    everything = np.ones(len(w), dtype=bool)
    compare("events in the FV", everything, "")
    compare("Compton scatter", compton, "_compton")
    compare("absorption (deposit = 1 MeV)", ~compton, "_photo")
    print(f"| fraction of primaries that give an event | {len(w) / n:.4f} | {ref['events'] / n_ref:.4f} | |")

    print("\n| Distribution | bins used | chi-square | chi-square per bin |")
    print("| --- | --- | --- | --- |")
    shapes = {}

    def shape(label, values, key, select):
        nonlocal ok
        edges = np.array(ref[key]["edges"])
        sums, _ = np.histogram(values[select], bins=edges, weights=w[select])
        squares, _ = np.histogram(values[select], bins=edges, weights=w[select] ** 2)
        a, va = sums / n, squares / n**2
        b, vb = np.array(ref[key]["sum_w"]) / n_ref, np.array(ref[key]["sum_w2"]) / n_ref**2
        # Bins with too few effective entries have no Gaussian error.
        with np.errstate(divide="ignore", invalid="ignore"):
            use = (a**2 / va > 25) & (b**2 / vb > 25)
        chi2 = float(np.sum((a[use] - b[use]) ** 2 / (va[use] + vb[use])))
        print(f"| {label} | {use.sum()} of {len(a)} | {chi2:.1f} | {chi2 / use.sum():.2f} |")
        ok &= use.sum() >= len(a) // 2 and chi2 / use.sum() < MAX_CHI2_PER_BIN
        shapes[key] = (edges, a, np.sqrt(va), b, np.sqrt(vb), label)

    shape("deposit of Compton events, 20 keV bins", events["edep_keV"], "edep", compton)
    shape("r^2 of the interaction point", (events["x_mm"] ** 2 + events["y_mm"] ** 2) / 100.0, "r2", everything)
    shape("z of the interaction point", events["z_mm"] / 10.0, "z", everything)

    print("\nmean weight factors (kernel): "
          f"p1 = {events['p1'].mean():.4f}, p2 = {events['p2'].mean():.4f}, "
          f"p4 (Compton events) = {events['p4'][compton].mean():.4e}")

    if args.plot:
        import matplotlib

        matplotlib.use("Agg")
        import matplotlib.pyplot as plt

        figure, axes = plt.subplots(1, 3, figsize=(15, 4.2))
        units = {"edep": "energy deposit (keV)", "r2": "r$^2$ of interaction point (cm$^2$)",
                 "z": "z of interaction point (cm)"}
        for axis, key in zip(axes, ("edep", "r2", "z")):
            edges, a, ea, b, eb, label = shapes[key]
            centres = 0.5 * (edges[1:] + edges[:-1])
            axis.errorbar(centres, b, yerr=eb, fmt="o", ms=3, color="black", label="Python FastMC")
            axis.errorbar(centres, a, yerr=ea, fmt=".", ms=3, color="tab:red", label="fastmc kernel (C++)")
            axis.set_yscale("log")
            axis.set_xlabel(units[key])
            axis.set_ylabel("weighted events per primary per bin")
            axis.legend(fontsize=8)
        axes[0].set_title("1 MeV gammas, one forced scatter in the FV")
        figure.tight_layout()
        figure.savefig(args.plot, dpi=130)

    print("\nPASS" if ok else "\nFAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
