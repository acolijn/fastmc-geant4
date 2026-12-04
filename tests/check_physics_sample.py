#!/usr/bin/env python
"""/fastmc/physics/sample: final states of Geant4 neutron processes for figures.

1. Elastic scattering on xenon at 1 and 0.1 MeV and on water at 1 MeV: per sample, energy
   conservation (outgoing neutron + recoil = incoming energy) and two-body kinematics (the
   energy of the outgoing neutron follows from its angle and the mass number of the nucleus);
   the largest recoil is 4A/(1+A)^2 E, with A the mass ratio of nucleus and neutron.
2. Inelastic scattering on xenon at 5 MeV: gammas are made; outgoing neutron + recoil + gammas
   exceed the incoming energy in less than 2 % of the samples (Geant4 does not conserve energy
   in every final state of the high-precision data).
3. The run is not touched: a gamma run with the sampling commands gives the same events as
   one without (own random engine).
"""
import argparse
import csv
import math
import subprocess
import sys
import tempfile
from pathlib import Path

PRESET = Path(__file__).resolve().parents[1] / "examples" / "detector"


def read(path):
    with open(path) as handle:
        return list(csv.DictReader(line for line in handle if not line.startswith("#")))


def macro(directory, name, samples):
    lines = ["/control/execute presets/size_xenonnt.mac", "/run/numberOfThreads 1", "/run/initialize"]
    lines += [f"/fastmc/physics/sample neutron {p} {m} {e} MeV {n} {directory / f}" for p, m, e, n, f in samples]
    lines += ["/fastmc/analog/enable true", "/fastmc/analog/mode gamma", "/fastmc/active/add Target",
              "/fastmc/fv/cylinder 57 134 0 0 0 cm", f"/fastmc/output/file {directory / name}",
              "/control/execute presets/size_xenonnt_source_innervessel.mac", "/gps/particle gamma",
              "/gps/energy 2.615 MeV", "/random/setSeeds 11 12", "/run/beamOn 20000"]
    path = directory / f"{name}.mac"
    path.write_text("\n".join(lines) + "\n")
    return path


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--exe", required=True)
    parser.add_argument("--data", default=None)
    args = parser.parse_args()
    ok = True

    def report(passed, text):
        nonlocal ok
        print(f"{'pass' if passed else 'FAIL'}  {text}")
        ok &= bool(passed)

    samples = [("hadElastic", "LXe", 1.0, 20000, "el1.csv"), ("hadElastic", "LXe", 0.1, 20000, "el01.csv"),
               ("hadElastic", "G4_WATER", 1.0, 5000, "water1.csv"),
               ("neutronInelastic", "LXe", 5.0, 3000, "in5.csv")]
    with tempfile.TemporaryDirectory() as directory:
        directory = Path(directory)
        for name, with_samples in (("with.csv", samples), ("without.csv", [])):
            subprocess.run([args.exe, str(macro(directory, name, with_samples))], cwd=PRESET, check=True,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        tables = {f: read(directory / f) for *_, f in samples}
        same = (directory / "with.csv").read_text() == (directory / "without.csv").read_text()

    for process, material, energy, n, name in samples[:3]:
        rows = tables[name]
        worst_energy = worst_kinematics = worst_max = 0.0
        for row in rows:
            a, recoil, out, cos = int(row["A"]), float(row["recoil_keV"]) / 1e3, float(row["neutron_MeV"]), \
                float(row["cos_theta"])
            others = float(row["others_MeV"])   # a proton of hydrogen is not a nucleus with Z > 2
            worst_energy = max(worst_energy, abs(out + recoil + others - energy) / energy)
            if a > 2 and others == 0.0:
                a = a * 931.494 / 939.565   # mass ratio nucleus / neutron (binding neglected)
                sin2 = 1.0 - cos * cos
                expected = energy * ((cos + math.sqrt(a * a - sin2)) / (a + 1)) ** 2
                worst_kinematics = max(worst_kinematics, abs(out - expected) / energy)
                worst_max = max(worst_max, recoil / (4 * a / (1 + a) ** 2 * energy))
        report(len(rows) == n and worst_energy < 1e-3 and worst_kinematics < 2e-3 and worst_max < 1.002,
               f"{process} {material} {energy:g} MeV: {len(rows)} samples; largest relative deviation of "
               f"energy conservation {worst_energy:.1e}, of two-body kinematics {worst_kinematics:.1e}; "
               f"largest recoil / (4A/(1+A)^2 E) = {worst_max:.4f}")
    rows = tables["in5.csv"]
    gammas = sum(int(r["n_gamma"]) > 0 for r in rows) / len(rows)
    # Geant4 (high-precision data) does not conserve energy in every inelastic final state:
    # count the samples in which neutron + recoil + gammas exceed the incoming energy.
    balance = [float(r["neutron_MeV"]) + float(r["recoil_keV"]) / 1e3 + float(r["gamma_sum_MeV"]) - 5.0
               for r in rows]
    above = sum(b > 0.005 for b in balance) / len(rows)
    report(len(rows) == 3000 and gammas > 0.9 and above < 0.02,
           f"neutronInelastic LXe 5 MeV: gammas in {100 * gammas:.1f} % of the samples; neutron + recoil + "
           f"gammas above 5 MeV (by more than 5 keV) in {100 * above:.2f} % (Geant4 final states)")
    report(same, "gamma run with the sampling commands = gamma run without (random sequence not touched)")
    print("\nResult:", "all checks passed" if ok else "FAILED")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
