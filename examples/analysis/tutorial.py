#!/usr/bin/env python
"""Analysis of the three tutorial runs (docs: Tutorial).

    python examples/analysis/tutorial.py [folder with the .h5 files]   (default: build/)

Reads tutorial_standard.h5, tutorial_check.h5 and tutorial_accelerated.h5 (made by the macros
examples/detector/macros/tutorial_*.mac), prints the rates
per number of sites with their errors, the ratio of the accelerated to the standard
simulation, the acceleration factor, the mean weight factors and the share of events that
come from scatters in passive materials, and writes the figure tutorial.png.
"""

import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "analysis"))
import fmc  # noqa: E402

folder = Path(sys.argv[1] if len(sys.argv) > 1 else "build")
EDGES = np.arange(0.0, 1011.0, 20.0)   # keV, whole spectrum
WINDOW_EDGES = np.arange(0.0, 251.0, 25.0)   # keV, window of run 3


def table(name, run, window=None):
    """Rate per primary for 1, 2, 3 sites (summed deposit in window, keV); returns the scores."""
    print(f"\n{name}: {run.primaries} primaries, {len(run.events)} events in the file")
    scores = {}
    for k in (1, 2, 3):
        s = fmc.score(run, run.select(nsites=k, edep=window))
        scores[k] = s
        alpha = fmc.alpha(s)[0] if s["rate"] > 0 else float("nan")
        print(f"  {k} site(s): rate {s['rate']:.3e} +- {s['error']:.1e} per primary"
              f"   ({s['events']} events; acceleration factor {alpha:,.0f};"
              f" variance of the variance {s['vov']:.2g})")
    if any(s["vov"] > 0.1 for s in scores.values() if s["rate"] > 0):
        print("  (variance of the variance above 0.1: the error is not reliable yet, run more primaries)")
    return scores


# 1. Read the files. fmc.load gives one row per weighted event (a standard event has weight 1).
standard = fmc.load(folder / "tutorial_standard.h5")
check = fmc.load(folder / "tutorial_check.h5")
accelerated = fmc.load(folder / "tutorial_accelerated.h5")

# 2. Rates. For standard Geant4 the acceleration factor is 1 by definition.
s_std = table("standard Geant4, whole target, all deposits", standard)
s_chk = table("accelerated, whole target, all deposits", check)
s_acc = table("accelerated, fiducial volume of 4 t, 0 to 250 keV", accelerated, window=(0.0, 250.0))

print("\naccelerated / standard, whole target:")
for k in (1, 2, 3):
    a, b = s_chk[k], s_std[k]
    if b["rate"] > 0:
        ratio = a["rate"] / b["rate"]
        error = ratio * np.hypot(a["error"] / a["rate"], b["error"] / b["rate"])
        print(f"  {k} site(s): {ratio:.3f} +- {error:.3f}")

# 3. What a standard run of the same length would have found in the fiducial volume.
r = s_acc[1]["rate"]
print(f"\nfiducial volume, single sites below 250 keV: {r:.2e} per primary, i.e. {r * standard.primaries:.1f} "
      f"events expected in the {standard.primaries} primaries of the standard run")

# 4. The weight factors are stored one by one (accelerated runs only).
events = accelerated.events[accelerated.select(nsites=1)]
print("\nmean weight factors of single-site events in the fiducial volume:")
print("  " + "  ".join(f"{p} {events[p].mean():.3g}" for p in ("p1", "p2", "p3", "p4")))

# 5. Events that started after a scatter in a passive material (npassive > 0), by weight.
share = events.weight[events.npassive > 0].sum() / events.weight.sum()
print(f"  share of the rate from photons that scattered in passive material first: {share:.0%}")

# 6. Figure: summed deposit, standard as points, accelerated as histogram with error band.
figure, axes = plt.subplots(1, 2, figsize=(9, 3.6))
for axis, title, edges, curves in (
        (axes[0], "whole target, 1 site", EDGES, ((standard, "standard Geant4"), (check, "accelerated"))),
        (axes[1], "fiducial volume of 4 t, 1 site", WINDOW_EDGES, ((accelerated, "accelerated"),))):
    width = np.diff(edges)
    centres = 0.5 * (edges[1:] + edges[:-1])
    for run, label in curves:
        values, errors = fmc.histogram(run, "edep", edges, run.select(nsites=1))
        values, errors = values / width, errors / width
        if label.startswith("standard"):
            axis.errorbar(centres, values, yerr=errors, fmt="o", ms=3.5, color="k", label=label)
        else:
            axis.stairs(values, edges, color="#2b6ca3", lw=1.5, label=label)
            axis.fill_between(edges, np.append(values - errors, 0), np.append(values + errors, 0),
                              step="post", color="#2b6ca3", alpha=0.25, lw=0)
    axis.set_title(title, fontsize=10)
    axis.set_xlabel("summed deposit (keV)")
    axis.set_ylabel("events per primary per keV")
    axis.set_yscale("log" if edges is EDGES else "linear")
    axis.legend(frameon=False, fontsize=8)
figure.tight_layout()
figure.savefig(folder / "tutorial.png", dpi=150)
print(f"\nfigure: {folder / 'tutorial.png'}")
