#!/usr/bin/env python
"""Test of the names of the example detector before release 1.1.0.

The target volume was named LXe and the skin LXeSkin, and the commands
/detector/lxeRadius, lxeHeight and lxeDensity set the target. The new names are
Target, Skin and /detector/targetRadius, targetHeight, targetDensity; the old
ones still work, with a warning (volume aliases in FmcConfig, old commands in
the example).

A kernel run in the cryostat preset, made once with the new names and once with
the old ones (same seed), must give the same events. Both macros change the
radius and the density of the target after the preset, so that an old command
that did nothing would show. Old names are used for the active volumes, the
fiducial volume (/fastmc/fv/volume) and a veto threshold per volume.
"""

import argparse
import sys
import tempfile
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "analysis"))
import fmc  # noqa: E402
import fmcrun  # noqa: E402

OLD = [("/detector/targetRadius", "/detector/lxeRadius"), ("/detector/targetDensity", "/detector/lxeDensity"),
       ("/fastmc/active/add Target", "/fastmc/active/add LXe"), ("/fastmc/active/add Skin", "/fastmc/active/add LXeSkin"),
       ("/fastmc/fv/volume Target", "/fastmc/fv/volume LXe"), ("keV Skin", "keV LXeSkin")]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--exe", required=True)
    parser.add_argument("--data", required=True)
    args = parser.parse_args()
    settings = dict(data=args.data, preset="presets/cryostat.mac",
                    source="presets/cryostat_source_innervessel.mac", active=("Target", "Skin"),
                    fv=("volume", "Target"), mode="kernel", particle="gamma", energy_MeV=2.615,
                    nscatter=(1, 2), veto_thresholds_keV={"Skin": 10.0}, n=3000, seed=71,
                    extra=("/detector/targetRadius 60 cm", "/detector/targetDensity 2.8 g/cm3"))
    results = {}
    with tempfile.TemporaryDirectory() as directory:
        directory = Path(directory)
        fmcrun.run(args.exe, directory / "new.h5", **settings)
        new_macro = (directory / "new.mac").read_text()
        old_macro = new_macro.replace("new.h5", "old.h5")
        for new, old in OLD:
            if new not in old_macro:
                raise RuntimeError(f"line with {new!r} not in the macro")
            old_macro = old_macro.replace(new, old)
        (directory / "old.mac").write_text(old_macro)
        fmcrun.execute(args.exe, directory / "old.mac", "livermore", data=args.data)
        log = (directory / "old.log").read_text(errors="replace")
        new = fmc.load(directory / "new.h5").events
        old = fmc.load(directory / "old.h5").events

    columns = ["weight", "p1", "p2", "p3", "p4", "edep", "nsites"]
    results["events with old names identical to events with new names"] = (
        len(new) > 0 and len(new) == len(old)
        and all(np.array_equal(new[c].values, old[c].values) for c in columns))
    results["warning for the old /detector/ commands"] = "/detector/lxeRadius is an old name" in log
    results["warning for the old volume names"] = "Volume name LXeSkin is an old name" in log
    print(f"{len(new)} events with new names, {len(old)} with old names")
    for name, ok in results.items():
        print(f"{'PASS' if ok else 'FAIL'}  {name}")
    return 0 if all(results.values()) else 1


if __name__ == "__main__":
    sys.exit(main())
