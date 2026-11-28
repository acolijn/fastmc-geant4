#!/usr/bin/env python
"""Step 6 test: scatters in passive materials (edge effects).

Preset "shielded": LXe cylinder of the paper, 5 mm PTFE, 2 cm steel, 50 cm
water. 1 MeV gammas emitted uniformly in the steel. Fiducial volume R = 60 cm,
h = 140 cm. Matched physics (Geant4 standard, kernel without S(x)), sites =
interactions of the primary gamma.

1. Kernel with passive scatters against plain Geant4: must agree.
2. Pure kernel (emission point only) must be lower; the part of the full
   result without passive scatter must equal the pure kernel.
3. No double counting: the same with 10 cm of PTFE.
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
CLASSES = (1, 2, 3)


def campaign(exe, data, directory, tag, extra, n_geant4, n_kernel):
    common = dict(data=data, em="standard", rayleigh=False, energy_MeV=1.0,
                  preset="presets/shielded.mac",
                  source="presets/shielded_source.mac", fv=("cylinder", 60.0, 140.0, 0.0, 0.0, 0.0),
                  extra=extra)
    kernel = dict(mode="kernel", scattering_function=False, nscatter=CLASSES,
                  passive_secondaries=False, **common)
    fmcrun.run(exe, directory / f"{tag}_geant4.h5", mode="analog-gamma", n=n_geant4, seed=21, **common)
    fmcrun.run(exe, directory / f"{tag}_full.h5", n=n_kernel, seed=22, **kernel)
    fmcrun.run(exe, directory / f"{tag}_pure.h5", n=n_kernel, seed=23, passive_scatters=False, **kernel)
    return tuple(fmc.load(directory / f"{tag}_{name}.h5") for name in ("geant4", "full", "pure")) + (
        fmc.read_tables(directory / f"{tag}_full.h5"),)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--exe", required=True)
    parser.add_argument("--data", required=True)
    parser.add_argument("--n-geant4", type=int, default=1500000)
    parser.add_argument("--n-kernel", type=int, default=300000)
    args = parser.parse_args()
    ok = True

    with tempfile.TemporaryDirectory() as directory:
        directory = Path(directory)
        sets = {
            "5 mm PTFE": campaign(args.exe, args.data, directory, "thin", (), args.n_geant4, args.n_kernel),
            "10 cm PTFE": campaign(args.exe, args.data, directory, "thick",
                                   ("/detector/ptfeThickness 10 cm",), args.n_geant4, args.n_kernel),
        }

    for label, (geant4, full, pure, tables) in sets.items():
        print(f"\n### {label}: events per primary, 1 MeV gammas from the steel\n")
        print("| interactions in FV | plain Geant4 | kernel with passive scatters | ratio | difference / error | "
              "pure kernel | pure / Geant4 | share with passive scatter |")
        print("| --- | --- | --- | --- | --- | --- | --- | --- |")
        for k in CLASSES:
            g = fmc.score(geant4, geant4.select(nsites=k))
            f = fmc.score(full, full.select(nsites=k))
            p = fmc.score(pure, pure.select(nsites=k))
            direct = fmc.score(full, full.select(nsites=k, extra=full.events.npassive.values == 0))
            pull = fmc.compare(f, g)
            ratio = f["rate"] / g["rate"]
            error = ratio * np.hypot(f["error"] / f["rate"], g["error"] / g["rate"])
            print(f"| {k} | {g['rate']:.4e} ± {g['error']:.1e} | {f['rate']:.4e} ± {f['error']:.1e} | "
                  f"{ratio:.3f} ± {error:.3f} | {pull:+.2f} | {p['rate']:.4e} ± {p['error']:.1e} | "
                  f"{p['rate'] / g['rate']:.3f} | {1 - direct['rate'] / f['rate']:.3f} |")
            ok &= abs(pull) < MAX_PULL
            ok &= p["rate"] < g["rate"] - 3 * np.hypot(p["error"], g["error"])
            ok &= abs(fmc.compare(direct, p)) < MAX_PULL
        g = fmc.score(geant4, geant4.select(nsites=1, edep=(0, 250)))
        f = fmc.score(full, full.select(nsites=1, edep=(0, 250)))
        print(f"\n1 interaction, below 250 keV: plain Geant4 {g['rate']:.3e} ± {g['error']:.1e}, "
              f"kernel {f['rate']:.3e} ± {f['error']:.1e}, difference / error {fmc.compare(f, g):+.2f}")
        ok &= abs(fmc.compare(f, g)) < MAX_PULL

        events, sites, path, meta = tables
        print(f"path table: {len(path)} scatters for {int((events.npassive > 0).sum())} events with a "
              f"passive scatter; by material: {path.material.value_counts().to_dict()}")
        ok &= len(path) == int(events.npassive.sum()) and len(path) > 0
        ok &= set(path.material) <= {"G4_STAINLESS-STEEL", "G4_TEFLON", "G4_WATER"}
        ok &= set(events.volume0) == {"InnerVessel"}
        print(f"kernel calls per primary: {meta['kernel_calls'] / meta['primaries'] / len(CLASSES):.2f}")

    print("\nPASS" if ok else "\nFAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
