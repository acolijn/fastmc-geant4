#!/usr/bin/env python
"""Doppler study (validation check V3).

Compares the deposit spectrum of single Compton scatters in liquid xenon from
the Compton models of Geant4 (files compton_<em>.csv written by the program
compton_models) with the fastmc calculation: Klein-Nishina times the Hubbell
scattering function, without Doppler broadening.

Usage: analyse.py <directory with the csv files> <data directory> <output directory for plots>
"""

import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tests"))
import reference as ref  # noqa: E402

MODELS = [
    ("livermore", "Livermore"),
    ("option4", "Monash (option4)"),
    ("penelope", "Penelope"),
    ("option3", "KleinNishinaModel (option3)"),
    ("standard", "Klein-Nishina, free electron (standard)"),
]
WINDOWS = [(0.0, 1.0), (1.0, 2.0), (2.0, 5.0), (5.0, 10.0), (10.0, 20.0), (20.0, 50.0), (0.0, 50.0)]


def load(path):
    spectra = {}
    with open(path) as handle:
        for line in handle:
            if line.startswith("#") or line.startswith("energy"):
                continue
            energy, model, n, low, high, count = line.strip().split(",")
            entry = spectra.setdefault(float(energy), {"model": model, "n": int(float(n)), "low": [], "count": []})
            entry["low"].append(float(low))
            entry["count"].append(int(count))
    for entry in spectra.values():
        entry["low"] = np.array(entry["low"])
        entry["count"] = np.array(entry["count"], dtype=float)
    return spectra


def main():
    csv_dir, data_dir, out_dir = (Path(p) for p in sys.argv[1:4])
    out_dir.mkdir(parents=True, exist_ok=True)
    x_table, s_table = ref.load_scattering_function()
    free = np.full_like(s_table, 54.0)

    models = {key: load(csv_dir / f"compton_{key}.csv") for key, _ in MODELS
              if (csv_dir / f"compton_{key}.csv").exists()}
    energies = sorted(next(iter(models.values())).keys())
    edges = np.arange(0.0, 50.0001, 0.1)  # keV

    for energy in energies:
        fastmc = ref.Reference(energy, x_table, s_table)
        klein = ref.Reference(energy, x_table, free)
        p_fastmc = np.diff(fastmc.below(edges * 1e-3))
        p_klein = np.diff(klein.below(edges * 1e-3))

        print(f"\n### Gamma energy {energy} MeV: probability per scatter of a deposit in the window\n")
        header = "| Window (keV) | fastmc (KN x S) |"
        rule = "| --- | --- |"
        for key, label in MODELS:
            if key in models:
                header += f" {label} |"
                rule += " --- |"
        print(header)
        print(rule)
        for low, high in WINDOWS:
            select = (edges[:-1] >= low - 1e-9) & (edges[1:] <= high + 1e-9)
            expected = p_fastmc[select].sum()
            row = f"| {low:g} to {high:g} | {expected:.3e} |"
            for key, _ in MODELS:
                if key not in models:
                    continue
                entry = models[key][energy]
                count = entry["count"][select].sum()
                ratio = count / entry["n"] / expected
                error = np.sqrt(count) / entry["n"] / expected if count > 0 else 0.0
                row += f" {ratio:.3f} ± {error:.3f} |"
            print(row)
        print("\nModel columns: ratio to fastmc, with statistical error.")

        # plot: spectrum and ratio, rebinned to 0.5 keV
        rebin = 5
        centres = edges[:-1].reshape(-1, rebin).mean(axis=1) + 0.05
        width = 0.1 * rebin
        figure, (top, bottom) = plt.subplots(2, 1, figsize=(7.5, 7), sharex=True,
                                             gridspec_kw={"height_ratios": [3, 2]})
        base = p_fastmc.reshape(-1, rebin).sum(axis=1)
        top.plot(centres, base / width, color="black", lw=1.8, label="fastmc: Klein-Nishina x S(x)")
        top.plot(centres, p_klein.reshape(-1, rebin).sum(axis=1) / width, color="grey", lw=1.2,
                 ls="--", label="Klein-Nishina, free electron (calculated)")
        colours = ["tab:blue", "tab:orange", "tab:green", "tab:red", "tab:purple"]
        for (key, label), colour in zip(MODELS, colours):
            if key not in models:
                continue
            entry = models[key][energy]
            count = entry["count"].reshape(-1, rebin).sum(axis=1)
            value = count / entry["n"]
            error = np.sqrt(count) / entry["n"]
            top.errorbar(centres, value / width, yerr=error / width, fmt=".", ms=3, lw=0.6,
                         color=colour, label=f"Geant4 {label}")
            bottom.errorbar(centres, value / base, yerr=error / base, fmt=".", ms=3, lw=0.6,
                            color=colour)
        bottom.axhline(1.0, color="black", lw=1)
        top.set_ylabel("probability per scatter per keV")
        top.set_title(f"Single Compton scatter in liquid xenon, gamma energy {energy:g} MeV")
        top.legend(fontsize=8)
        top.set_ylim(bottom=0)
        bottom.set_ylabel("Geant4 model / fastmc")
        bottom.set_xlabel("energy deposit (keV)")
        bottom.set_ylim(0.0, 2.0)
        bottom.set_xlim(0, 50)
        bottom.grid(alpha=0.3)
        figure.tight_layout()
        name = out_dir / f"doppler_{str(energy).replace('.', 'p')}MeV.png"
        figure.savefig(name, dpi=130)
        plt.close(figure)
        print(f"\nplot: {name}")


if __name__ == "__main__":
    main()
