#!/usr/bin/env python
"""Paper analysis: production runs.

Geometry and selection of JCAP 03 (2021) 071: bare LXe cylinder R = 65 cm,
h = 150 cm, 3.0 g/cm3; fiducial volume R = 57 cm, h = 134 cm; gammas from the
cylinder surface, isotropic; summed deposit in the fiducial volume 0 to 250 keV
and nothing in the LXe outside it.

Two physics configurations, each as plain Geant4 and as kernel:

  matched    Geant4 standard electromagnetic physics (free Klein-Nishina, no
             Rayleigh scattering); sites = interactions of the primary gamma.
             Kernel: Klein-Nishina without S(x), cross-sections of that list.
  realistic  Geant4 Livermore physics, everything followed, real deposits
             clustered within 3 mm. Kernel: the method of the paper
             (Klein-Nishina x S(x)), cross-sections of that list.

Usage: produce.py <detector executable> <data directory> <output directory>
                  [--geant4 N] [--kernel N] [--workers K] [--energies 1.0 1.5]

Every run is skipped if its meta file exists, so the script can be restarted.
"""

import argparse
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "analysis"))
import fmcrun  # noqa: E402

WINDOW = (0.0, 250.0)
CLASSES = (1, 2, 3)
CONFIGS = {
    "matched": dict(em="standard", analog="analog-gamma", scattering_function=False),
    "realistic": dict(em="livermore", analog="analog-deposits", scattering_function=True),
}
GEANT4_JOBS = 16
KERNEL_JOBS = 10


def jobs(args):
    result = []
    for energy in args.energies:
        tag = f"{energy:g}MeV"
        for name, config in CONFIGS.items():
            for i in range(KERNEL_JOBS):
                result.append((args.out / f"kernel_{name}_{tag}_{i}.csv",
                               dict(mode="kernel", em=config["em"], energy_MeV=energy,
                                    n=args.kernel // KERNEL_JOBS, seed=1000 + i,
                                    scattering_function=config["scattering_function"],
                                    nscatter=CLASSES, window_keV=WINDOW)))
    for energy in args.energies:
        tag = f"{energy:g}MeV"
        for name, config in CONFIGS.items():
            for i in range(GEANT4_JOBS):
                result.append((args.out / f"geant4_{name}_{tag}_{i}.csv",
                               dict(mode=config["analog"], em=config["em"], energy_MeV=energy,
                                    n=args.geant4 // GEANT4_JOBS, seed=5000 + i,
                                    window_keV=WINDOW)))
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("exe")
    parser.add_argument("data")
    parser.add_argument("out", type=Path)
    parser.add_argument("--geant4", type=int, default=1000000000)
    parser.add_argument("--kernel", type=int, default=20000000)
    parser.add_argument("--workers", type=int, default=8)
    parser.add_argument("--energies", type=float, nargs="+", default=[1.0, 1.5])
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)

    def one(job):
        out, settings = job
        if Path(str(out) + ".meta.json").exists():
            return f"skip {out.name}"
        seconds = fmcrun.run(args.exe, out, data=args.data, **settings)
        return f"done {out.name} {seconds:.0f} s"

    with ThreadPoolExecutor(args.workers) as pool:
        for message in pool.map(one, jobs(args)):
            print(message, flush=True)


if __name__ == "__main__":
    main()
