#!/usr/bin/env python
"""Reference for the step 3 test, made with the original Python FastMC code.

Runs the unmodified code of github.com/acolijn/FastMC (particle.py, physics.py,
cylinder.py) in the geometry of the paper: gammas from the surface of the LXe
cylinder (R = 65 cm, h = 150 cm), fiducial volume R = 57 cm, h = 134 cm,
variance reduction 'fiducial_scatter' with one forced scatter, no limit on the
energy deposit. Stores weighted histograms as JSON.

Usage: make_python_reference.py --fastmc <FastMC checkout> --n <primaries> --out <file>

The FastMC code is not changed. Two things are set from outside:
- numpy.float (removed from numpy) is defined as float before the import;
- the working directory is FastMC/python, because the data paths are relative.

--fix-phi replaces the azimuth of the Compton scatter, which the Python code
draws as 2 pi * uniform(0.1, 1) (physics.py line 277), by 2 pi * uniform(0, 1).
"""

import argparse
import json
import os
import sys
import time

import numpy as np

# Histograms shared with check_kernel.py.
EDEP_EDGES = np.linspace(0.0, 1000.0, 51)  # keV
R2_EDGES = np.linspace(0.0, 57.0**2, 21)  # cm2
Z_EDGES = np.linspace(-67.0, 67.0, 21)  # cm
DISTANCE_EDGES = np.linspace(0.0, 60.0, 21)  # cm, between the two sites of a double scatter


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--fastmc", required=True)
    parser.add_argument("--n", type=int, default=200000)
    parser.add_argument("--energy", type=float, default=1000.0, help="keV")
    parser.add_argument("--seed", type=int, default=20071977)
    parser.add_argument("--fix-phi", action="store_true")
    parser.add_argument("--nscatter", type=int, default=1, help="forced interactions in the FV")
    parser.add_argument("--edep-max", type=float, default=100000.0,
                        help="upper limit of the summed deposit in keV (default: no limit)")
    parser.add_argument("--out", required=True)
    args = parser.parse_args()
    out = os.path.abspath(args.out)

    np.float = float
    os.chdir(os.path.join(os.path.abspath(args.fastmc), "python"))
    sys.path.insert(0, os.getcwd())
    from cylinder import cylinder
    from particle import particle
    from physics import em_physics

    np.random.seed(args.seed)
    physics = em_physics()
    if args.fix_phi:
        original = physics.do_compton

        def do_compton(energy, de_max):
            theta, _, weight = original(energy, de_max)
            return theta, 2 * np.pi * np.random.uniform(0.0, 1.0), weight

        physics.do_compton = do_compton
    cryostat = cylinder(R=65.0, h=150.0)
    fiducial = cylinder(R=57.0, h=134.0)

    weights, deposits, r2, z, compton = [], [], [], [], []
    r2_last, z_last, distance = [], [], []
    start = time.time()
    for _ in range(args.n):
        p = particle(type="gamma", energy=args.energy, geometry=cryostat, fiducial=fiducial,
                     physics=physics, vrt="fiducial_scatter", nscatter_max=args.nscatter,
                     edep_max=args.edep_max)
        p.propagate()
        # Events with fewer interactions than asked for (ray misses the FV) are no events.
        if len(p.xint) != args.nscatter:
            continue
        position, _, process = p.xint[0]
        last = p.xint[-1][0]
        r2_last.append(last[0] ** 2 + last[1] ** 2)
        z_last.append(last[2])
        distance.append(np.linalg.norm(last - position))
        weights.append(p.weight)
        deposits.append(p.edep)
        r2.append(position[0] ** 2 + position[1] ** 2)
        z.append(position[2])
        compton.append(process == "inc")
    seconds = time.time() - start

    w = np.array(weights)
    deposits, r2, z, compton = (np.array(a) for a in (deposits, r2, z, compton))
    r2_last, z_last, distance = (np.array(a) for a in (r2_last, z_last, distance))
    windowed = args.edep_max < args.energy
    edep_edges = np.linspace(0.0, args.edep_max, 26) if windowed else EDEP_EDGES

    def histogram(values, edges, select=None):
        if select is None:
            select = np.ones(len(values), dtype=bool)
        sums, _ = np.histogram(values[select], bins=edges, weights=w[select])
        squares, _ = np.histogram(values[select], bins=edges, weights=w[select] ** 2)
        return {"edges": edges.tolist(), "sum_w": sums.tolist(), "sum_w2": squares.tolist()}

    result = {
        "source": "Python FastMC, unmodified" + (", azimuth drawn from 0 to 2 pi" if args.fix_phi else ""),
        "energy_keV": args.energy,
        "nscatter": args.nscatter,
        "edep_max_keV": args.edep_max,
        "primaries": args.n,
        "events": int(len(w)),
        "seed": args.seed,
        "seconds": seconds,
        "sum_w": float(w.sum()),
        "sum_w2": float((w**2).sum()),
        "sum_w_compton": float(w[compton].sum()),
        "sum_w2_compton": float((w[compton] ** 2).sum()),
        "sum_w_photo": float(w[~compton].sum()),
        "sum_w2_photo": float((w[~compton] ** 2).sum()),
        "edep": histogram(deposits, edep_edges, None if windowed or args.nscatter > 1 else compton),
        "r2": histogram(r2, R2_EDGES),
        "z": histogram(z, Z_EDGES),
    }
    if args.nscatter > 1:
        result["r2_last"] = histogram(r2_last, R2_EDGES)
        result["z_last"] = histogram(z_last, Z_EDGES)
        result["distance"] = histogram(distance, DISTANCE_EDGES)
    with open(out, "w") as handle:
        json.dump(result, handle, indent=1)
    print(f"{args.n} primaries, {len(w)} events, {seconds:.0f} s, "
          f"sum of weights per primary {w.sum() / args.n:.5e} "
          f"+- {np.sqrt((w**2).sum()) / args.n:.1e}")


if __name__ == "__main__":
    main()
