#!/usr/bin/env python
"""Step 5o test: the output file formats.

The same kernel run (same seed) is written as CSV, HDF5 and ROOT. Checked:
- the tables read back from HDF5 and from ROOT are identical column by column;
- the event table of the analysis module is the same from all three formats,
  so every rate is the same;
- the run information (primaries, settings) is in the file;
- a run started with the settings read back from the HDF5 file gives the same file content.
"""

import argparse
import sys
import tempfile
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "analysis"))
import fmc  # noqa: E402
import fmcrun  # noqa: E402


def same(a, b, label):
    ok = list(a.columns) == list(b.columns) and len(a) == len(b)
    if ok:
        for column in a.columns:
            if a[column].dtype.kind in "fiu":
                ok &= bool(np.allclose(a[column].values, b[column].values, rtol=1e-12, atol=0))
            else:
                ok &= bool((a[column].astype(str).values == b[column].astype(str).values).all())
    print(f"  {'pass' if ok else 'FAIL'}  {label}: {len(a)} rows, {len(a.columns)} columns")
    return ok


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--exe", required=True)
    parser.add_argument("--data", required=True)
    parser.add_argument("--formats", nargs="+", default=["csv", "h5", "root"])
    args = parser.parse_args()
    ok = True
    settings = dict(data=args.data, mode="kernel", n=50000, seed=7, nscatter=(1, 2),
                    window_keV=(0, 250))

    with tempfile.TemporaryDirectory() as directory:
        directory = Path(directory)
        for extension in args.formats:
            fmcrun.run(args.exe, directory / f"events.{extension}", **settings)
        runs = {e: fmc.load(directory / f"events.{e}") for e in args.formats}
        tables = {e: fmc.read_tables(directory / f"events.{e}") for e in args.formats if e != "csv"}

        if "h5" in tables and "root" in tables:
            print("HDF5 against ROOT, tables as stored:")
            for index, name in enumerate(("events", "sites", "path")):
                a, b = tables["h5"][index], tables["root"][index]
                ok &= same(a[sorted(a.columns)], b[sorted(b.columns)], name)

        print("event table of the analysis module:")
        reference = runs[args.formats[0]]
        columns = ["nscatter", "event", "weight", "p1", "p2", "p3", "p4", "edep", "nsites", "r2", "z"]
        for extension in args.formats[1:]:
            # CSV has 9 significant digits.
            a, b = reference.events[columns], runs[extension].events[columns]
            close = len(a) == len(b) and bool(np.allclose(a.values, b.values, rtol=2e-8))
            print(f"  {'pass' if close else 'FAIL'}  {args.formats[0]} against {extension}: {len(a)} events")
            ok &= close
            ra, rb = fmc.score(reference), fmc.score(runs[extension])
            ok &= abs(ra["rate"] / rb["rate"] - 1) < 1e-7 and ra["primaries"] == rb["primaries"]

        if "h5" in tables:
            events, sites, path, meta = tables["h5"]
            print("run information in the HDF5 file:")
            print(f"  mode {meta['mode']}, primaries {meta['primaries']}, "
                  f"weighted events {meta['weighted_events']:.0f}")
            for command, value in sorted(meta["settings"].items()):
                print(f"  {command} {value}")
            checks = {
                "primaries and mode": meta["primaries"] == 50000 and meta["mode"] == "kernel",
                "nscatter stored": meta["settings"]["/fastmc/nscatter"] == "1 2",
                "window stored": meta["settings"]["/fastmc/window"].startswith("0 250"),
                "number of events": len(events) == meta["weighted_events"],
                "number of sites": int(events.nsites.sum()) == len(sites),
                "start volume names": set(events.volume0) <= {"World", "Target"},
                "process names": set(sites.process) <= {"compt", "phot"},
                "path table empty (no passive material)": len(path) == 0,
            }
            for label, passed in checks.items():
                print(f"  {'pass' if passed else 'FAIL'}  {label}")
                ok &= bool(passed)

            # Run again from the settings stored in the file.
            s = meta["settings"]
            window = s["/fastmc/window"].split()
            numbers = [float(v) for v in s["/fastmc/fv/cylinder"].split()[:5]]
            fmcrun.run(args.exe, directory / "again.h5", data=args.data, mode="kernel", n=50000,
                       seed=7, nscatter=tuple(int(k) for k in s["/fastmc/nscatter"].split()),
                       window_keV=(float(window[0]), float(window[1])),
                       fv=("cylinder", *numbers), active=tuple(s["/fastmc/active/add"].split()),
                       xsec=s["/fastmc/gamma/xsec"], grid=s["/fastmc/gamma/comptonGrid"],
                       scattering_function=s["/fastmc/gamma/scatteringFunction"] == "true")
            again = fmc.read_tables(directory / "again.h5")
            print("run repeated from the stored settings:")
            ok &= same(events, again[0], "events")
            ok &= same(sites, again[1], "sites")

    print("\nPASS" if ok else "\nFAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
