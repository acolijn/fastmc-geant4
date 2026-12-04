#!/usr/bin/env python
"""Test of the Rayleigh option of the kernel (/fastmc/gamma/rayleigh).

Rayleigh scattering is followed on the photon path of the kernel, without a
weight. Reference: plain Geant4 with Rayleigh scattering (standard physics,
sites = interactions of the primary gamma; kernel without S(x)).

1. Chord. A pencil beam of 0.8 MeV along a chord of 20 cm close to the surface
   of the LXe cylinder, fiducial volume = the LXe volume. The probability of at
   least one interaction is the mean of p2. Close to the surface a small change
   of direction changes the path length in the xenon: Rayleigh scattering
   lowers the effective optical depth by 1.4 %. Tests the attenuation
   coefficient and the angular distribution together.
2. Option off: no Rayleigh scatter in the output (the tests of steps 3 and 4
   check that the events are those of the Python code).
3. Large fiducial volume (R = 62 cm, h = 144 cm), 1 MeV from the surface:
   rates for 1 to 4 interactions.
4. Preset "shielded" (PTFE, steel, water), 1 MeV from the steel, scatters in
   passive materials on: rates for 1 to 3 interactions. A Rayleigh scatter of
   the walker must not start the kernel again; this test fails by several
   percent if it does.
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

MAX_PULL = 3.5


def survival(tables):
    """Kernel: probability of no interaction on the chord, and its error."""
    events, _, _, meta = tables
    escape = 1.0 - events.p2.values
    n = meta["primaries"]
    return escape.sum() / n, escape.std() / math.sqrt(n)


def table(geant4, kernel, classes, label):
    print(f"\n### {label}\n")
    print("| interactions in FV | plain Geant4, Rayleigh on | kernel, Rayleigh on | ratio | difference / error |")
    print("| --- | --- | --- | --- | --- |")
    pulls = []
    for k in classes:
        g = fmc.score(geant4, geant4.select(nsites=k))
        a = fmc.score(kernel, kernel.select(nsites=k))
        ratio = a["rate"] / g["rate"]
        error = ratio * np.hypot(a["error"] / a["rate"], g["error"] / g["rate"])
        pulls.append(fmc.compare(a, g))
        print(f"| {k} | {g['rate']:.4e} ± {g['error']:.1e} | {a['rate']:.4e} ± {a['error']:.1e} | "
              f"{ratio:.3f} ± {error:.3f} | {pulls[-1]:+.2f} |")
    return np.array(pulls)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--exe", required=True)
    parser.add_argument("--data", required=True)
    parser.add_argument("--n-geant4", type=int, default=2000000)
    parser.add_argument("--n-kernel", type=int, default=300000)
    args = parser.parse_args()
    ok = True
    beam = str(Path(__file__).resolve().parent / "beam_chord.mac")

    with tempfile.TemporaryDirectory() as directory:
        directory = Path(directory)
        common = dict(data=args.data, em="standard")
        kernel = dict(mode="kernel", scattering_function=False, **common)

        # 1 and 2: chord
        chord = dict(fv=("volume", "Target"), source=beam, energy_MeV=0.8)
        fmcrun.run(args.exe, directory / "chord_geant4.h5", mode="analog-gamma", n=args.n_geant4,
                   seed=41, **chord, **common)
        fmcrun.run(args.exe, directory / "chord_on.h5", n=args.n_kernel, seed=42, kernel_rayleigh=True,
                   **chord, **kernel)
        fmcrun.run(args.exe, directory / "chord_off.h5", n=1000, seed=43, **chord, **kernel)
        events, _, _, meta = fmc.read_tables(directory / "chord_geant4.h5")
        chord_geant4 = dict(primaries=meta["primaries"], events=len(events))
        chord_on = fmc.read_tables(directory / "chord_on.h5")
        chord_off = fmc.read_tables(directory / "chord_off.h5")

        # 3: large fiducial volume
        large = dict(fv=("cylinder", 62.0, 144.0, 0.0, 0.0, 0.0), energy_MeV=1.0)
        fmcrun.run(args.exe, directory / "large_geant4.h5", mode="analog-gamma", n=args.n_geant4,
                   seed=44, **large, **common)
        fmcrun.run(args.exe, directory / "large_on.h5", n=args.n_kernel, seed=45, kernel_rayleigh=True,
                   nscatter=(1, 2, 3, 4), **large, **kernel)
        large_geant4, large_on = fmc.load(directory / "large_geant4.h5"), fmc.load(directory / "large_on.h5")

        # 4: passive materials
        shielded = dict(preset="presets/shielded.mac", source="presets/shielded_source.mac",
                        fv=("cylinder", 60.0, 140.0, 0.0, 0.0, 0.0), energy_MeV=1.0)
        fmcrun.run(args.exe, directory / "shielded_geant4.h5", mode="analog-gamma", n=args.n_geant4,
                   seed=46, **shielded, **common)
        fmcrun.run(args.exe, directory / "shielded_on.h5", n=args.n_kernel, seed=47,
                   kernel_rayleigh=True, nscatter=(1, 2, 3), passive_secondaries=False,
                   **shielded, **kernel)
        shielded_geant4 = fmc.load(directory / "shielded_geant4.h5")
        shielded_on = fmc.load(directory / "shielded_on.h5")
        shielded_path = fmc.read_tables(directory / "shielded_on.h5")[2]

    # 1. chord
    n = chord_geant4["primaries"]
    s_geant4 = 1.0 - chord_geant4["events"] / n
    tau_geant4, error_geant4 = -math.log(s_geant4), math.sqrt((1.0 - s_geant4) / (s_geant4 * n))
    s_on, e_on = survival(chord_on)
    s_off, _ = survival(chord_off)
    tau_on, error_on, tau_off = -math.log(s_on), e_on / s_on, -math.log(s_off)
    pull = (tau_on - tau_geant4) / math.hypot(error_on, error_geant4)
    effect = (tau_off - tau_geant4) / error_geant4
    print("Chord of 20 cm at 0.8 MeV, effective optical depth:")
    print(f"  plain Geant4 with Rayleigh   {tau_geant4:.4f} ± {error_geant4:.4f}")
    print(f"  kernel with Rayleigh         {tau_on:.4f} ± {error_on:.4f}   difference / error {pull:+.2f}")
    print(f"  kernel without Rayleigh      {tau_off:.4f}   ({effect:+.1f} errors from Geant4)")
    passed = abs(pull) < MAX_PULL and effect > 5.0
    print(f"{'pass' if passed else 'FAIL'}  kernel with Rayleigh = Geant4; the test sees the effect")
    ok &= passed

    # 2. option off
    passed = int(chord_off[0].nrayleigh.max()) == 0 and int(chord_on[0].nrayleigh.max()) > 0
    print(f"{'pass' if passed else 'FAIL'}  option off: no Rayleigh scatter; option on: "
          f"{float(chord_on[0].nrayleigh.mean()):.2f} per event on the whole path")
    ok &= passed

    # 3. large fiducial volume
    pulls = table(large_geant4, large_on, (1, 2, 3, 4),
                  "Large fiducial volume, 1 MeV from the surface, all deposits")
    rms = float(np.sqrt((pulls**2).mean()))
    passed = bool(np.abs(pulls).max() < MAX_PULL) and rms < 2.0
    print(f"\n{'pass' if passed else 'FAIL'}  root mean square of difference / error {rms:.2f}")
    ok &= passed

    # 4. passive materials
    pulls = table(shielded_geant4, shielded_on, (1, 2, 3),
                  "Preset shielded, 1 MeV from the steel, scatters in passive materials on")
    rms = float(np.sqrt((pulls**2).mean()))
    rayleigh_starts = int((shielded_path.process == "Rayl").sum()) if len(shielded_path) else 0
    passed = bool(np.abs(pulls).max() < MAX_PULL) and rms < 2.0 and rayleigh_starts == 0
    print(f"\n{'pass' if passed else 'FAIL'}  root mean square of difference / error {rms:.2f}; "
          f"kernel starts after a Rayleigh scatter of the walker: {rayleigh_starts}")
    ok &= passed

    print("\nPASS" if ok else "\nFAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
