#!/usr/bin/env python
"""Presets "size-...": targets of four sizes with the same layers around them.

1. Every preset of the form names macros that exist; the fiducial volume the
   form proposes fits in the target, has the fiducial mass of Table 1 of the
   XLZD design book (arXiv:2410.17137) and the same distance to the target
   surface on all sides.
2. A short kernel run per size (gammas of 2.615 MeV from the inner vessel) and
   one from the outer vessel: events, all sites inside the fiducial volume,
   the path table names the passive layers.
3. A short neutron run in the largest detector.
4. Form: electron threshold and window margin reach the macro; a fiducial
   volume larger than the target of the chosen preset is refused, one that
   fits only in a larger target is accepted there.
"""

import argparse
import math
import re
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "analysis"))
sys.path.insert(0, str(ROOT / "webapp"))
import backend  # noqa: E402
import fmc  # noqa: E402
import fmcrun  # noqa: E402

DENSITY = 2.9                                                                # g/cm3, as in the presets
FIDUCIAL_TONNE = {"size-xenonnt": 4.0, "size-lz": 5.5, "size-xlzd60": 48.0, "size-xlzd80": 64.0}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--exe", required=True)
    parser.add_argument("--data", required=True)
    parser.add_argument("--n", type=int, default=3000)
    args = parser.parse_args()
    ok = True

    def report(passed, text):
        nonlocal ok
        print(f"{'pass' if passed else 'FAIL'}  {text}")
        ok &= bool(passed)

    # 1. presets of the form
    presets = ROOT / "examples" / "detector"
    missing = [name for name, preset in backend.PRESETS.items()
               if not (presets / preset["geometry"]).is_file() or not (presets / preset["source"]).is_file()]
    report(not missing, f"macros of all {len(backend.PRESETS)} presets of the form exist {missing or ''}")
    for name, (radius, height, fv_radius, fv_height) in backend.SIZES.items():
        mass = math.pi * fv_radius**2 * fv_height * DENSITY * 1e-6
        side, end = radius - fv_radius, 0.5 * (height - fv_height)
        text = (presets / backend.PRESETS[name + "-innervessel"]["geometry"]).read_text()
        in_macro = (re.search(rf"/detector/targetRadius\s+{radius:g} cm", text) is not None
                    and re.search(rf"/detector/targetHeight\s+{height:g} cm", text) is not None)
        report(in_macro and abs(mass / FIDUCIAL_TONNE[name] - 1) < 0.005 and abs(side - end) < 0.02,
               f"{name}: target {radius:g} x {height:g} cm, fiducial volume {fv_radius:g} x {fv_height:g} cm "
               f"= {mass:.2f} t, {side:.2f} cm from the side and {end:.2f} cm from the ends")

    with tempfile.TemporaryDirectory() as directory:
        directory = Path(directory)
        runs = {}

        def run(key, preset, **settings):
            form = backend.validate(dict(preset=preset, fv_radius=backend.PRESETS[preset]["fiducial"][0],
                                         fv_height=backend.PRESETS[preset]["fiducial"][1], mode="kernel",
                                         nscatter=[1, 2], cluster_sites=True, threads=1, **settings))
            fmcrun.run(args.exe, directory / f"{key}.h5", data=args.data, **backend.settings_of(form))
            runs[key] = (fmc.load(directory / f"{key}.h5"), fmc.read_tables(directory / f"{key}.h5")[2],
                         backend.PRESETS[preset]["fiducial"])

        # 2. gammas
        for index, name in enumerate(backend.SIZES):
            run(name, name + "-innervessel", energy_MeV=2.615, n=args.n, seed=301 + index)
        run("outer", "size-xenonnt-outervessel", energy_MeV=2.615, n=args.n, seed=311)
        # 3. neutrons
        run("neutron", "size-xlzd80-innervessel", particle="neutron", energy_MeV=2.0, window=False,
            n=max(300, args.n // 10), seed=321)

    for key, (data, path, (fv_radius, fv_height)) in runs.items():
        score = fmc.score(data)
        inside = fmc.inside_cylinder(data, fv_radius + 1e-6, fv_height + 2e-6)
        layers = set(path.volume.unique()) if len(path) else set()
        report(len(data.events) > 20 and score["rate"] > 0 and bool(inside.all()),
               f"{key}: {len(data.events)} events, {score['rate']:.3e} ± {score['error']:.1e} per primary, "
               f"all sites inside the fiducial volume")
        if key in ("outer", "neutron"):
            # Passive layers only: a particle that interacts in the skin (active) is not started again.
            report({"InnerVessel", "PTFE"} <= layers and "Skin" not in layers,
                   f"{key}: scatters on the way in {sorted(layers)}")

    # 4. form
    form = backend.validate(dict(preset="size-xenonnt-innervessel", track_electrons=True,
                                 electron_threshold_keV=10.0, window_margin_keV=30.0))
    macro = fmcrun.macro("out.h5", **backend.settings_of(form))[0]
    wanted = ["/control/execute presets/size_xenonnt.mac", "/fastmc/active/add Skin",
              "/control/execute presets/size_xenonnt_source_innervessel.mac",
              "/fastmc/gamma/trackElectrons true", "/fastmc/gamma/electronThreshold 10 keV",
              "/fastmc/windowMargin 30 keV"]
    absent = [line for line in wanted if line not in macro]
    report(not absent, f"form: preset, electron threshold and window margin reach the macro {absent or ''}")
    try:
        backend.validate(dict(preset="size-lz-innervessel", fv_radius=100.0, fv_height=200.0))
        refused = False
    except ValueError:
        refused = True
    accepted = backend.validate(dict(preset="size-xlzd60-innervessel", fv_radius=100.0, fv_height=200.0))
    report(refused and accepted["fv_radius"] == 100.0,
           "form: fiducial volume of R 100 cm refused in size-lz, accepted in size-xlzd60")

    print("\nResult:", "all checks passed" if ok else "FAILED")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
