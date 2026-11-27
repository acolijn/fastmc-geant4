#!/usr/bin/env python
"""Paper analysis: kernel against plain Geant4 in the geometry and selection of the paper.

Reads the files made by produce.py and prints the tables (Markdown), writes the
plots and a JSON summary.

Usage: analyse.py <directory with the runs> <output directory for plots> [--energies 1.0 1.5]

Selection: all energy in the fiducial volume (R = 57 cm, h = 134 cm), nothing
in the LXe outside it, summed deposit 0 to 250 keV; split by number of sites.
"""

import argparse
import json
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "analysis"))
import fmc  # noqa: E402

CLASSES = (1, 2, 3)
WINDOW = (0.0, 250.0)
EDEP_EDGES = np.linspace(0.0, 250.0, 26)
R2_EDGES = np.linspace(0.0, 57.0**2, 21)
Z_EDGES = np.linspace(-67.0, 67.0, 21)
def files(directory, pattern):
    """Event files of a set: CSV or HDF5, complete ones only."""
    result = []
    for path in sorted(directory.glob(pattern)):
        if path.suffix == ".csv" and Path(str(path) + ".meta.json").exists():
            result.append(path)
        elif path.suffix == ".h5":
            result.append(path)
    return result


CONFIG_LABEL = {
    "doppler": "realistic physics (Geant4 Livermore, real deposits clustered; kernel with shell "
               "binding and Doppler broadening)",
    "matched": "matched physics (Geant4 standard, sites = gamma interactions; kernel without S(x))",
    "realistic": "realistic physics (Geant4 Livermore, real deposits clustered; kernel = method of the paper)",
}


class Sample:
    """Scores per primary and histograms of a set of files, read one file at a time."""

    def __init__(self, paths):
        self.primaries = 0
        self.files = []  # per file: primaries, {class: scores}
        self.scores = {k: [] for k in CLASSES}
        self.histograms = {}
        self.seconds = 0.0
        self.calls = 0
        for path in paths:
            run = fmc.load(path)
            self.primaries += run.primaries
            self.seconds += run.meta[0]["wall_seconds"]
            self.calls += run.meta[0]["kernel_calls"]
            per_file = {}
            for k in CLASSES:
                mask = run.select(nsites=k, edep=WINDOW)
                x = run.events[mask].groupby("primary", sort=False).weight.sum().values
                self.scores[k].append(x)
                per_file[k] = x
                for column, edges in (("edep", EDEP_EDGES), ("r2", R2_EDGES), ("z", Z_EDGES)):
                    events = run.events[mask]
                    sums, _ = np.histogram(events[column], bins=edges, weights=events.weight)
                    squares, _ = np.histogram(events[column], bins=edges, weights=events.weight**2)
                    total = self.histograms.setdefault((k, column), [np.zeros(len(edges) - 1),
                                                                    np.zeros(len(edges) - 1)])
                    total[0] += sums
                    total[1] += squares
            self.files.append((run.primaries, per_file))
        self.scores = {k: (np.concatenate(v) if v else np.zeros(0)) for k, v in self.scores.items()}

    def result(self, k):
        x, n = self.scores[k], self.primaries
        if len(x) == 0 or n == 0:
            return dict(rate=0.0, error=0.0, c2=np.inf, vov=np.inf, n=n, events=0)
        rate = x.sum() / n
        variance = ((x**2).sum() / n - rate**2) / n
        d = x - rate
        m2 = (d**2).sum() + (n - len(x)) * rate**2
        m4 = (d**4).sum() + (n - len(x)) * rate**4
        return dict(rate=rate, error=np.sqrt(variance), c2=n * variance / rate**2,
                    vov=m4 / m2**2 - 1.0 / n, n=n, events=len(x), largest=x.max() / x.sum(),
                    efficiency=x.sum() ** 2 / (len(x) * (x**2).sum()))

    def per_file_rates(self, k):
        return np.array([x[k].sum() / n for n, x in self.files]), np.array(
            [np.sqrt((x[k] ** 2).sum()) / n for n, x in self.files])

    def cumulative_c2(self, k, points=10):
        result = []
        n = s1 = s2 = 0.0
        for primaries, x in self.files:
            n += primaries
            s1 += x[k].sum()
            s2 += (x[k] ** 2).sum()
            result.append((n, n * s2 / s1**2 - 1.0 if s1 > 0 else np.inf))
        return result

    def histogram(self, k, column):
        sums, squares = self.histograms[(k, column)]
        return sums / self.primaries, np.sqrt(squares) / self.primaries


