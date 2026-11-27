#!/usr/bin/env python
"""Step 5b test: the web application.

1. A run started through the back end of the web application gives the same
   output as the same macro run by hand.
2. The configuration stored with a run reproduces the run.
3. The numbers shown are those of analysis/fmc.py on the same file.
4. Every page of the application renders without error (Streamlit test client).
"""

import argparse
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "webapp"))
sys.path.insert(0, str(ROOT / "analysis"))


def same_tables(a, b):
    ok = True
    for x, y in zip(a[:2], b[:2]):
        ok &= list(x.columns) == list(y.columns) and len(x) == len(y)
        for column in x.columns:
            if ok and x[column].dtype.kind in "fiu":
                ok &= bool(np.array_equal(x[column].values, y[column].values))
    return ok


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--exe", required=True)
    args = parser.parse_args()
    results = {}

    with tempfile.TemporaryDirectory() as directory:
        os.environ["FASTMC_RUNS"] = str(Path(directory) / "runs")
        os.environ["FASTMC_EXE"] = os.path.abspath(args.exe)
        import backend
        import fmc

        config = dict(backend.DEFAULT_CONFIG, name="test", n=40000, seed=5, nscatter=[1, 2])
        folder = backend.runs_directory() / "first"
        folder.mkdir()
        (folder / "config.json").write_text(json.dumps(config))
        backend.execute(folder)
        results["run through the back end finishes"] = backend.status("first")["state"] == "done"

        # 1. the macro of the run, executed by hand
        by_hand = Path(directory) / "by_hand"
        by_hand.mkdir()
        macro = (folder / "events.mac").read_text()
        (by_hand / "events.mac").write_text(macro)
        subprocess.run([os.path.abspath(args.exe), "events.mac", config["em"]], cwd=by_hand, check=True,
                       capture_output=True, env={**os.environ, "FASTMC_DATA": str(ROOT / "data")})
        first = fmc.read_tables(folder / "events.h5")
        results["same output as the macro run by hand"] = same_tables(
            first, fmc.read_tables(by_hand / "events.h5"))

        # 2. a second run from the stored configuration
        again = backend.runs_directory() / "again"
        again.mkdir()
        (again / "config.json").write_text((folder / "config.json").read_text())
        backend.execute(again)
        results["stored configuration reproduces the run"] = same_tables(
            first, fmc.read_tables(again / "events.h5"))

        # 3. numbers
        shown = backend.summary("first", nsites=1)
        run = fmc.load(folder / "events.h5")
        direct = fmc.score(run, run.select(nsites=1))
        results["numbers shown equal analysis/fmc.py"] = (
            shown["rate"] == direct["rate"] and shown["error"] == direct["error"]
            and shown["alpha"] == fmc.alpha(direct)[0])
        print(f"run 'first': {shown['rate']:.4e} ± {shown['error']:.1e} events per primary (1 site), "
              f"acceleration factor {shown['alpha']:.0f}")

        # a run started in the background, and a spectrum source
        run_id = backend.new_run(dict(config, n=20000, spectrum="Co-60", name="background"))
        import time

        for _ in range(120):
            if backend.status(run_id)["state"] in ("done", "failed"):
                break
            time.sleep(1)
        results["background run with the Co-60 source finishes"] = backend.status(run_id)["state"] == "done"
        if results["background run with the Co-60 source finishes"]:
            events = fmc.read_tables(backend.runs_directory() / run_id / "events.h5")[0]
            energies = sorted(set(np.round(events.e0.values, 1)))
            print(f"Co-60 run: primary energies {energies} keV")
            results["Co-60 lines present"] = energies == [1173.2, 1332.5]

        # 4. pages
        from streamlit.testing.v1 import AppTest

        for page in ("Setup", "Runs", "Run detail", "Compare"):
            app = AppTest.from_file(str(ROOT / "webapp" / "app.py"), default_timeout=120)
            app.session_state["page"] = page
            app.session_state["selected"] = "first"
            app.run()
            results[f"page {page} renders"] = not app.exception

    for label, passed in results.items():
        print(f"  {'pass' if passed else 'FAIL'}  {label}")
    ok = all(results.values())
    print("\nPASS" if ok else "\nFAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
