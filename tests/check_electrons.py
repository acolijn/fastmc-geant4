#!/usr/bin/env python
"""Step 5c test: electrons and positrons of the forced interactions followed by Geant4.

Large fiducial volume (R = 62 cm, h = 144 cm) in the LXe cylinder of the paper.

1. Option on with a threshold above the source energy: output identical to the option off.
2. 2.6 MeV gammas: kernel with the option on against plain Geant4 with real
   deposits (Livermore, Rayleigh off), total rate in three windows. The same
   with the option off is printed: it shows the size of the effect.
3. 1 MeV, window 0 to 250 keV, same seed: the option changes the rate by less than 3 %
   and never increases it.
4. A followed event never has more energy than the kernel gave it.
"""

import argparse
import sys
import tempfile
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "analysis"))
import fmc  # noqa: E402
import fmcrun  # noqa: E402

FV = ("cylinder", 62.0, 144.0, 0.0, 0.0, 0.0)
WINDOWS = [(2580.0, 2650.0, "full energy"), (1000.0, 2000.0, "1 to 2 MeV"), (0.0, 2650.0, "all")]
TOLERANCE = 0.03
MAX_PULL = 3.5


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--exe", required=True)
    parser.add_argument("--data", required=True)
    parser.add_argument("--n-geant4", type=int, default=400000)
    parser.add_argument("--n-kernel", type=int, default=60000)
    args = parser.parse_args()
    ok = True
    classes = (1, 2, 3, 4, 5, 6, 7, 8, 9, 10)

    with tempfile.TemporaryDirectory() as directory:
        directory = Path(directory)
        kernel = dict(data=args.data, mode="kernel", fv=FV, doppler=True)
        fmcrun.run(args.exe, directory / "id_off.h5", n=20000, seed=3, energy_MeV=1.0,
                   nscatter=(1, 2), **kernel)
        fmcrun.run(args.exe, directory / "id_on.h5", n=20000, seed=3, energy_MeV=1.0,
                   nscatter=(1, 2), track_electrons=True, electron_threshold_keV=1e5, **kernel)
        a, b = fmc.read_tables(directory / "id_off.h5"), fmc.read_tables(directory / "id_on.h5")
        identical = all(len(x) == len(y) and bool(np.array_equal(x.select_dtypes("number").values,
                                                                 y.select_dtypes("number").values))
                        for x, y in zip(a[:2], b[:2]))
        print(f"{'pass' if identical else 'FAIL'}  threshold above the source energy: output identical "
              f"({len(a[0])} events)")
        ok &= identical

        fmcrun.run(args.exe, directory / "geant4.h5", data=args.data, mode="analog-deposits",
                   em="livermore", rayleigh=False, fv=FV, energy_MeV=2.6, n=args.n_geant4, seed=11)
        fmcrun.run(args.exe, directory / "on.h5", energy_MeV=2.6, n=args.n_kernel, seed=12,
                   nscatter=classes, track_electrons=True, **kernel)
        fmcrun.run(args.exe, directory / "off.h5", energy_MeV=2.6, n=args.n_kernel, seed=13,
                   nscatter=classes, **kernel)
        fmcrun.run(args.exe, directory / "w_on.h5", energy_MeV=1.0, n=3 * args.n_kernel, seed=14,
                   nscatter=(1, 2), window_keV=(0, 250), track_electrons=True, **kernel)
        fmcrun.run(args.exe, directory / "w_off.h5", energy_MeV=1.0, n=3 * args.n_kernel, seed=14,
                   nscatter=(1, 2), window_keV=(0, 250), **kernel)
        geant4, on, off = (fmc.load(directory / f"{name}.h5") for name in ("geant4", "on", "off"))
        w_on, w_off = fmc.load(directory / "w_on.h5"), fmc.load(directory / "w_off.h5")

    print(f"\n2.6 MeV, plain Geant4 {geant4.primaries} primaries, kernel {on.primaries} primaries, "
          f"up to {classes[-1]} interactions\n")
    print("| Summed deposit | plain Geant4 | kernel, electrons followed | ratio | "
          "kernel, deposits local | ratio |")
    print("| --- | --- | --- | --- | --- | --- |")
    for low, high, label in WINDOWS:
        g = fmc.score(geant4, geant4.select(edep=(low, high)))
        a = fmc.score(on, on.select(edep=(low, high)))
        b = fmc.score(off, off.select(edep=(low, high)))

        def ratio(x):
            value = x["rate"] / g["rate"]
            return value, value * np.hypot(x["error"] / x["rate"], g["error"] / g["rate"])

        ra, ea = ratio(a)
        rb, eb = ratio(b)
        print(f"| {label} | {g['rate']:.4e} ± {g['error']:.1e} | {a['rate']:.4e} ± {a['error']:.1e} | "
              f"{ra:.3f} ± {ea:.3f} | {b['rate']:.4e} ± {b['error']:.1e} | {rb:.3f} ± {eb:.3f} |")
        ok &= abs(ra - 1.0) < TOLERANCE + 3.0 * ea

    single_g = fmc.score(geant4, geant4.select(nsites=1, edep=(2580.0, 2650.0)))
    single_a = fmc.score(on, on.select(nsites=1, edep=(2580.0, 2650.0)))
    print(f"\nsingle-site events at full energy: plain Geant4 {single_g['rate']:.4e} ± {single_g['error']:.1e}, "
          f"kernel with electrons followed {single_a['rate']:.4e} ± {single_a['error']:.1e}")

    followed = on.events[on.events.tracked == 1]
    print(f"\nfollowed events: {len(followed)} of {len(on.events)}; "
          f"largest (deposit - kernel deposit) {float((followed.edep - followed.edep_kernel).max()):.2e} keV; "
          f"mean loss {float((followed.edep_kernel - followed.edep).mean()):.1f} keV")
    ok &= len(followed) > 0 and float((followed.edep - followed.edep_kernel).max()) < 1e-3

    # Same seed: the kernel makes the same events in both runs, so the two
    # rates differ only by what the tracking of the electrons changes.
    a, b = fmc.score(w_on), fmc.score(w_off)
    print(f"\n1 MeV, 0 to 250 keV, same seed: electrons followed {a['rate']:.5e}, local {b['rate']:.5e}, "
          f"ratio {a['rate'] / b['rate']:.4f}; events {a['events']} and {b['events']}")
    ok &= 0.97 < a["rate"] / b["rate"] <= 1.0 + 1e-9

    print("\nPASS" if ok else "\nFAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
