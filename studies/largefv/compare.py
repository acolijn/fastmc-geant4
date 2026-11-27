#!/usr/bin/env python
"""Study "large fiducial volume": the kernel against plain Geant4.

Paper geometry with a fiducial volume that leaves 3 cm of LXe around it
(R = 62 cm, h = 144 cm), 1 MeV gammas from the cylinder surface. Plain Geant4
then has many events by itself, so the kernel can be checked directly.

Event classes, the same in both: exactly n interactions of the gamma in the
LXe, all inside the fiducial volume. Geant4: found from the steps of the
primary gamma (program geant4_truth), weight 1. Kernel: /fastmc/nscatter n,
weighted. Kernel run with the cross-sections of the Geant4 physics list.

Usage: compare.py <directory with geant4_inactivate.csv, geant4_activate.csv, kernel.csv>
                  <N geant4> <N kernel> <output plot>
"""

import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

CLASSES = [1, 2, 3, 4, 5, 6]
WINDOWS = [(0.0, 1000.1, "all deposits"), (0.0, 250.0, "0 to 250 keV"), (0.0, 50.0, "0 to 50 keV"),
           (990.0, 1000.1, "full energy (1 MeV)")]


def load(path):
    rows = pd.read_csv(path, usecols=["event", "nscatter", "weight", "edep_keV", "process"])
    events = rows.groupby(["nscatter", "event"], sort=False).agg(
        weight=("weight", "first"), edep=("edep_keV", "sum"),
        absorbed=("process", lambda p: p.iloc[-1] != "compt")).reset_index()
    return events


def rate(events, select, n):
    w = events.weight[select]
    return w.sum() / n, np.sqrt((w**2).sum()) / n


def main():
    directory = Path(sys.argv[1])
    n_g4, n_kernel = int(float(sys.argv[2])), int(float(sys.argv[3]))
    kernel = load(directory / "kernel.csv")
    geant4 = {"Rayleigh off": load(directory / "geant4_inactivate.csv"),
              "Rayleigh on": load(directory / "geant4_activate.csv")}

    print(f"Geant4: {n_g4} primaries per run. Kernel: {n_kernel} primaries.\n")
    for low, high, label in WINDOWS:
        print(f"### Events per primary, {label}\n")
        print("| interactions | kernel | Geant4, Rayleigh off | kernel / Geant4 | pull | "
              "Geant4, Rayleigh on | kernel / Geant4 |")
        print("| --- | --- | --- | --- | --- | --- | --- |")
        for k in CLASSES + ["1 to 6"]:
            def select(events):
                classes = events.nscatter <= 6 if k == "1 to 6" else events.nscatter == k
                return classes & (events.edep >= low) & (events.edep < high)

            a, ea = rate(kernel, select(kernel), n_kernel)
            row = f"| {k} | {a:.4e} ± {ea:.1e} |"
            for name, events in geant4.items():
                b, eb = rate(events, select(events), n_g4)
                if b <= 0:
                    row += " 0 | | |" if name == "Rayleigh off" else " 0 | |"
                    continue
                ratio, error = a / b, a / b * np.hypot(ea / a, eb / b)
                row += f" {b:.4e} ± {eb:.1e} | {ratio:.3f} ± {error:.3f} |"
                if name == "Rayleigh off":
                    row += f" {(a - b) / np.hypot(ea, eb):+.1f} |"
            print(row)
        print()

    more = geant4["Rayleigh off"]
    print(f"Geant4 (Rayleigh off) events with more than 6 interactions: "
          f"{(more.nscatter > 6).sum() / n_g4:.3e} per primary\n")

    figure, axes = plt.subplots(2, 3, figsize=(15, 8.5))
    edges = np.linspace(0.0, 1000.0, 51)
    centres = 0.5 * (edges[1:] + edges[:-1])
    reference = geant4["Rayleigh off"]
    for axis, k in zip(axes.flat, [1, 2, 3, 4, 5, 6]):
        g = reference[(reference.nscatter == k) & (reference.edep < 990.0)]
        count, _ = np.histogram(g.edep, bins=edges)
        axis.errorbar(centres, count / n_g4, yerr=np.sqrt(count) / n_g4, fmt="o", ms=3, color="black",
                      label=f"plain Geant4, {n_g4:.0e} primaries")
        s = kernel[(kernel.nscatter == k) & (kernel.edep < 990.0)]
        sums, _ = np.histogram(s.edep, bins=edges, weights=s.weight)
        squares, _ = np.histogram(s.edep, bins=edges, weights=s.weight**2)
        axis.errorbar(centres, sums / n_kernel, yerr=np.sqrt(squares) / n_kernel, fmt=".", ms=3,
                      color="tab:red", label=f"fastmc kernel, {n_kernel:.0e} primaries")
        axis.set_yscale("log")
        axis.set_xlabel("summed deposit (keV), full-energy events not shown")
        axis.set_ylabel("events per primary per 20 keV")
        axis.set_title(f"{k} interaction{'s' if k > 1 else ''} in the FV", fontsize=10)
        axis.legend(fontsize=8)
    figure.suptitle("1 MeV gammas, LXe cylinder R = 65 cm, h = 150 cm; FV R = 62 cm, h = 144 cm; "
                    "Geant4 Livermore, Rayleigh off", fontsize=11)
    figure.tight_layout()
    figure.savefig(sys.argv[4], dpi=130)


if __name__ == "__main__":
    main()
