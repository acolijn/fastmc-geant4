#!/usr/bin/env python
"""Cross-sections of Geant4 stored with every run (group "physics" of the output).

1. Values. The optical depth of a chord of xenon from the kernel (p2 of a
   pencil beam, which uses the attenuation of the Geant4 tracking) against the
   stored table at the same energy times the chord length: gammas at 1 MeV
   (photoelectric + Compton + pair) and neutrons at 1 MeV (all processes).
2. Every run mode writes the tables: kernel and plain Geant4.
3. The three file formats hold the same numbers; the materials of the
   geometry are all there.
"""

import argparse
import math
import sys
import tempfile
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "analysis"))
import fmc  # noqa: E402
import fmcrun  # noqa: E402

CHORD = 2.0 * math.sqrt(65.0**2 - 64.23**2)  # cm, see beam_chord.mac


def at(table, material, processes, energy):
    """Sum of the curves of a material at a grid energy (1/cm)."""
    index = int(np.argmin(np.abs(np.log(table["energy"] / energy))))
    assert abs(table["energy"][index] / energy - 1.0) < 1e-9, "energy is not on the grid"
    curves = table["materials"][material]["curves"]
    return sum(float(curves[p][index]) for p in (processes or curves))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--exe", required=True)
    parser.add_argument("--data", required=True)
    parser.add_argument("--formats", nargs="+", default=["csv", "h5", "root"],
                        help="output formats this build can write (ROOT only with FMC_WITH_ROOT)")
    args = parser.parse_args()
    # The plain Geant4 deposits run goes to ROOT when the build has it, else to a second HDF5 file.
    deposits = "s.root" if "root" in args.formats else "s_deposits.h5"
    ok = True
    beam = str(Path(__file__).resolve().parent / "beam_chord.mac")

    def report(passed, text):
        nonlocal ok
        print(f"{'pass' if passed else 'FAIL'}  {text}")
        ok &= bool(passed)

    with tempfile.TemporaryDirectory() as directory:
        directory = Path(directory)
        chord = dict(data=args.data, mode="kernel", fv=("volume", "Target"), source=beam,
                     energy_MeV=1.0, n=200, follow_out="none", neutron_secondaries=False)
        fmcrun.run(args.exe, directory / "gamma.h5", seed=111, **chord)
        fmcrun.run(args.exe, directory / "neutron.h5", seed=112, particle="neutron", **chord)
        tau_gamma = -math.log(1.0 - float(fmc.read_tables(directory / "gamma.h5")[0].p2.iloc[0]))
        tau_neutron = -math.log(1.0 - float(fmc.read_tables(directory / "neutron.h5")[0].p2.iloc[0]))
        physics = fmc.read_physics(directory / "gamma.h5")

        shielded = dict(data=args.data, preset="presets/shielded.mac",
                        source="presets/shielded_source.mac", energy_MeV=1.0, n=500,
                        fv=("cylinder", 60.0, 140.0, 0, 0, 0))
        times = {}
        times["kernel"] = fmcrun.run(args.exe, directory / "s.h5", mode="kernel", seed=113, **shielded)
        fmcrun.run(args.exe, directory / deposits, mode="analog-deposits", seed=114, **shielded)
        fmcrun.run(args.exe, directory / "s.csv", mode="analog-gamma", seed=115, **shielded)
        tables = {name: fmc.read_physics(directory / file)
                  for name, file in (("h5", "s.h5"), ("deposits", deposits), ("csv", "s.csv"))}

    # 1. values
    table = at(physics["gamma"], "LXe", ("phot", "compt", "conv"), 1.0) * CHORD
    report(abs(table / tau_gamma - 1.0) < 2e-3,
           f"gammas, 1 MeV, xenon: kernel optical depth of the chord {tau_gamma:.5f}, "
           f"stored table {table:.5f}")
    table = at(physics["neutron"], "LXe", None, 1.0) * CHORD
    report(abs(table / tau_neutron - 1.0) < 2e-3,
           f"neutrons, 1 MeV, xenon: kernel optical depth of the chord {tau_neutron:.5f}, "
           f"stored table {table:.5f}")
    gamma, neutron = physics["gamma"], physics["neutron"]
    report(len(gamma["energy"]) > 800 and len(neutron["energy"]) > 1000
           and set(gamma["materials"]["LXe"]["curves"]) == {"phot", "compt", "conv", "Rayl"}
           and {"hadElastic", "neutronInelastic", "nCapture"} <= set(neutron["materials"]["LXe"]["curves"]),
           f"grids: {len(gamma['energy'])} gamma energies {gamma['energy'][0]:g} to "
           f"{gamma['energy'][-1]:g} MeV, {len(neutron['energy'])} neutron energies "
           f"{neutron['energy'][0]:g} to {neutron['energy'][-1]:g} MeV; neutron processes "
           f"{sorted(neutron['materials']['LXe']['curves'])}")

    # 2. and 3.
    report(all(t is not None for t in tables.values()),
           f"kernel (HDF5), plain Geant4 deposits ({deposits}) and plain Geant4 gamma mode (CSV) "
           "all hold the tables")
    if all(t is not None for t in tables.values()):
        materials = set(tables["h5"]["gamma"]["materials"])
        report({"LXe", "G4_TEFLON", "G4_STAINLESS-STEEL", "G4_WATER"} <= materials,
               f"materials of the shielded geometry: {sorted(materials)}")
        worst = 0.0
        for other in ("deposits", "csv"):
            for particle in ("gamma", "neutron"):
                for material, entry in tables["h5"][particle]["materials"].items():
                    for process, values in entry["curves"].items():
                        b = tables[other][particle]["materials"][material]["curves"][process]
                        scale = np.maximum(np.abs(values), 1e-30)
                        worst = max(worst, float(np.max(np.abs(values - b) / scale)))
        report(worst < 1e-6, f"the three formats agree (largest relative difference {worst:.1e})")
    print(f"kernel run of 500 primaries in the shielded geometry, tables included: "
          f"{times['kernel']:.1f} s wall time")

    print("\nPASS" if ok else "\nFAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
