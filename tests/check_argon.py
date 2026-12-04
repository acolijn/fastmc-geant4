#!/usr/bin/env python
"""Technical test of a liquid argon target (/detector/targetElement Ar).

Not a study of argon detectors: it checks that the library works with another
target element, using the cylinder of the paper filled with liquid argon.

1. Gammas, full kernel (scattering function S(x) of argon from G4EMLOW, shell
   binding and Doppler broadening): the run uses the material LAr with the argon
   density, gives events, and every weight and weight factor is finite and in range.
2. Neutrons (2 MeV), kernel: events with nuclear recoils.
3. Kernel against plain Geant4 with matched physics in argon (as step5_geant4 for
   xenon: standard electromagnetic physics, no Rayleigh scattering, Klein-Nishina
   without S(x)), 1 MeV gammas, rates of 1 to 3 interactions in a large fiducial
   volume agree within 3.5 standard deviations.
"""

import argparse
import sys
import tempfile
from pathlib import Path

import h5py
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "analysis"))
import fmc  # noqa: E402
import fmcrun  # noqa: E402

MAX_PULL = 3.5
FV = ("cylinder", 62.0, 144.0, 0.0, 0.0, 0.0)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--exe", required=True)
    parser.add_argument("--data", required=True)
    parser.add_argument("--n-geant4", type=int, default=300000)
    parser.add_argument("--n-kernel", type=int, default=60000)
    args = parser.parse_args()
    results = {}
    argon = dict(data=args.data, target_element="Ar")

    with tempfile.TemporaryDirectory() as directory:
        directory = Path(directory)
        # 1. gammas, full kernel
        fmcrun.run(args.exe, directory / "gamma.h5", mode="kernel", energy_MeV=2.615, nscatter=(1, 2, 3),
                   doppler=True, window_keV=(0, 250), n=20000, seed=81, **argon)
        with h5py.File(directory / "gamma.h5") as handle:
            materials = set(handle["physics/gamma"]) - {"energy"}
            density = handle["physics/gamma/LAr"].attrs["density"] if "LAr" in materials else 0.0
        gamma = fmc.load(directory / "gamma.h5").events
        factors = gamma[["p1", "p2", "p3", "p4"]].values
        results["gammas: material LAr of 1.396 g/cm3"] = (
            materials == {"G4_Galactic", "LAr"} and abs(density - 1.396) < 1e-3)
        print(f"materials {sorted(materials)}, density of LAr {density}")
        results["gammas: events, weights finite, factors in (0, 1]"] = (
            len(gamma) > 100 and np.all(np.isfinite(gamma.weight)) and np.all(gamma.weight > 0)
            and np.all((factors > 0) & (factors <= 1)) and gamma.edep.max() <= 250.0)
        print(f"gammas 2.615 MeV in argon, full kernel: {len(gamma)} events")

        # 2. neutrons
        fmcrun.run(args.exe, directory / "neutron.h5", mode="kernel", particle="neutron", energy_MeV=2.0,
                   nscatter=(1, 2), window_keV=(1, 200), follow_out="neutron", n=3000, seed=82, **argon)
        neutron = fmc.load(directory / "neutron.h5").events
        results["neutrons: events with nuclear recoils"] = (
            len(neutron) > 100 and np.all(np.isfinite(neutron.weight)) and (neutron.edep_nr > 0).mean() > 0.9)
        print(f"neutrons 2 MeV in argon, kernel: {len(neutron)} events")

        # 3. kernel against plain Geant4, matched physics
        common = dict(em="standard", rayleigh=False, fv=FV, energy_MeV=1.0, **argon)
        fmcrun.run(args.exe, directory / "geant4.csv", mode="analog-gamma", n=args.n_geant4, seed=83, **common)
        fmcrun.run(args.exe, directory / "kernel.csv", mode="kernel", n=args.n_kernel, seed=84,
                   scattering_function=False, nscatter=(1, 2, 3), **common)
        geant4 = fmc.load(directory / "geant4.csv")
        kernel = fmc.load(directory / "kernel.csv")

    print("\n| interactions | kernel | plain Geant4 | kernel / Geant4 | difference / error |")
    print("| --- | --- | --- | --- | --- |")
    for k in (1, 2, 3):
        a = fmc.score(kernel, kernel.select(nsites=k))
        b = fmc.score(geant4, geant4.select(nsites=k))
        pull = fmc.compare(a, b)
        ratio = a["rate"] / b["rate"]
        error = ratio * np.hypot(a["error"] / a["rate"], b["error"] / b["rate"])
        print(f"| {k} | {a['rate']:.4e} ± {a['error']:.1e} | {b['rate']:.4e} ± {b['error']:.1e} | "
              f"{ratio:.3f} ± {error:.3f} | {pull:+.2f} |")
        results[f"kernel = plain Geant4 in argon, {k} interaction(s)"] = abs(pull) < MAX_PULL

    print()
    for name, ok in results.items():
        print(f"{'PASS' if ok else 'FAIL'}  {name}")
    return 0 if all(results.values()) else 1


if __name__ == "__main__":
    sys.exit(main())
