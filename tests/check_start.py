#!/usr/bin/env python
"""Start rule of the kernel: every gamma of the event, whatever made it.

Co-60 as a radioactive ion at rest in the steel of the preset "shielded"
against the same source written as its two gamma lines (1.173 and 1.332 MeV,
one gamma per event). The gammas of a decay are treated as independent, so the
rate per decay is the sum of the rates of the two gammas:

    rate per decay = (b1 + b2) * rate per gamma of the two-line source

with b1 = 0.9985 and b2 = 0.9998 the gammas per decay. Bremsstrahlung of the
beta (end point 318 keV) adds less than a per mille.

Also: the number of primaries in the file is the number of events (decays),
and the kernel is called for both gammas.
"""

import argparse
import sys
import tempfile
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "analysis"))
import fmc  # noqa: E402
import fmcrun  # noqa: E402

CLASSES = (1, 2, 3)
GAMMAS_PER_DECAY = 0.9985 + 0.9998
MAX_PULL = 3.5


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--exe", required=True)
    parser.add_argument("--data", required=True)
    parser.add_argument("--n", type=int, default=150000)
    args = parser.parse_args()
    ok = True

    with tempfile.TemporaryDirectory() as directory:
        directory = Path(directory)
        common = dict(data=args.data, mode="kernel", em="standard", scattering_function=False,
                      rayleigh=False, preset="presets/shielded.mac",
                      source="presets/shielded_source.mac", fv=("cylinder", 60.0, 140.0, 0.0, 0.0, 0.0),
                      nscatter=CLASSES)
        fmcrun.run(args.exe, directory / "ion.h5", ion=(27, 60), n=args.n, seed=71, **common)
        fmcrun.run(args.exe, directory / "lines.h5", lines=[(1.173228, 1.0), (1.332492, 1.0)],
                   n=2 * args.n, seed=72, **common)
        ion, lines = fmc.load(directory / "ion.h5"), fmc.load(directory / "lines.h5")
        meta = fmc.read_tables(directory / "ion.h5")[3]
        meta_lines = fmc.read_tables(directory / "lines.h5")[3]
        path = fmc.read_tables(directory / "ion.h5")[2]

    print(f"Co-60 as ion: {ion.primaries} decays; as two lines: {lines.primaries} gammas\n")
    print("| interactions in FV | per decay, ion source | (b1 + b2) x per gamma, two lines | ratio | "
          "difference / error |")
    print("| --- | --- | --- | --- | --- |")
    pulls = []
    for k in CLASSES:
        a = fmc.score(ion, ion.select(nsites=k))
        b = fmc.score(lines, lines.select(nsites=k))
        expected, error = GAMMAS_PER_DECAY * b["rate"], GAMMAS_PER_DECAY * b["error"]
        ratio = a["rate"] / expected
        ratio_error = ratio * np.hypot(a["error"] / a["rate"], error / expected)
        pulls.append((a["rate"] - expected) / np.hypot(a["error"], error))
        print(f"| {k} | {a['rate']:.4e} ± {a['error']:.1e} | {expected:.4e} ± {error:.1e} | "
              f"{ratio:.3f} ± {ratio_error:.3f} | {pulls[-1]:+.2f} |")
    pulls = np.array(pulls)
    passed = bool(np.abs(pulls).max() < MAX_PULL)
    print(f"\n{'pass' if passed else 'FAIL'}  rate per decay = sum over the gammas of the decay")
    ok &= passed

    passed = ion.primaries == args.n
    print(f"{'pass' if passed else 'FAIL'}  primaries in the file = number of decays ({ion.primaries})")
    ok &= passed

    calls = meta["kernel_calls"] / args.n / len(CLASSES)
    calls_lines = meta_lines["kernel_calls"] / (2 * args.n) / len(CLASSES)
    ratio = calls / calls_lines
    passed = abs(ratio / GAMMAS_PER_DECAY - 1.0) < 0.02
    print(f"{'pass' if passed else 'FAIL'}  kernel calls per decay and class: {calls:.2f}; per gamma "
          f"of the two-line source: {calls_lines:.2f}; ratio {ratio:.3f} (expected {GAMMAS_PER_DECAY:.3f})")
    ok &= passed
    if len(path):
        print("scatters in passive material by process:",
              path.groupby("process").size().sort_values(ascending=False).to_dict())

    print("\nPASS" if ok else "\nFAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
