#!/usr/bin/env python
"""Step 5a test: shell binding and Doppler broadening in the Compton sampler.

1. Deposit spectrum of single Compton scatters in liquid xenon, 0 to 50 keV,
   at 0.2, 1 and 2.6 MeV: the fastmc sampler with the option on against
   G4LivermoreComptonModel (program compton_models of study V3). Probabilities
   per window must agree within 3 % plus the statistical error.
2. Kernel with the option on: sampling inside a recoil window against sampling
   without window and selecting afterwards. Tests the widened angle range.
3. Option off: the deposit follows from the angle (the method of the paper).
"""

import argparse
import os
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "analysis"))
import fmc  # noqa: E402
import fmcrun  # noqa: E402

WINDOWS = [(0.0, 1.0), (1.0, 2.0), (2.0, 5.0), (5.0, 10.0), (10.0, 20.0), (20.0, 50.0), (0.0, 50.0)]
TOLERANCE = 0.03
MAX_PULL = 3.5


def spectra(path):
    table = {}
    with open(path) as handle:
        for line in handle:
            if line.startswith("#") or line.startswith("energy"):
                continue
            energy, _, n, low, _, count = line.strip().split(",")
            entry = table.setdefault(float(energy), {"n": int(float(n)), "low": [], "count": []})
            entry["low"].append(float(low))
            entry["count"].append(float(count))
    return {e: (np.array(v["low"]), np.array(v["count"]), v["n"]) for e, v in table.items()}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--exe", required=True)
    parser.add_argument("--study", required=True, help="program compton_models")
    parser.add_argument("--macro", required=True)
    parser.add_argument("--data", required=True)
    parser.add_argument("--samples", default="1e7")
    parser.add_argument("--n", type=int, default=1500000)
    parser.add_argument("--plot")
    args = parser.parse_args()
    ok = True

    with tempfile.TemporaryDirectory() as directory:
        directory = Path(directory)
        subprocess.run([os.path.abspath(args.study), os.path.abspath(args.macro), "livermore"],
                       check=True, cwd=directory, capture_output=True,
                       env={**os.environ, "FASTMC_DATA": os.path.abspath(args.data),
                            "N_SAMPLES": args.samples})
        geant4 = spectra(directory / "compton_livermore.csv")
        fastmc = spectra(directory / "compton_fastmc_doppler.csv")

        common = dict(data=args.data, energy_MeV=1.0, fv=("cylinder", 62.0, 144.0, 0.0, 0.0, 0.0),
                      mode="kernel", doppler=True, nscatter=(1, 2))
        fmcrun.run(args.exe, directory / "free.h5", n=args.n, seed=1, **common)
        fmcrun.run(args.exe, directory / "w250.h5", n=args.n // 3, seed=2, window_keV=(0, 250), **common)
        fmcrun.run(args.exe, directory / "w10.h5", n=args.n // 3, seed=3, window_keV=(1, 10), **common)
        fmcrun.run(args.exe, directory / "off.h5", n=20000, seed=4, data=args.data, energy_MeV=1.0,
                   mode="kernel", nscatter=(1,))
        free = fmc.load(directory / "free.h5")
        windowed = {(0, 250): fmc.load(directory / "w250.h5"), (1, 10): fmc.load(directory / "w10.h5")}
        _, sites_off, _, _ = fmc.read_tables(directory / "off.h5")
        _, sites_on, _, _ = fmc.read_tables(directory / "free.h5")

    print("### Single Compton scatter in LXe: fastmc with shell binding and Doppler / Geant4 Livermore\n")
    print("| Window (keV) | " + " | ".join(f"{e:g} MeV" for e in sorted(geant4)) + " |")
    print("| --- |" + " --- |" * len(geant4))
    for low, high in WINDOWS:
        row = f"| {low:g} to {high:g} |"
        for energy in sorted(geant4):
            lows, a, na = fastmc[energy]
            _, b, nb = geant4[energy]
            select = (lows >= low - 1e-9) & (lows < high - 1e-9)
            ratio = (a[select].sum() / na) / (b[select].sum() / nb)
            error = ratio * np.sqrt(1.0 / a[select].sum() + 1.0 / b[select].sum())
            row += f" {ratio:.3f} ± {error:.3f} |"
            ok &= abs(ratio - 1.0) < TOLERANCE + 3.0 * error
        print(row)

    print("\n### Kernel with the option on: sampled in the window against selected afterwards\n")
    print("| Window (keV) | interactions | sampled in window | no window, selected | difference / error |")
    print("| --- | --- | --- | --- | --- |")
    for (low, high), run in windowed.items():
        for k in (1, 2):
            a = fmc.score(run, run.select(nsites=k))
            b = fmc.score(free, free.select(nsites=k, edep=(low, high)))
            pull = fmc.compare(a, b)
            print(f"| {low} to {high} | {k} | {a['rate']:.4e} ± {a['error']:.1e} | "
                  f"{b['rate']:.4e} ± {b['error']:.1e} | {pull:+.2f} |")
            ok &= abs(pull) < MAX_PULL
            inside = run.events.edep[run.select(nsites=k)]
            ok &= bool(((inside >= low - 1e-6) & (inside <= high + 1e-6)).all())

    # Option off: all Compton deposits below the Compton edge; option on: some above it.
    edge = 1000.0 * (2 * 1000.0 / 510.9989) / (1 + 2 * 1000.0 / 510.9989)
    off = sites_off[sites_off.process == "compt"].edep
    on = sites_on[sites_on.process == "compt"].edep
    print(f"\nCompton edge {edge:.1f} keV: largest Compton deposit with the option off "
          f"{off.max():.1f} keV, with the option on {on.max():.1f} keV")
    ok &= off.max() <= edge + 1e-3 and on.max() > edge

    if args.plot:
        import matplotlib

        matplotlib.use("Agg")
        import matplotlib.pyplot as plt

        figure, axes = plt.subplots(2, 3, figsize=(15, 7), sharex=True,
                                    gridspec_kw={"height_ratios": [3, 2]})
        for column, energy in enumerate(sorted(geant4)):
            lows, a, na = fastmc[energy]
            _, b, nb = geant4[energy]
            rebin = 5
            x = lows.reshape(-1, rebin).mean(axis=1) + 0.05
            ya, yb = a.reshape(-1, rebin).sum(axis=1), b.reshape(-1, rebin).sum(axis=1)
            top, bottom = axes[0][column], axes[1][column]
            top.errorbar(x, yb / nb / 0.5, yerr=np.sqrt(yb) / nb / 0.5, fmt="o", ms=3, color="black",
                         label="Geant4 Livermore")
            top.errorbar(x, ya / na / 0.5, yerr=np.sqrt(ya) / na / 0.5, fmt=".", ms=3, color="tab:red",
                         label="fastmc, shell binding and Doppler on")
            top.set_title(f"gamma energy {energy:g} MeV")
            top.set_ylim(bottom=0)
            top.legend(fontsize=8)
            ratio = (ya / na) / (yb / nb)
            bottom.errorbar(x, ratio, yerr=ratio * np.sqrt(1 / ya + 1 / yb), fmt=".", ms=3, color="tab:red")
            bottom.axhline(1.0, color="black", lw=1)
            bottom.set_ylim(0.7, 1.3)
            bottom.set_xlabel("energy deposit (keV)")
            bottom.grid(alpha=0.3)
        axes[0][0].set_ylabel("probability per scatter per keV")
        axes[1][0].set_ylabel("fastmc / Geant4")
        figure.tight_layout()
        figure.savefig(args.plot, dpi=130)

    print("\nPASS" if ok else "\nFAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
