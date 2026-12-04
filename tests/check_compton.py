#!/usr/bin/env python
"""Step 1 test: Compton sampling of fastmc against an independent numpy calculation.

Runs the C++ program test_compton and checks:
  1. window probabilities, accurate grid, against the fine-grid reference (1 %)
  2. window probabilities, python grid, against the Python FastMC procedure
  3. interpolation between energy tables against tables built at the exact energy (0.2 %)
  4. integrated cross-section against the NIST XCOM incoherent cross-section (2 %)
  5. sampled deposit spectra against the expected spectra (chi-square)

Exit code 0 if all checks pass.
"""

import argparse
import os
import subprocess
import sys
from collections import defaultdict

import numpy as np

import reference as ref

XENON_MASS = 131.293  # g/mol


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--exe", required=True)
    parser.add_argument("--data", required=True)
    args = parser.parse_args()

    output = subprocess.run([os.path.abspath(args.exe)], check=True, capture_output=True, text=True,
                            env={**os.environ, "FASTMC_DATA": os.path.abspath(args.data)}).stdout
    records = defaultdict(list)
    for line in output.splitlines():
        fields = line.split(",")
        records[fields[0]].append(fields[1:])

    x_table, s_table = ref.load_scattering_function()
    xcom = ref.load_xcom(args.data)
    references = {}
    pythons = {}

    def reference(energy):
        if energy not in references:
            references[energy] = ref.Reference(energy, x_table, s_table)
        return references[energy]

    def python(energy):
        if energy not in pythons:
            pythons[energy] = ref.PythonFastMC(energy, x_table, s_table)
        return pythons[energy]

    failures = []

    def check(condition, message):
        if not condition:
            failures.append(message)

    # 1 and 2: window probabilities
    print("\nWindow probability P(deposit < T), per scatter")
    print(f"{'E/MeV':>6} {'T/keV':>6} {'fastmc':>11} {'reference':>11} {'ratio':>7}   "
          f"{'fastmc py':>11} {'Python':>11} {'ratio':>7}   {'py grid/ref':>11}")
    table = defaultdict(dict)
    for grid, energy, low, high, probability in records["window"]:
        table[(float(energy), float(high))][grid] = float(probability)
    for (energy, high), values in sorted(table.items()):
        expected = float(reference(energy).window(0.0, high))
        expected_python = float(python(energy).window(0.0, high))
        ratio = values["accurate"] / expected
        ratio_python = values["python"] / expected_python if expected_python > 0 else float("nan")
        print(f"{energy:6.2f} {high * 1e3:6.0f} {values['accurate']:11.4e} {expected:11.4e} "
              f"{ratio:7.4f}   {values['python']:11.4e} {expected_python:11.4e} "
              f"{ratio_python:7.4f}   {expected_python / expected:11.4f}")
        check(abs(ratio - 1.0) < 0.01, f"window accurate E={energy} T={high}: ratio {ratio:.4f}")
        check(abs(values["python"] - expected_python) < 0.01 * expected_python + 1e-5,
              f"window python E={energy} T={high}: {values['python']:.4e} vs {expected_python:.4e}")

    # 3: interpolation in energy
    worst = 0.0
    for grid, energy, low, high, tabulated, exact in records["interp"]:
        tabulated, exact = float(tabulated), float(exact)
        deviation = abs(tabulated / exact - 1.0) if exact > 0 else abs(tabulated)
        if grid == "accurate":
            worst = max(worst, deviation)
            check(deviation < 2e-3, f"energy interpolation E={energy} [{low},{high}]: {deviation:.2e}")
    print(f"\nEnergy interpolation, accurate grid: largest relative deviation {worst:.2e}")

    # 4: integrated cross-section against XCOM
    print("\nIntegrated Compton cross-section against NIST XCOM incoherent")
    print(f"{'E/MeV':>6} {'fastmc cm2/g':>13} {'XCOM cm2/g':>11} {'ratio':>7}")
    for energy, barn in records["xs"]:
        energy, barn = float(energy), float(barn)
        value = barn * ref.AVOGADRO / XENON_MASS
        expected = float(np.interp(energy, xcom[:, 0], xcom[:, 2]))
        print(f"{energy:6.2f} {value:13.5e} {expected:11.5e} {value / expected:7.4f}")
        check(abs(value / expected - 1.0) < 0.02, f"cross-section E={energy}: {value / expected:.4f}")

    # 5: sampled spectra
    print("\nSampled deposit spectra, chi-square against the expected spectrum")
    print(f"{'grid':>9} {'E/MeV':>6} {'window/keV':>14} {'chi2/ndf':>9} {'ndf':>4}")
    histograms = defaultdict(list)
    for grid, energy, low, high, _, edge_low, edge_high, count in records["hist"]:
        histograms[(grid, float(energy), float(low), float(high))].append(
            (float(edge_low), float(edge_high), int(count)))
    for (grid, energy, low, high), bins in sorted(histograms.items()):
        edges_low = np.array([b[0] for b in bins])
        edges_high = np.array([b[1] for b in bins])
        counts = np.array([b[2] for b in bins], dtype=float)
        model = reference(energy) if grid == "accurate" else python(energy)
        upper = np.inf if high < 0 else high
        window = model.below(min(upper, energy)) - model.below(low)
        probability = (model.below(edges_high) - model.below(edges_low)) / window
        expected = probability * counts.sum()
        use = expected > 10
        chi2 = float(np.sum((counts[use] - expected[use]) ** 2 / expected[use]))
        ndf = int(use.sum()) - 1
        label = f"{low * 1e3:.0f}-" + ("inf" if high < 0 else f"{high * 1e3:.0f}")
        print(f"{grid:>9} {energy:6.2f} {label:>14} {chi2 / ndf:9.2f} {ndf:4d}")
        check(chi2 / ndf < 1.5, f"spectrum {grid} E={energy} window {label}: chi2/ndf {chi2 / ndf:.2f}")

    print()
    if failures:
        print("FAILED:")
        for failure in failures:
            print("  " + failure)
        return 1
    print("All Compton checks passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
