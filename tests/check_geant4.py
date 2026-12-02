#!/usr/bin/env python
"""Step 5 test: the kernel against plain Geant4 with matched physics.

Short version for the automated tests, in a fiducial volume large enough for
plain Geant4 to have events (R = 62 cm, h = 144 cm in the LXe cylinder of the
paper, 1 MeV gammas). The comparison in the selection of the paper needs 10^8
and more Geant4 primaries and is run separately (see the Validation page of the documentation).

Matched physics: Geant4 standard electromagnetic physics (free Klein-Nishina
Compton scattering), Rayleigh scattering switched off, sites = interactions of the
primary gamma. Kernel: cross-sections of that physics list, Klein-Nishina
without the scattering function. Any significant difference is a bug.

Also checked: the plain Geant4 mode with real, clustered deposits runs and
gives sensible events; the error and c^2 of analysis/fmc.py.
"""

import argparse
import sys
import tempfile
from pathlib import Path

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
    parser.add_argument("--n-geant4", type=int, default=2000000)
    parser.add_argument("--n-kernel", type=int, default=500000)
    args = parser.parse_args()
    ok = True

    with tempfile.TemporaryDirectory() as directory:
        directory = Path(directory)
        common = dict(data=args.data, em="standard", rayleigh=False, fv=FV, energy_MeV=1.0)
        fmcrun.run(args.exe, directory / "geant4.csv", mode="analog-gamma", n=args.n_geant4,
                   seed=11, **common)
        fmcrun.run(args.exe, directory / "kernel.csv", mode="kernel", n=args.n_kernel, seed=22,
                   scattering_function=False, nscatter=(1, 2, 3, 4), **common)
        fmcrun.run(args.exe, directory / "kernel_window.csv", mode="kernel", n=args.n_kernel,
                   seed=33, scattering_function=False, nscatter=(1, 2), window_keV=(0, 250),
                   **common)
        fmcrun.run(args.exe, directory / "deposits.csv", mode="analog-deposits", n=100000, seed=44,
                   data=args.data, em="livermore", fv=FV, energy_MeV=1.0)
        geant4 = fmc.load(directory / "geant4.csv")
        kernel = fmc.load(directory / "kernel.csv")
        window = fmc.load(directory / "kernel_window.csv")
        deposits = fmc.load(directory / "deposits.csv")

    print(f"plain Geant4 (standard physics, gamma interactions): {geant4.primaries} primaries")
    print(f"kernel (Klein-Nishina without S(x)): {kernel.primaries} primaries\n")
    print("| Selection | interactions | kernel | plain Geant4 | kernel / Geant4 | difference / error |")
    print("| --- | --- | --- | --- | --- | --- |")
    pulls = []

    def row(label, k, a, b):
        nonlocal ok
        pull = fmc.compare(a, b)
        pulls.append(pull)
        ratio = a["rate"] / b["rate"]
        error = ratio * np.hypot(a["error"] / a["rate"], b["error"] / b["rate"])
        print(f"| {label} | {k} | {a['rate']:.4e} ± {a['error']:.1e} | {b['rate']:.4e} ± {b['error']:.1e} | "
              f"{ratio:.3f} ± {error:.3f} | {pull:+.2f} |")
        ok &= abs(pull) < MAX_PULL

    for k in (1, 2, 3, 4):
        row("all deposits", k, fmc.score(kernel, kernel.select(nsites=k)),
            fmc.score(geant4, geant4.select(nsites=k)))
    for k in (1, 2):
        row("below 250 keV, sampled in window", k, fmc.score(window, window.select(nsites=k)),
            fmc.score(geant4, geant4.select(nsites=k, edep=(0, 250))))
    for k in (1, 2, 3):
        row("full energy", k, fmc.score(kernel, kernel.select(nsites=k, edep=(999.9, 1e9))),
            fmc.score(geant4, geant4.select(nsites=k, edep=(999.9, 1e9))))
    pulls = np.array(pulls)
    print(f"\n{len(pulls)} comparisons: mean of difference / error {pulls.mean():+.2f}, "
          f"root mean square {np.sqrt((pulls**2).mean()):.2f}")
    ok &= np.sqrt((pulls**2).mean()) < 2.0

    # Plain Monte Carlo: c^2 from the scores equals (1 - R) / R.
    plain = fmc.score(geant4, geant4.select(nsites=2))
    expected = fmc.c2_plain(plain["rate"])
    print(f"\nplain Geant4, 2 interactions: c^2 from scores {plain['c2']:.4f}, (1 - R)/R = {expected:.4f}")
    ok &= abs(plain["c2"] / expected - 1.0) < 1e-6

    fast = fmc.score(window, window.select(nsites=1))
    value, error = fmc.alpha(fast)
    print(f"kernel, 1 interaction below 250 keV in this large FV: c^2 = {fast['c2']:.1f}, "
          f"acceleration factor {value:.0f} ± {error:.0f}, VOV {fast['vov']:.1e}, "
          f"weight efficiency {fast['weight_efficiency']:.3f}")
    ok &= value > 1.0

    # Real deposits, clustered.
    e = deposits.events
    print(f"\nplain Geant4 with real deposits (Livermore): {deposits.primaries} primaries, "
          f"{len(e)} events, sites per event {e.nsites.mean():.2f}, "
          f"largest summed deposit {e.edep.max():.1f} keV")
    ok &= len(e) > 1000 and e.edep.max() < 1000.5 and bool((e.weight == 1.0).all())
    gamma_rate = fmc.score(geant4)["rate"]
    deposit_rate = fmc.score(deposits)["rate"]
    print(f"events per primary: real deposits {deposit_rate:.4f}, gamma interactions {gamma_rate:.4f}")
    ok &= abs(deposit_rate / gamma_rate - 1.0) < 0.15

    print("\nPASS" if ok else "\nFAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
