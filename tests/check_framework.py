#!/usr/bin/env python
"""Framework pieces (items F7, F8, F9): analysis volume, cryostat preset, sources.

1. Sampling volume larger than the analysis volume. Kernel with the fiducial
   volume R = 62 cm, h = 144 cm, events selected with all sites inside
   R = 57 cm, h = 134 cm, against the kernel run directly with the smaller
   volume. Equal rates; the price in statistics is printed.
2. Preset "cryostat" (PTFE, LXe skin, double titanium vessel with vacuum gap,
   water): a neutron run with outgoing neutron followed and companions on, and
   a gamma run from the PTFE, work and give events; the path table names the
   layers.
3. Source with an energy spectrum from a file.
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


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--exe", required=True)
    parser.add_argument("--data", required=True)
    parser.add_argument("--n", type=int, default=300000)
    args = parser.parse_args()
    ok = True

    def report(passed, text):
        nonlocal ok
        print(f"{'pass' if passed else 'FAIL'}  {text}")
        ok &= bool(passed)

    with tempfile.TemporaryDirectory() as directory:
        directory = Path(directory)
        base = dict(data=args.data)

        # 1. sampling and analysis volume
        matched = dict(mode="kernel", em="standard", scattering_function=False, energy_MeV=1.0,
                       nscatter=(1, 2), window_keV=(0, 250), n=args.n, **base)
        fmcrun.run(args.exe, directory / "large.h5", fv=("cylinder", 62.0, 144.0, 0, 0, 0), seed=101,
                   **matched)
        fmcrun.run(args.exe, directory / "small.h5", fv=("cylinder", 57.0, 134.0, 0, 0, 0), seed=102,
                   **matched)
        large, small = fmc.load(directory / "large.h5"), fmc.load(directory / "small.h5")

        # 2. cryostat
        cryostat = dict(preset="presets/cryostat.mac", active=("LXe", "LXeSkin"),
                        fv=("cylinder", 55.0, 130.0, 0, 0, 0), mode="kernel", companions=True,
                        cluster_sites=True, **base)
        fmcrun.run(args.exe, directory / "c_n.h5", particle="neutron", energy_MeV=2.0,
                   source="presets/cryostat_source_innervessel.mac", n=max(2000, args.n // 100),
                   nscatter=(1, 2), seed=103, **cryostat)
        fmcrun.run(args.exe, directory / "c_g.h5", energy_MeV=1.0,
                   source="presets/cryostat_source_ptfe.mac", n=max(5000, args.n // 30),
                   nscatter=(1, 2), seed=104, **cryostat)
        c_n, c_g = fmc.load(directory / "c_n.h5"), fmc.load(directory / "c_g.h5")
        path = fmc.read_tables(directory / "c_n.h5")[2]

        # 3. spectrum
        (directory / "spectrum.txt").write_text("1.0 1.0\n3.0 1.0\n")
        fmcrun.run(args.exe, directory / "spectrum.h5", particle="neutron",
                   spectrum=directory / "spectrum.txt", mode="kernel",
                   fv=("cylinder", 62.0, 144.0, 0, 0, 0), follow_out="none",
                   neutron_secondaries=False, n=20000, seed=105, **base)
        spectrum = fmc.read_tables(directory / "spectrum.h5")[0]

    # 1.
    print("Analysis volume R = 57 cm, h = 134 cm; 1 MeV gammas, deposit 0 to 250 keV\n")
    print("| interactions | sampled in R 62, h 144, selected | sampled directly | ratio | "
          "difference / error | c² selected / c² direct |")
    print("| --- | --- | --- | --- | --- | --- |")
    inside = fmc.inside_cylinder(large, 57.0, 134.0)
    for k in (1, 2):
        a = fmc.score(large, large.select(nsites=k, extra=inside))
        b = fmc.score(small, small.select(nsites=k))
        pull = fmc.compare(a, b)
        ratio = a["rate"] / b["rate"]
        error = ratio * np.hypot(a["error"] / a["rate"], b["error"] / b["rate"])
        print(f"| {k} | {a['rate']:.4e} ± {a['error']:.1e} | {b['rate']:.4e} ± {b['error']:.1e} | "
              f"{ratio:.3f} ± {error:.3f} | {pull:+.2f} | {a['c2'] / b['c2']:.2f} |")
        report(abs(pull) < MAX_PULL, f"{k} interaction{'s' if k > 1 else ''}: selection in a smaller "
               f"volume = sampling in that volume")

    # 2.
    n, g = fmc.score(c_n), fmc.score(c_g)
    layers = set(path.volume.unique()) if len(path) else set()
    report(n["rate"] > 0 and len(c_n.events) > 20,
           f"cryostat, 2 MeV neutrons from the inner vessel: {len(c_n.events)} events, "
           f"{n['rate']:.3e} ± {n['error']:.1e} per neutron; scatters in {sorted(layers)}")
    report(g["rate"] > 0 and len(c_g.events) > 20,
           f"cryostat, 1 MeV gammas from the PTFE: {len(c_g.events)} events, "
           f"{g['rate']:.3e} ± {g['error']:.1e} per gamma")
    report({"InnerVessel", "Water"} <= layers, "path table names the layers of the cryostat")

    # 3.
    energies = spectrum.e0.values / 1000.0
    report(len(energies) > 100 and energies.min() >= 1.0 and energies.max() <= 3.0
           and abs(energies.mean() - 2.0) < 0.1,
           f"spectrum from a file (flat, 1 to 3 MeV): energies {energies.min():.2f} to "
           f"{energies.max():.2f} MeV, mean {energies.mean():.2f} MeV")

    print("\nPASS" if ok else "\nFAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
