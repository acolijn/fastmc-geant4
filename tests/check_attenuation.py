#!/usr/bin/env python
"""Step 1 test: gamma attenuation in liquid xenon, Geant4 against NIST XCOM.

Runs the example application with a macro that writes the attenuation
coefficients, and compares the Geant4 total without Rayleigh scattering
(phot + compt + conv) with the XCOM total without coherent scattering.

The comparison is made at the energies of the XCOM table, where the XCOM
values are exact. Between these energies the Python FastMC code interpolates
the coarse XCOM table linearly, which overestimates the attenuation where it
falls steeply; the size of this effect is printed for information.

Passes if Geant4 and XCOM agree within the tolerance from 40 keV to 10 MeV.
"""

import argparse
import os
import subprocess
import sys
import tempfile

import numpy as np

import reference as ref

TOLERANCE = 0.01
E_MIN, E_MAX = 0.04, 10.0


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--exe", required=True)
    parser.add_argument("--macro", required=True)
    parser.add_argument("--data", required=True)
    parser.add_argument("--keep", help="copy the CSV file to this path")
    args = parser.parse_args()
    exe, macro, data = (os.path.abspath(p) for p in (args.exe, args.macro, args.data))
    keep = os.path.abspath(args.keep) if args.keep else None

    with tempfile.TemporaryDirectory() as directory:
        subprocess.run([exe, macro], check=True, cwd=directory, capture_output=True,
                       env={**os.environ, "FASTMC_DATA": data})
        path = os.path.join(directory, "attenuation_LXe.csv")
        with open(path) as handle:
            density = float(handle.readline().split("density")[1].split()[0])
        table = np.loadtxt(path, delimiter=",", skiprows=3)
        if keep:
            with open(path) as source, open(keep, "w") as target:
                target.write(source.read())

    log_energy = np.log(table[:, 0])

    def geant4(column, energy):
        """Geant4 coefficient at an energy, from the fine grid (linear in log E)."""
        return np.interp(np.log(energy), log_energy, table[:, column])

    xcom = ref.load_xcom(data)
    # XCOM columns in cm2/g: 0 E, 2 incoherent, 3 photo, 4+5 pair, 7 total without coherent
    edges = np.isclose(xcom[1:, 0], xcom[:-1, 0])
    at_edge = np.concatenate([[False], edges]) | np.concatenate([edges, [False]])
    rows = xcom[(xcom[:, 0] >= E_MIN) & (xcom[:, 0] <= E_MAX) & ~at_edge]

    print("\nAttenuation coefficient of liquid xenon: Geant4 (Livermore) against NIST XCOM,")
    print(f"at the energies of the XCOM table, density {density} g/cm3")
    print(f"{'E/MeV':>7} {'G4 1/cm':>11} {'XCOM 1/cm':>11} {'total':>7} {'phot':>7} {'compt':>7} "
          f"{'conv':>7}   (ratios Geant4/XCOM)")
    worst, worst_energy = 0.0, 0.0
    for row in rows:
        energy = row[0]
        g4 = {"phot": geant4(1, energy), "compt": geant4(2, energy), "conv": geant4(3, energy)}
        nist = {"phot": row[3] * density, "compt": row[2] * density,
                "conv": (row[4] + row[5]) * density}
        total_g4 = sum(g4.values())
        total_nist = row[7] * density
        ratios = [g4[n] / nist[n] if nist[n] > 0 else float("nan") for n in ("phot", "compt", "conv")]
        print(f"{energy:7.3f} {total_g4:11.4e} {total_nist:11.4e} {total_g4 / total_nist:7.4f} "
              f"{ratios[0]:7.3f} {ratios[1]:7.3f} {ratios[2]:7.3f}")
        deviation = abs(total_g4 / total_nist - 1.0)
        if deviation > worst:
            worst, worst_energy = deviation, energy

    print("\nFor information: linear interpolation of the XCOM table between its energies,")
    print("as in the Python FastMC code, against Geant4")
    print(f"{'E/MeV':>7} {'XCOM linear / Geant4':>21}")
    for energy in [0.07, 0.09, 0.125, 0.175, 0.25, 0.35, 0.7, 0.9, 1.75, 2.6]:
        linear = np.interp(energy, xcom[:, 0], xcom[:, 7]) * density
        total_g4 = geant4(1, energy) + geant4(2, energy) + geant4(3, energy)
        print(f"{energy:7.3f} {linear / total_g4:21.3f}")

    print(f"\nLargest deviation at the XCOM energies between {E_MIN} and {E_MAX} MeV: "
          f"{worst * 100:.2f} % at {worst_energy:.3f} MeV (tolerance {TOLERANCE * 100:.0f} %)")
    if worst > TOLERANCE:
        print("FAILED")
        return 1
    print("Attenuation check passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