def number(value, error):
    return f"{value:.4e} ± {error:.1e}"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("runs", type=Path)
    parser.add_argument("plots", type=Path)
    parser.add_argument("--energies", type=float, nargs="+", default=[1.0, 1.5])
    args = parser.parse_args()
    args.plots.mkdir(parents=True, exist_ok=True)
    summary = {}

    for energy in args.energies:
        tag = f"{energy:g}MeV"
        for config in ("matched", "realistic", "doppler"):
            reference = "realistic" if config == "doppler" else config
            geant4 = Sample(files(args.runs, f"geant4_{reference}_{tag}_*"))
            kernel = Sample(files(args.runs, f"kernel_{config}_{tag}_*"))
            if geant4.primaries == 0 or kernel.primaries == 0:
                continue
            key = f"{config}_{tag}"
            summary[key] = {"geant4_primaries": geant4.primaries, "kernel_primaries": kernel.primaries}
            print(f"\n## {energy:g} MeV, {CONFIG_LABEL[config]}\n")
            print(f"Plain Geant4: {geant4.primaries:.3e} primaries. Kernel: {kernel.primaries:.3e} primaries.\n")
            print("| sites | kernel | plain Geant4 | kernel / Geant4 | difference / error | "
                  "Geant4 events | c² kernel | c² plain | acceleration factor |")
            print("| --- | --- | --- | --- | --- | --- | --- | --- | --- |")
            for k in CLASSES:
                a, b = kernel.result(k), geant4.result(k)
                if b["rate"] <= 0:
                    print(f"| {k} | {number(a['rate'], a['error'])} | no events | | | 0 | {a['c2']:.1f} | | |")
                    continue
                ratio = a["rate"] / b["rate"]
                ratio_error = ratio * np.hypot(a["error"] / a["rate"], b["error"] / b["rate"])
                pull = (a["rate"] - b["rate"]) / np.hypot(a["error"], b["error"])
                alpha = b["c2"] / a["c2"]
                alpha_error = alpha * np.hypot(np.sqrt(max(a["vov"], 0)), 1 / np.sqrt(b["events"]))
                print(f"| {k} | {number(a['rate'], a['error'])} | {number(b['rate'], b['error'])} | "
                      f"{ratio:.3f} ± {ratio_error:.3f} | {pull:+.2f} | {b['events']} | {a['c2']:.1f} | "
                      f"{b['c2']:.3e} | {alpha:.0f} ± {alpha_error:.0f} |")
                summary[key][f"sites{k}"] = dict(
                    kernel=a["rate"], kernel_error=a["error"], geant4=b["rate"], geant4_error=b["error"],
                    ratio=ratio, ratio_error=ratio_error, pull=pull, alpha=alpha, alpha_error=alpha_error,
                    c2_kernel=a["c2"], c2_plain=b["c2"], vov=a["vov"], geant4_events=b["events"])

            print("\nKernel diagnostics:\n")
            print("| sites | fraction of primaries with event | weight efficiency | largest share | "
                  "variance of the variance | c² after 10 %, 50 %, 100 % of the primaries |")
            print("| --- | --- | --- | --- | --- | --- |")
            for k in CLASSES:
                a = kernel.result(k)
                cumulative = kernel.cumulative_c2(k)
                picks = [cumulative[0][1], cumulative[len(cumulative) // 2 - 1][1], cumulative[-1][1]]
                print(f"| {k} | {a['events'] / a['n']:.3f} | {a['efficiency']:.4f} | {a['largest']:.1e} | "
                      f"{a['vov']:.1e} | " + ", ".join(f"{c:.1f}" for c in picks) + " |")

            print("\nTen independent kernel runs (as in the first paper):\n")
            print("| sites | spread of the 10 rates / mean estimated error | c² from the spread | "
                  "c² from the scores | pulls of the 10 runs against Geant4: mean, rms |")
            print("| --- | --- | --- | --- | --- |")
            for k in CLASSES:
                rates, errors = kernel.per_file_rates(k)
                if len(rates) < 3:
                    continue
                n_run = kernel.files[0][0]
                c2_spread = n_run * rates.var(ddof=1) / rates.mean() ** 2
                b = geant4.result(k)
                pulls = (rates - b["rate"]) / np.hypot(errors, b["error"]) if b["rate"] > 0 else np.zeros(1)
                print(f"| {k} | {rates.std(ddof=1) / errors.mean():.2f} | {c2_spread:.1f} | "
                      f"{kernel.result(k)['c2']:.1f} | {pulls.mean():+.2f}, {np.sqrt((pulls**2).mean()):.2f} |")

            g4_time = geant4.seconds / geant4.primaries * 1e6
            k_time = kernel.seconds / kernel.primaries * 1e6
            print(f"\nWall time per primary, including start-up, 8 runs in parallel on the same machine: "
                  f"plain Geant4 {g4_time:.1f} µs, kernel ({len(CLASSES)} classes, CSV output) {k_time:.1f} µs.")
            summary[key]["microseconds_per_primary"] = dict(geant4=g4_time, kernel=k_time)

            # plots: spectra and positions per class
            figure, axes = plt.subplots(3, 3, figsize=(15, 11))
            for row, k in enumerate(CLASSES):
                for column, (name, edges, label) in enumerate((
                        ("edep", EDEP_EDGES, "summed deposit (keV)"),
                        ("r2", R2_EDGES, "r$^2$ of the first site (cm$^2$)"),
                        ("z", Z_EDGES, "z of the first site (cm)"))):
                    axis = axes[row][column]
                    centres = 0.5 * (edges[1:] + edges[:-1])
                    y, e = geant4.histogram(k, name)
                    axis.errorbar(centres, y, yerr=e, fmt="o", ms=3, color="black",
                                  label=f"plain Geant4, {geant4.primaries:.1e} primaries")
                    y, e = kernel.histogram(k, name)
                    axis.errorbar(centres, y, yerr=e, fmt=".", ms=3, color="tab:red",
                                  label=f"fastmc kernel, {kernel.primaries:.1e} primaries")
                    axis.set_yscale("log")
                    axis.set_xlabel(label)
                    axis.set_ylabel("events per primary per bin")
                    axis.set_title(f"{k} site{'s' if k > 1 else ''}", fontsize=10)
                    if row == 0 and column == 0:
                        axis.legend(fontsize=8)
            figure.suptitle(f"{energy:g} MeV gammas, paper geometry, deposit 0 to 250 keV; "
                            f"{config} physics", fontsize=12)
            figure.tight_layout()
            figure.savefig(args.plots / f"paper_{key}.png", dpi=110)
            plt.close(figure)

    with open(args.plots / "paper_summary.json", "w") as handle:
        json.dump(summary, handle, indent=1, default=float)


if __name__ == "__main__":
    main()
