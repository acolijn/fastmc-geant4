#!/usr/bin/env python
"""Guards against silent wrong results (code review of 28 November 2026).

1. Electron tracking with a window margin: no event outside the window in the output.
2. The general gamma process of Geant4 active: the run stops with a message
   (kernel, and plain Geant4 reference in gamma mode).
3. Two runs in one program with another fiducial volume for the second: the
   second run uses the new fiducial volume.
4. A fiducial solid that reaches into a passive material: no site outside the xenon.
5. Rayleigh option with a physics list whose Rayleigh model is not supported:
   the run stops with a message that names the cause.
6. The number of incomplete rays is in the run information, and is 0.

Not tested here: the creation of the fiducial solid from several threads at
once (a race that shows rarely); the multithreaded runs of the other tests
use the new code.
"""

import argparse
import sys
import tempfile
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "analysis"))
import fmc  # noqa: E402
import fmcrun  # noqa: E402

LARGE = ("cylinder", 62.0, 144.0, 0.0, 0.0, 0.0)


def stops(run, log, text):
    """The run fails and its log holds the text."""
    try:
        run()
    except RuntimeError:
        return text in Path(log).read_text(errors="replace")
    return False


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--exe", required=True)
    parser.add_argument("--data", required=True)
    args = parser.parse_args()
    ok = True
    beam = str(Path(__file__).resolve().parent / "beam_chord.mac")

    def report(passed, text):
        nonlocal ok
        print(f"{'pass' if passed else 'FAIL'}  {text}")
        ok &= bool(passed)

    with tempfile.TemporaryDirectory() as directory:
        directory = Path(directory)
        common = dict(data=args.data, energy_MeV=1.0)

        # 1. window with margin
        fmcrun.run(args.exe, directory / "margin.h5", mode="kernel", fv=LARGE, n=30000, seed=61,
                   nscatter=(1, 2), window_keV=(0, 250), window_margin_keV=150.0,
                   track_electrons=True, **common)
        margin = fmc.load(directory / "margin.h5")
        meta = fmc.read_tables(directory / "margin.h5")[3]
        report(len(margin.events) > 1000 and float(margin.events.edep.max()) <= 250.0 + 1e-6,
               f"window margin: {len(margin.events)} events, largest deposit "
               f"{float(margin.events.edep.max()):.1f} keV (window 0 to 250 keV)")

        # 6. incomplete rays in the run information
        report(meta.get("incomplete_rays", -1) == 0,
               f"incomplete rays in the run information: {meta.get('incomplete_rays')}")

        # 2. general gamma process
        report(stops(lambda: fmcrun.run(args.exe, directory / "general_kernel.h5", mode="kernel",
                                        em="standard", general_process=True, n=100, **common),
                     directory / "general_kernel.log", "general gamma process"),
               "general gamma process on, kernel: run stops with a message")
        report(stops(lambda: fmcrun.run(args.exe, directory / "general_geant4.h5",
                                        mode="analog-gamma", em="standard", general_process=True,
                                        n=100, **common),
                     directory / "general_geant4.log", "general gamma process"),
               "general gamma process on, plain Geant4 in gamma mode: run stops with a message")

        # 3. two runs, second with a smaller fiducial volume
        text, em = fmcrun.macro("first.h5", mode="kernel", fv=LARGE, n=20000, seed=62, **{
            k: v for k, v in common.items() if k != "data"})
        text += ("/fastmc/fv/cylinder 30 60 0 0 0 cm\n/fastmc/output/file second.h5\n"
                 "/run/beamOn 20000\n")
        (directory / "two.mac").write_text(text)
        fmcrun.execute(args.exe, directory / "two.mac", em, data=args.data)
        first, second = fmc.load(directory / "first.h5"), fmc.load(directory / "second.h5")
        r_first = float(np.sqrt(first.events.r2.max()))
        r_second = float(np.sqrt(second.events.r2.max()))
        z_second = float(second.events.z.abs().max())
        report(r_first > 55.0 and r_second <= 30.0 + 1e-6 and z_second <= 30.0 + 1e-6
               and second.primaries == 20000 and len(second.events) > 100,
               f"two runs: largest radius of a site {r_first:.1f} cm in the first, "
               f"{r_second:.1f} cm in the second (fiducial volume R = 30 cm)")

        # 4. fiducial solid reaching into the PTFE of the shielded geometry
        fmcrun.run(args.exe, directory / "overlap.h5", mode="kernel", em="standard",
                   scattering_function=False, preset="presets/shielded.mac",
                   source="presets/shielded_source.mac", fv=("cylinder", 65.4, 150.8, 0.0, 0.0, 0.0),
                   n=30000, seed=63, **common)
        overlap = fmc.load(directory / "overlap.h5")
        r_max = float(np.sqrt(overlap.events.r2.max()))
        z_max = float(overlap.events.z.abs().max())
        report(len(overlap.events) > 1000 and r_max <= 65.0 + 1e-6 and z_max <= 75.0 + 1e-6
               and r_max > 64.9,
               f"fiducial solid 4 mm into the PTFE: sites up to r = {r_max:.3f} cm, "
               f"|z| = {z_max:.3f} cm (xenon: 65, 75)")

        # 5. Rayleigh option with the Penelope list
        report(stops(lambda: fmcrun.run(args.exe, directory / "penelope.h5", mode="kernel",
                                        em="penelope", kernel_rayleigh=True, n=5000,
                                        fv=("volume", "Target"), source=beam, **common),
                     directory / "penelope.log", "angular generator"),
               "Rayleigh option with the Penelope list: run stops and names the model")

    print("\nPASS" if ok else "\nFAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
