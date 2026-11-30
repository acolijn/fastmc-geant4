#!/usr/bin/env python
"""Numbers and spectra of the paper runs, from the summaries of the runs in the run list.

    python collect.py OUT_FOLDER [--store stbc]

Finds the runs of the plan by their label (the name starts with "<label> |"), takes the run
document and summary file of each through the store (as the dashboard does) and writes
OUT_FOLDER/results.json (per pair and class: rates, ratio, acceleration factors, CPU time,
run identities, git hashes) and OUT_FOLDER/spectra.npz (summed deposit per class).
Nothing is simulated here.
"""
import argparse
import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "webapp"), str(ROOT / "analysis"), str(Path(__file__).resolve().parent)]
import fmcstore  # noqa: E402
import stores  # noqa: E402

KEPT = {"V1": "000017", "V2": "000020", "V3": "000018", "V4": "000021", "R1": "000019", "R2": "000022",
        "R3": "000025"}
# reference (plain Geant4) and the kernel runs compared with it
PAIRS = {"V1": ["V2"], "V3": ["V4"], "R1": ["R2", "R3", "R4"], "X1": ["X2", "X5"], "X3": ["X4", "X6"],
         "S1": ["S2", "S5"], "S3": ["S4"], "N1": ["N2"], "N3": ["N4"], "N5": ["N6", "N7"],
         # full spectra without window (1 MeV); P4 is the windowed kernel run of the same source
         "W5": ["W6"], "W7": ["W8", "P4"]}
ALONE = ["X2", "N2", "N4", "N6"] + [f"P{i}" for i in range(1, 9)] + [f"Z{i}" for i in range(1, 7)] + \
        [f"F{i}" for i in range(1, 13)]
CLASSES = (1, 2, 3, -2)


def label_bin(labels):
    """Spectra of the figures in 10 keV bins (gammas), 5 keV (full spectra W, regrouped by the
    figure so that the full-energy peak is not on a bin edge) or 2 keV (neutrons); none for scans."""
    return labels[0] in PAIRS


def window(label):
    if label in ("W5", "W7"):
        return (0.0, 1100.0)
    return (1.0, 100.0) if label[0] in "N" or label in ("P7", "P8", "Z4", "Z5", "Z6", "F9", "F10", "F11",
                                                          "F12") else (0.0, 250.0)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("out")
    parser.add_argument("--store", default="stbc")
    args = parser.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    client = stores.clients()[0][args.store]
    rows = client.list()
    numbers = dict(KEPT)
    for row in rows:
        label = row["name"].split(" |")[0].strip()
        if " | " in row["name"] and "paper-v1" in row.get("tags", []) and label not in KEPT:
            if row["state"] in ("done", "incomplete"):
                numbers[label] = row["number"]
    folders, runs = {}, {}
    for label, number in numbers.items():
        try:
            folders[label] = client.summary_folder(number)
        except stores.StoreError as error:
            print(label, "skipped:", error)
            continue
        document = json.loads((Path(folders[label]) / "run.json").read_text())
        results = document.get("results") or {}
        runs[label] = dict(id=document["identity"]["id"], name=document["identity"]["name"],
                           git_hash=(document["provenance"].get("git_hash") or "")[:7],
                           primaries=results.get("primaries"), cpu_per_primary_s=results.get("cpu_per_primary_s"),
                           state=document["execution"]["state"])
    spectra, table = {}, dict(runs=runs, pairs={}, alone={})

    def compare(labels, nsites, low, high):
        return fmcstore.compare([folders[label] for label in labels], nsites=nsites, low=low, high=high, bin=(2 if labels[0][0] == 'N' else 5 if labels[0][0] == 'W' else 10) if label_bin(labels) else None)

    for reference, kernels in PAIRS.items():
        present = [label for label in kernels if label in folders]
        if reference not in folders or not present:
            continue
        low, high = window(reference)
        entry = {}
        for k in CLASSES:
            result = compare([reference, *present], k, low, high)
            entry[str(k)] = [{key: row.get(key) for key in ("id", "rate", "error", "ratio", "ratio_error", "pull",
                                                            "alpha", "c2", "cpu_per_primary_s")}
                             for row in result["runs"]]
            for label, row in zip([reference, *present], result["runs"]):
                spectra[f"{label}_{k}"] = np.array(row["values"], dtype=float)
                spectra[f"{label}_{k}_error"] = np.array(row["errors"], dtype=float)
            spectra[f"edges_{reference}"] = np.array(result["edges"],
                                                     dtype=float)
        table["pairs"][reference] = entry
    for label in ALONE:
        if label not in folders:
            continue
        low, high = window(label)
        entry = {}
        for k in CLASSES:
            # A run compared with itself: the acceleration factor from its own rate.
            row = compare([label, label], k, low, high)["runs"][0]
            entry[str(k)] = {key: row.get(key) for key in ("rate", "error", "alpha", "c2")}
        table["alone"][label] = entry
    (out / "results.json").write_text(json.dumps(table, indent=1, default=float))
    np.savez(out / "spectra.npz", **spectra)
    print(f"{len(runs)} runs, {len(table['pairs'])} pairs, {len(table['alone'])} alone -> {out}")


if __name__ == "__main__":
    sys.exit(main())
