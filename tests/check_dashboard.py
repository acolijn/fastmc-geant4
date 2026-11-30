#!/usr/bin/env python
"""Step 5d test: the dashboard, the program fmc and the run document.

 1. A run started from the dashboard gives the same output as its macro run by hand, and
    run.json alone (macro and physics list) reproduces the run.
 2. run.json holds git hash, Geant4 version, seed and macro; a run started from
    "copy from run N" has identical settings (and the same events).
 3. Run numbers are unique when runs are started at the same time.
 4. The pages and the figure and JSON routes answer without error; a request without the
    token is refused.
 5. The pages show what fmc gives: numbers and figures of a run page equal `fmc summary`
    and `fmc figure`; the numbers equal analysis/fmc.py on the event file.
 6. Compare gives the same numbers from the summary files as from the event files.
 7. With a settings file naming another run folder, new runs go there and the Runs list
    shows them; without one the default store is used. The check of the page Setup reports
    a folder that does not exist or is not writable.
 8. Run folders of the first web application are converted with their content kept.
"""

import argparse
import json
import os
import subprocess
import sys
import tempfile
import time
from html.parser import HTMLParser
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "webapp"), str(ROOT / "analysis")]
FMC = [sys.executable, str(ROOT / "bin" / "fmc")]


def same_tables(a, b):
    ok = True
    for x, y in zip(a[:2], b[:2]):
        ok &= list(x.columns) == list(y.columns) and len(x) == len(y)
        for column in x.columns:
            if ok and x[column].dtype.kind in "fiu":
                ok &= bool(np.array_equal(x[column].values, y[column].values))
    return ok


def fmc_json(runs, *arguments, stdin=None):
    done = subprocess.run([*FMC, "--runs", str(runs), *map(str, arguments)], capture_output=True,
                          input=stdin, text=True)
    return json.loads(done.stdout)


def fmc_bytes(runs, *arguments):
    return subprocess.run([*FMC, "--runs", str(runs), *map(str, arguments)], capture_output=True,
                          check=True).stdout


class FormReader(HTMLParser):
    """The fields of the form with id new-run as a browser would send them."""

    def __init__(self):
        super().__init__()
        self.fields, self.inside, self.select = [], False, None

    def handle_starttag(self, tag, attributes):
        a = dict(attributes)
        if tag == "form":
            self.inside = a.get("id") == "new-run"
        if not self.inside or "disabled" in a:
            return
        if tag == "input" and "name" in a:
            if a.get("type") != "checkbox" or "checked" in a:
                self.fields.append((a["name"], a.get("value", "on")))
        if tag == "select":
            self.select = a.get("name")
        if tag == "option" and self.select and "selected" in a:
            self.fields.append((self.select, a.get("value")))
            self.option = a.get("value") is None

    def handle_data(self, data):
        if getattr(self, "option", False):
            self.fields[-1] = (self.fields[-1][0], data.strip())
            self.option = False

    def handle_endtag(self, tag):
        if tag == "form":
            self.inside = False
        if tag == "select":
            self.select = None


def post_data(fields):
    data = {}
    for name, value in fields:
        data.setdefault(name, []).append(value)
    return data


def wait_for(client, run_id, seconds=180):
    for _ in range(seconds * 2):
        document = client.get(f"/api/run/{run_id}").get_json()["run"]
        if document["execution"]["state"] in ("done", "failed"):
            return document
        time.sleep(0.5)
    return document


def close(a, b, tolerance=1e-9):
    return abs(a - b) <= tolerance * max(abs(a), abs(b), 1e-300)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--exe", required=True)
    args = parser.parse_args()
    results = {}

    with tempfile.TemporaryDirectory() as directory:
        directory = Path(directory).resolve()
        runs = directory / "runs"
        os.environ["FASTMC_RUNS"] = str(runs)
        os.environ["FASTMC_EXE"] = os.path.abspath(args.exe)
        os.environ["FASTMC_STORES"] = str(directory / "no_settings.json")
        import fmc
        import fmcstore
        from dashboard import create_app

        client = create_app(token="secret").test_client()

        # 4a. token
        results["request without the token is refused"] = (
            create_app(token="secret").test_client().get("/").status_code == 403
            and create_app(token="secret").test_client().get("/?token=wrong").status_code == 403
            and create_app(token="").test_client().get("/?token=").status_code == 403)
        results["token accepted and kept in a cookie"] = (
            client.get("/?token=secret").status_code == 302 and client.get("/").status_code == 200)

        # 1. a run started from the form of the page New run
        reader = FormReader()
        reader.feed(client.get("/new").get_data(as_text=True))
        data = post_data(reader.fields)
        data.update(name=["first"], n=["40000"], seed=["5"], tags=["test, step5d"])
        response = client.post("/new", data=data)
        results["form of New run starts a run"] = response.status_code == 302
        first_id = response.headers["Location"].rsplit("/", 1)[-1]
        first = wait_for(client, first_id)
        results["run started from the dashboard finishes"] = first["execution"]["state"] == "done"
        folder = runs / first["identity"]["number"]
        stored = json.loads((folder / "run.json").read_text())
        by_hand = directory / "by_hand"
        by_hand.mkdir()
        (by_hand / "events.mac").write_text(stored["settings"]["macro"])
        subprocess.run([os.path.abspath(args.exe), "events.mac", stored["settings"]["em"]], cwd=by_hand,
                       check=True, capture_output=True, env={**os.environ, "FASTMC_DATA": str(ROOT / "data")})
        tables = fmc.read_tables(folder / "events.h5")
        results["same output as the macro of run.json run by hand"] = (
            same_tables(tables, fmc.read_tables(by_hand / "events.h5"))
            and (folder / "events.mac").read_text() == stored["settings"]["macro"])

        # 2. content of run.json; copy from run N
        provenance, job = stored["provenance"], stored["execution"]["jobs"][0]
        version = fmc_json(runs, "version")
        results["run.json holds git hash, Geant4 version, seed and macro"] = (
            bool(provenance["git_hash"]) and provenance["git_hash"] == version["git_hash"]
            and provenance["git_dirty"] == version["git_dirty"] and provenance["interface"] == version["interface"]
            and bool(provenance["geant4_version"]) and job["seed"] == 5
            and "/run/beamOn 40000" in stored["settings"]["macro"]
            and stored["identity"]["id"] == first_id == "local:000001"
            and stored["identity"]["tags"] == ["test", "step5d"]
            and {"events.h5", "events.mac", "events.log", "run.json", "summary.npz"}
            <= {entry["name"] for entry in stored["files"]})
        print(f"run {first_id}: git {str(provenance['git_hash'])[:10]}, uncommitted changes "
              f"{provenance['git_dirty']}, Geant4 {provenance['geant4_version']}")
        reader = FormReader()
        reader.feed(client.get(f"/new?copy={first_id}").get_data(as_text=True))
        response = client.post("/new", data=post_data(reader.fields))
        copy = wait_for(client, response.headers["Location"].rsplit("/", 1)[-1])
        results["copy from run N: identical settings"] = (
            copy["identity"]["id"] != first_id and copy["settings"]["form"] == stored["settings"]["form"]
            and copy["settings"]["macro"] == stored["settings"]["macro"])
        results["copy from run N: identical events"] = copy["execution"]["state"] == "done" and same_tables(
            tables, fmc.read_tables(runs / copy["identity"]["number"] / "events.h5"))

        # a plain Geant4 run, started with fmc on the command line
        plain = fmc_json(runs, "submit", "--config", "-", "--name", "plain", "--wait",
                         stdin=json.dumps(dict(mode="analog-gamma", window=False, n=60000, seed=11)))
        plain_id = plain["identity"]["id"]
        results["fmc submit --wait runs plain Geant4"] = plain["execution"]["state"] == "done"
        # A run without any event (plain Geant4, few primaries, recoil window): the page must answer.
        empty = fmc_json(runs, "submit", "--config", "-", "--name", "empty", "--wait",
                         stdin=json.dumps(dict(mode="analog-gamma", n=2000, seed=12)))
        results["run page of a run without events"] = (
            empty["results"]["selections"]["all"]["events"] == 0
            and client.get(f"/run/{empty['identity']['id']}").status_code == 200)

        # 3. unique run numbers
        code = ("import sys; sys.path.insert(0, sys.argv[1]); import fmcstore; "
                "s = fmcstore.Store(sys.argv[2]); print(' '.join(s.allocate() for _ in range(20)))")
        scratch = directory / "numbers"
        processes = [subprocess.Popen([sys.executable, "-c", code, str(ROOT / "analysis"), str(scratch)],
                                      stdout=subprocess.PIPE, text=True) for _ in range(6)]
        numbers = [number for process in processes for number in process.communicate()[0].split()]
        results["run numbers unique for six programs at the same time"] = (
            len(numbers) == 120 and len(set(numbers)) == 120
            and sorted(numbers) == [f"{k:06d}" for k in range(1, 121)])
        small = json.dumps(dict(n=20000, seed=3))
        processes = [subprocess.Popen([*FMC, "--runs", str(runs), "submit", "--config", "-", "--wait"],
                                      stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True) for _ in range(3)]
        for process in processes:
            process.stdin.write(small)
            process.stdin.close()
        started = [json.loads(process.stdout.read())["identity"]["id"] for process in processes]
        [process.wait() for process in processes]
        results["three runs submitted at the same time get three numbers"] = len(set(started)) == 3

        # 4b. pages and routes
        compare_query = f"run={first_id}&run={plain_id}&nsites=1&high=250&bin=0"
        routes = ["/", "/new", f"/new?copy={first_id}", f"/run/{first_id}", f"/run/{plain_id}", "/compare",
                  f"/compare?{compare_query}", "/setup", "/setup?check=1", "/api/runs", f"/api/run/{first_id}",
                  f"/api/compare?{compare_query}", f"/figure/comparison.png?{compare_query}",
                  f"/figure/comparison.csv?{compare_query}", f"/figure/comparison.pdf?{compare_query}",
                  f"/figure/comparison.png?run={first_id}&run={plain_id}&bin=5",
                  f"/figure/comparison_r2.png?{compare_query}", f"/figure/comparison_z.csv?{compare_query}",
                  f"/figure/comparison_map.png?{compare_query}", f"/figure/comparison_map.csv?{compare_query}",
                  "/figure/geometry.png?preset=shielded&fv_radius=40&fv_height=100",
                  f"/file/{first_id}/events.mac", "/static/style.css", "/static/app.js"]
        routes += [f"/figure/{first_id}/geometry.png", f"/figure/{first_id}/geometry.pdf"]
        routes += [f"/figure/{first_id}/{kind}.{fmt}" for kind in ("spectrum", "r2", "z", "positions", "weights", "c2")
                   for fmt in ("png", "pdf", "csv")]
        failed = [route for route in routes if client.get(route).status_code != 200]
        results[f"{len(routes)} pages and routes answer"] = not failed
        if failed:
            print("routes with an error:", failed)
        site = ROOT / "site" / "index.html"
        results["link to the documentation; pages of the built site are served"] = (
            'href="/docs/"' in client.get("/").get_data(as_text=True)
            and client.get("/docs/").status_code == (200 if site.exists() else 400)
            and client.get("/docs/webapp").status_code in ((302, 308) if site.exists() else (400,))
            and client.get("/docs/../webapp/dashboard.py").status_code in (400, 404))
        results["errors are reported, not raised"] = (
            client.get("/run/local:999999").status_code == 400
            and client.get("/api/run/nowhere:000001").status_code == 400
            and client.get(f"/figure/{first_id}/nothing.png").status_code == 400
            and client.get(f"/file/{first_id}/../000002/run.json").status_code in (400, 404)
            and client.post("/new", data=dict(post_data(reader.fields), fv_radius=["500"])).status_code == 400)
        macro = client.post("/api/macro", data=post_data(reader.fields)).get_json()
        results["macro shown in the form is the macro executed"] = macro["macro"] == stored["settings"]["macro"]

        # 5. pages show what fmc gives
        number = first["identity"]["number"]
        page = client.get(f"/api/run/{first_id}").get_json()
        results["run page: numbers equal fmc summary"] = (
            page["summary"] == fmc_json(runs, "summary", number)
            and page["summary"]["results"] == stored["results"])
        html = client.get(f"/run/{first_id}").get_data(as_text=True)
        headline = stored["results"]["selections"]["all"]
        results["run page: numbers of fmc summary in the page"] = all(text in html for text in (
            f"{headline['rate']:.4e}", f"{headline['error']:.1e}", f"{headline['alpha']:,.0f}",
            f"{headline['alpha_call']:,.0f}", f"{stored['results']['cpu_per_primary_s']:.2e}",
            provenance["git_hash"]))
        results["run page: figures equal fmc figure"] = all(
            client.get(f"/figure/{first_id}/{kind}.{fmt}").get_data()
            == fmc_bytes(runs, "figure", kind, number, "--format", fmt, "--stdout", "--bin", 10)
            == Path(fmc_json(runs, "figure", kind, number, "--format", fmt, "--bin", 10)["file"]).read_bytes()
            for kind in ("spectrum", "r2", "z", "positions", "weights", "c2") for fmt in ("png", "csv"))
        # Bins of drawn spectra: any width gives the sum of weights of the standard bins.
        import csv
        import io
        totals = []
        for width in (1, 5, 10, 50):
            rows = list(csv.DictReader(io.StringIO(
                client.get(f"/figure/{first_id}/spectrum.csv?bin={width}").get_data(as_text=True))))
            edges = [float(row["edep_low_keV"]) for row in rows]
            totals.append((sum(float(row["all"]) * width for row in rows),
                           all(abs(b - a - width) < 1e-9 for a, b in zip(edges, edges[1:]))))
        results["spectrum in bins of 1, 5, 10, 50 keV: uniform bins, same summed rate as the run"] = all(
            uniform and abs(total - headline["rate"]) < 1e-9 * headline["rate"] for total, uniform in totals)
        # At most K sites in the spectrum (fmc figure spectrum --nsites <=K, Run page ?most=K):
        # the sum of the classes 1..K, equal to the combined class -2 of the summary for K = 2.
        import fmcstore
        _, most_arrays = fmcstore.load_summary(folder)
        sites_stored = [int(k) for k in most_arrays["classes"] if int(k) > 0]
        most_width = 10
        most_table = list(csv.DictReader(io.StringIO(fmc_bytes(
            runs, "figure", "spectrum", number, "--format", "csv", "--stdout", "--bin", most_width,
            "--nsites", "<=2").decode())))
        most_reference = fmcstore.rebinned(most_arrays, list(most_arrays["classes"]).index(-2), most_width)
        most_n = float(most_arrays["primaries"])
        most_page = client.get(f"/run/{first_id}?most=2").get_data(as_text=True)
        results["spectrum at most 2 sites: 1 site + 2 sites = class 1 or 2 of the summary; page and fmc agree"] = bool(
            max(sites_stored) >= 2 and len(most_table) > 0
            and {"1 or 2 sites", "1 site", "2 sites"} <= set(most_table[0]) and "all" not in most_table[0]
            and all(close(float(row["1 or 2 sites"]), float(row["1 site"]) + float(row["2 sites"]))
                    for row in most_table)
            and all(close(float(row["1 or 2 sites"]), value / most_n / most_width)
                    for row, value in zip(most_table, most_reference[1]))
            and client.get(f"/figure/{first_id}/spectrum.csv?bin={most_width}&most=2").get_data()
            == fmc_bytes(runs, "figure", "spectrum", number, "--format", "csv", "--stdout", "--bin", most_width,
                         "--nsites", "<=2")
            and "most=2" in most_page and "Sites in the spectrum" in most_page
            and f"most={max(sites_stored)}" in most_page and f"most={max(sites_stored) + 1}" not in most_page)
        results["spectrum at most K sites: K above the stored numbers of sites refused"] = (
            "error" in fmc_json(runs, "figure", "spectrum", number, "--nsites", f"<={max(sites_stored) + 1}", "--stdout")
            and client.get(f"/figure/{first_id}/spectrum.png?most={max(sites_stored) + 1}").status_code == 400
            and client.get(f"/figure/{first_id}/spectrum.png?most=x").status_code == 400)
        run = fmc.load(folder / "events.h5")
        again = fmc_json(runs, "summary", number, "--from-events")["results"]
        direct = {"all": fmc.score(run), "1": fmc.score(run, run.select(nsites=1)),
                  "2": fmc.score(run, run.select(nsites=2))}
        results["numbers equal analysis/fmc.py on the event file"] = (
            again == stored["results"] and all(
                close(stored["results"]["selections"][key][name], direct[key][name])
                for key in direct for name in ("rate", "error", "c2", "vov", "weight_efficiency", "largest_share"))
            and close(headline["alpha"], fmc.alpha(direct["all"])[0])
            and close(headline["alpha_call"], fmc.alpha(direct["all"])[0] / 2.0))
        print(f"run {first_id}: {headline['rate']:.4e} ± {headline['error']:.1e} events per primary, "
              f"acceleration factor {headline['alpha']:.0f} per primary, {headline['alpha_call']:.0f} per kernel call, "
              f"{stored['results']['cpu_per_primary_s']:.2e} s per primary")
        rows = client.get("/api/runs").get_json()["runs"]
        results["runs list equals fmc list"] = rows == sorted(
            fmc_json(runs, "list"), key=lambda row: (row["date"], row["id"]), reverse=True)

        # 6. compare: summary files against event files
        ok, shown = True, None
        for selection in ([], ["--nsites", 1, "--high", 250], ["--low", 50, "--high", 200],
                          ["--nsites", 2, "--low", 20, "--high", 100], ["--nsites", "<=2"],
                          ["--nsites", "<=3", "--high", 250]):
            a = fmc_json(runs, "compare", number, plain["identity"]["number"], *selection)
            b = fmc_json(runs, "compare", number, plain["identity"]["number"], *selection, "--from-events")
            ok &= a["source"] == "summary" and b["source"] == "events" and a["range_keV"] == b["range_keV"]
            for x, y in zip(a["runs"], b["runs"]):
                for key in ("rate", "error", "c2", "ratio", "ratio_error", "pull", "alpha"):
                    ok &= (x[key] is None and y[key] is None) or close(x[key], y[key])
                ok &= bool(np.allclose(x["values"], y["values"], rtol=1e-9, atol=0)
                           and np.allclose(x["errors"], y["errors"], rtol=1e-9, atol=0))
            if selection == ["--nsites", 1, "--high", 250]:
                shown = a
                ok &= client.get(f"/api/compare?{compare_query}").get_json() == a
        results["compare: summary files give the numbers of the event files"] = bool(ok)
        kernel, reference = shown["runs"]
        print(f"compare, 1 site, 0-250 keV: kernel {kernel['rate']:.3e} ± {kernel['error']:.1e}, "
              f"plain Geant4 {reference['rate']:.3e} ± {reference['error']:.1e} "
              f"({reference['primaries']} primaries: too few for a test of the physics, see step5_geant4)")
        # Two kernel runs with different seeds must agree.
        other = fmc_json(runs, "compare", number, started[0].split(":")[1], "--nsites", 1)["runs"][1]
        print(f"compare, 1 site: kernel with another seed {other['rate']:.3e} ± {other['error']:.1e}, "
              f"ratio {other['ratio']:.3f} ± {other['ratio_error']:.3f}, difference / error {other['pull']:+.2f}")
        results["compare: two kernel runs with different seeds agree within 4 errors"] = abs(other["pull"]) < 4
        # Rows per number of sites; warning when the runs do not hold the same numbers of sites.
        whole = fmc_json(runs, "compare", number, plain["identity"]["number"])
        same_classes = fmc_json(runs, "compare", number, started[0].split(":")[1])
        ok = bool(whole["per_class"])
        for line in whole["per_class"][:2]:
            single = fmc_json(runs, "compare", number, plain["identity"]["number"], "--nsites", line["nsites"])
            for entry, row in zip(line["runs"], single["runs"]):
                ok &= entry["id"] == row["id"] and close(entry["rate"], row["rate"]) and close(entry["error"], row["error"])
            ok &= ((line["runs"][1]["pull"] is None and single["runs"][1]["pull"] is None)
                   or close(line["runs"][1]["pull"], single["runs"][1]["pull"]))
        html = client.get(f"/compare?run={first_id}&run={plain_id}").get_data(as_text=True)
        results["compare: rows per number of sites equal the comparison of that number; shown first"] = bool(
            ok and "Per number of sites" in html
            and html.index("Per number of sites") < html.index("All numbers of sites together"))
        results["compare: warning when kernel classes and plain Geant4 are compared, none for like runs"] = (
            any("same numbers of sites" in warning for warning in whole["warnings"])
            and not any("same numbers of sites" in warning for warning in same_classes["warnings"])
            and "do not hold the same numbers of sites" in html)
        # Combined selection "1 or 2 sites": the sum of the two classes, for the table and the figures.
        both = fmc_json(runs, "compare", number, plain["identity"]["number"], "--nsites", "<=2")
        parts = [fmc_json(runs, "compare", number, plain["identity"]["number"], "--nsites", k) for k in (1, 2)]
        html = client.get(f"/compare?run={first_id}&run={plain_id}&nsites=-2").get_data(as_text=True)
        maps = list(csv.DictReader(io.StringIO(client.get(
            f"/figure/comparison_z.csv?run={first_id}&run={plain_id}&nsites=-2").get_data(as_text=True))))
        results["compare: selection 1 or 2 sites = sum of the classes; chosen on the page for table and figures"] = bool(
            both["nsites"] == -2 and both["label"] == "1 or 2 sites"
            and all(close(both["runs"][i]["rate"], parts[0]["runs"][i]["rate"] + parts[1]["runs"][i]["rate"])
                    for i in (0, 1))
            and "Selection: 1 or 2 sites" in html and "nsites=-2" in html and len(maps) > 0
            and client.get(f"/figure/comparison_map.png?run={first_id}&run={plain_id}&nsites=-2").status_code == 200
            and "1 or 2 sites" in client.get(f"/run/{first_id}").get_data(as_text=True))
        # Chooser of the Compare page: the reference is sent on its own and comes first.
        chosen = client.get(f"/api/compare?reference={plain_id}&run={first_id}&run={plain_id}").get_json()
        html = client.get(f"/compare?reference={plain_id}&run={first_id}").get_data(as_text=True)
        results["compare: run chooser with a reference of its own; reference first"] = (
            [row["id"] for row in chosen["runs"]] == [plain_id, first_id]
            and chosen == client.get(f"/api/compare?run={plain_id}&run={first_id}").get_json()
            and 'id="chooser"' in html and f'name="reference" value="{plain_id}" checked' in html
            and f'name="run" value="{first_id}" checked' in html)
        # Companions: auto by default, on, off; a form of an earlier version holds yes or no.
        lines = {value: [line for line in fmc_json(runs, "macro", "--config", "-", stdin=json.dumps(
            dict(companions=value)))["macro"].splitlines() if line.startswith("/fastmc/companions ")]
            for value in ("auto", "on", "off", True, False)}
        results["companions: auto by default; on and off; yes and no of earlier forms"] = (
            lines["auto"] == ["/fastmc/companions auto"] and lines["on"] == lines[True] == ["/fastmc/companions true"]
            and lines["off"] == lines[False] == ["/fastmc/companions false"]
            and "/fastmc/companions auto" in fmc_json(runs, "macro", "--config", "-", stdin="{}")["macro"]
            and "error" in fmc_json(runs, "macro", "--config", "-", stdin=json.dumps(dict(companions="maybe"))))

        # 7. settings file with another run folder; check of the page Setup
        other = directory / "other_runs"
        settings = dict(default="second", stores=dict(
            second=dict(kind="local", runs=str(other), software=str(ROOT), env="fastmc"),
            local=dict(kind="local", runs=str(runs), software=str(ROOT), env="fastmc")))
        os.environ["FASTMC_STORES"] = str(directory / "stores.json")
        response = client.post("/setup", data={
            "default": "second", "count": "2", "name_0": "second", "kind_0": "local", "runs_0": str(other),
            "software_0": str(ROOT), "env_0": "fastmc", "name_1": "local", "kind_1": "local",
            "runs_1": str(runs), "software_1": str(ROOT), "env_1": "fastmc"})
        results["page Setup saves the settings file"] = (
            response.status_code == 302 and json.loads((directory / "stores.json").read_text()) == settings)
        reader = FormReader()
        reader.feed(client.get("/new").get_data(as_text=True))
        data = post_data(reader.fields)
        data.update(n=["2000"], name=["elsewhere"])
        response = client.post("/new", data=data)
        elsewhere = wait_for(client, response.headers["Location"].rsplit("/", 1)[-1])
        ids = [row["id"] for row in client.get("/api/runs").get_json()["runs"]]
        results["settings file: new run goes to the other folder and is listed"] = (
            elsewhere["identity"]["id"] == "second:000001" and elsewhere["execution"]["state"] == "done"
            and (other / "000001" / "run.json").exists() and "second:000001" in ids and first_id in ids)
        mixed = client.get(f"/api/compare?run=second:000001&run={first_id}")
        results["compare works between two stores"] = mixed.status_code == 200
        locked = directory / "locked"
        locked.mkdir()
        locked.chmod(0o500)
        settings["stores"]["missing"] = dict(kind="local", runs=str(directory / "not_there"))
        settings["stores"]["locked"] = dict(kind="local", runs=str(locked))
        (directory / "stores.json").write_text(json.dumps(settings))
        html = client.get("/setup?check=1").get_data(as_text=True)
        results["Setup check reports a missing and a not writable folder"] = (
            f"folder {directory / 'not_there'} does not exist" in html
            and f"folder {locked} is not writable" in html
            and fmc_json(other, "check")["ok"] and not fmc_json(locked, "check")["ok"])
        locked.chmod(0o700)
        os.environ["FASTMC_STORES"] = str(directory / "no_settings.json")
        ids = [row["id"] for row in client.get("/api/runs").get_json()["runs"]]
        results["without a settings file: the default store only"] = (
            first_id in ids and all(run_id.startswith("local:") for run_id in ids))

        # 8. conversion of run folders of the first web application
        old = directory / "old_runs" / "20261127-101500"
        old.mkdir(parents=True)
        for name in ("events.h5", "events.mac", "events.log"):
            (old / name).write_bytes((folder / name).read_bytes())
        (old / "config.json").write_text(json.dumps(dict(
            name="old run", preset="paper", mode="kernel", em="livermore", particle="gamma",
            source="surface of the LXe cylinder", energy_MeV=1.0, spectrum="single energy", fv_radius=57.0,
            fv_height=134.0, window=True, window_min=0.0, window_max=250.0, nscatter=[1, 2], doppler=False,
            scattering_function=True, n=40000, threads=1, seed=5)))
        (old / "status.json").write_text(json.dumps(dict(state="done", started=1795774500.0, seconds=2.5)))
        target = directory / "converted"
        converted = fmc_json(target, "convert", "--from", old.parent)
        document = fmc_json(target, "status", 1)
        results["conversion: run number, run document, content kept"] = (
            converted == [dict(old="20261127-101500", id="local:000001", state="done")]
            and not old.exists() and document["identity"]["name"] == "old run"
            and document["results"]["selections"]["all"]["rate"] == headline["rate"]
            and (target / "000001" / "events.h5").read_bytes() == (folder / "events.h5").read_bytes()
            and (target / "000001" / "config.json").exists()
            and fmc_json(target, "convert", "--from", old.parent) == [])

        # 9. settings of the later steps: neutrons, event as a whole, sources, preset cryostat
        import backend
        reader = FormReader()
        reader.feed(client.get("/new").get_data(as_text=True))

        def form_macro(**changes):
            fields = post_data(reader.fields)
            for key, value in changes.items():
                if value is False:
                    fields.pop(key, None)
                else:
                    fields[key] = value if isinstance(value, list) else [str(value)]
            return client.post("/api/macro", data=fields)
        text = form_macro(preset="cryostat-ptfe", particle="neutron", energy_MeV=2, window=False,
                          neutron_min_energy_keV=25, neutron_secondaries=False, neutron_force_elastic="on",
                          follow_out="all", companions="on", companion_window_ms=0.5, veto_threshold_keV=3,
                          veto_thresholds="LXeSkin=100, Water=200", cluster_sites="on").get_json()["macro"]
        expected = ["/control/execute presets/cryostat.mac", "/fastmc/active/add LXeSkin",
                    "/control/execute presets/cryostat_source_ptfe.mac", "/gps/particle neutron",
                    "/fastmc/neutron/minEnergy 25 keV", "/fastmc/neutron/secondaries false",
                    "/fastmc/neutron/forceElastic true", "/fastmc/followOut all", "/fastmc/companions true",
                    "/fastmc/companionWindow 0.5 ms", "/fastmc/vetoThreshold 3 keV",
                    "/fastmc/vetoThreshold 100 keV LXeSkin", "/fastmc/vetoThreshold 200 keV Water",
                    "/fastmc/clusterSites true"]
        missing = [line for line in expected if line not in text.splitlines()]
        results["form: neutron, event and cryostat settings reach the macro"] = not missing
        if missing:
            print("lines not in the macro:", missing)
        spectrum_file = directory / "spectrum.txt"
        spectrum_file.write_text("0.1 0\n1 1\n5 0.2\n")
        isotope = form_macro(spectrum=backend.ISOTOPE, ion_z=27, ion_a=60).get_json()["macro"]
        from_file = form_macro(spectrum=backend.SPECTRUM_FILE, particle="neutron",
                               spectrum_file=spectrum_file).get_json()["macro"]
        results["form: isotope and spectrum file as source"] = (
            "/gps/ion 27 60 0 0" in isotope and "thresholdForVeryLongDecayTime" in isotope
            and "/gps/ene/mono 1 MeV" not in isotope
            and f"/gps/hist/file {spectrum_file}" in from_file and "/gps/particle neutron" in from_file)
        results["form: settings that do not go together are refused"] = all(
            form_macro(**changes).status_code == 400 for changes in (
                dict(particle="neutron", spectrum="Co-60"), dict(mode="analog-neutron"),
                dict(mode="analog-gamma", particle="neutron"), dict(follow_out="gamma"),
                dict(veto_thresholds="LXeSkin"), dict(spectrum=backend.SPECTRUM_FILE, spectrum_file="nothing.txt"),
                dict(spectrum=backend.ISOTOPE, ion_z=60, ion_a=27), dict(companion_window_ms=0)))
        older = {key: value for key, value in stored["settings"]["form"].items()
                 if key in ("preset", "mode", "em", "particle", "energy_MeV", "spectrum", "fv_radius",
                            "fv_height", "window", "window_min", "window_max", "nscatter", "doppler",
                            "scattering_function", "n", "threads", "seed")}
        results["form of a run of an earlier version: same macro"] = (
            fmc_json(runs, "macro", "--config", "-", stdin=json.dumps(older))["macro"]
            == stored["settings"]["macro"])
        fields = post_data(reader.fields)
        fields.pop("window", None)
        fields.update(name=["neutrons"], preset=["cryostat-innervessel"], particle=["neutron"],
                      energy_MeV=["2"], n=["1500"], seed=["11"], companions=["on"])
        response = client.post("/new", data=fields)
        neutron_id = response.headers.get("Location", "").rsplit("/", 1)[-1]
        neutron = wait_for(client, neutron_id) if response.status_code == 302 else None
        row = [r for r in client.get("/api/runs").get_json()["runs"] if r["id"] == neutron_id]
        html = client.get(f"/run/{neutron_id}").get_data(as_text=True) if neutron else ""
        results["neutron run in the cryostat from the form: finishes, listed, run page"] = bool(
            neutron and neutron["execution"]["state"] == "done"
            and neutron["results"]["selections"]["all"]["rate"] > 0
            and neutron["settings"]["form"]["companions"] == "on"
            and neutron["settings"]["form"]["follow_out"] == "neutron"
            and row and row[0]["source"] == "neutron, 2 MeV"
            and "Event as a whole" in html and "Neutrons" in html
            and all(client.get(f"/figure/{neutron_id}/{kind}.png").status_code == 200
                    for kind in ("spectrum", "positions", "weights", "c2"))
            and client.get("/figure/geometry.png?preset=cryostat-outervessel").status_code == 200)

        # 8. cross-sections of Geant4 stored with the run: tabs of the run page
        listed = stored["results"].get("physics") or {}
        tables = fmc.read_physics(folder / "events.h5")
        html = client.get(f"/run/{first_id}").get_data(as_text=True)
        results["run page: tabs with the cross-sections of Geant4, xenon first"] = bool(
            listed.get("gamma") and listed.get("neutron")
            and listed["gamma"]["materials"][0] == "LXe" and listed["neutron"]["materials"][0] == "LXe"
            and set(listed["gamma"]["processes"]) == {"phot", "compt", "conv", "Rayl"}
            and "hadElastic" in listed["neutron"]["processes"]
            and all(text in html for text in ('data-tab="gamma"', 'data-tab="neutron"', "Gamma attenuation",
                                              "Neutron cross-sections", "attenuation.png", "cross_sections.png")))
        same, total, per_gram = True, True, True
        for kind, particle in (("attenuation", "gamma"), ("cross_sections", "neutron")):
            table = tables[particle]
            for material in listed[particle]["materials"]:
                query = f"?material={material}"
                rows = list(csv.DictReader(io.StringIO(
                    client.get(f"/figure/{first_id}/{kind}.csv{query}").get_data(as_text=True))))
                grams = list(csv.DictReader(io.StringIO(
                    client.get(f"/figure/{first_id}/{kind}.csv{query}&unit=g").get_data(as_text=True))))
                entry = table["materials"][material]
                same &= np.array_equal([float(row["energy_MeV"]) for row in rows], table["energy"])
                summed = np.zeros(len(rows))
                for process, values in entry["curves"].items():
                    if not np.any(values > 0):
                        same &= process not in rows[0]
                        continue
                    same &= np.array_equal([float(row[process]) for row in rows], values)
                    summed += values
                total &= np.allclose([float(row["total"]) for row in rows], summed, rtol=1e-12, atol=0)
                per_gram &= np.allclose([float(row["total"]) for row in grams], summed / entry["density"],
                                        rtol=1e-12, atol=0)
        results["cross-section figures: the values of the event file, unchanged"] = bool(same)
        results["cross-section figures: total = sum of the processes; cm2/g = value / density"] = bool(
            total and per_gram)
        results["cross-section figures equal fmc figure; unknown material and unit refused"] = (
            all(client.get(f"/figure/{first_id}/{kind}.{fmt}?material=LXe").get_data()
                == fmc_bytes(runs, "figure", kind, number, "--format", fmt, "--stdout", "--material", "LXe")
                for kind in ("attenuation", "cross_sections") for fmt in ("png", "csv"))
            and client.get(f"/figure/{first_id}/attenuation.pdf").status_code == 200
            and client.get(f"/figure/{first_id}/attenuation.png?material=nothing").status_code == 400
            and "error" in fmc_json(runs, "figure", "attenuation", number, "--unit", "barn", "--stdout"))
        # A run of an earlier version: summary file and results without the tables.
        old_folder = runs / copy["identity"]["number"]
        with np.load(old_folder / "summary.npz") as handle:
            kept = {key: handle[key] for key in handle.files if not key.startswith("physics|")}
        np.savez_compressed(old_folder / "summary.npz", **kept)
        document = json.loads((old_folder / "run.json").read_text())
        document["results"].pop("physics")
        (old_folder / "run.json").write_text(json.dumps(document))
        html = client.get(f"/run/{copy['identity']['id']}").get_data(as_text=True)
        results["run without stored cross-sections: page says so, figure refused"] = (
            html.count("Not stored for this run") == 2
            and client.get(f"/figure/{copy['identity']['id']}/attenuation.png").status_code == 400
            and client.get(f"/figure/{copy['identity']['id']}/spectrum.png").status_code == 200)

        # another store chosen in the form: the values filled in stay, no run is made
        before = len(fmc_json(runs, "list"))
        fields = post_data(reader.fields)
        fields.update(name=["kept name"], energy_MeV=["2.5"], n=["12345"], jobs=["3"], reload=["1"])
        response = client.post("/new", data=fields)
        again = FormReader()
        again.feed(response.get_data(as_text=True))
        kept = post_data(again.fields)
        results["form sent again for another store: values kept, no run started"] = (
            response.status_code == 200 and len(fmc_json(runs, "list")) == before
            and kept.get("name") == ["kept name"] and kept.get("energy_MeV") == ["2.5"]
            and kept.get("n") == ["12345"] and kept.get("jobs") == ["3"])

        # delete from the run page
        results["delete of a run"] = (
            client.post(f"/run/{copy['identity']['id']}/delete").status_code == 302
            and not (runs / copy["identity"]["number"]).exists())

    for label, passed in results.items():
        print(f"  {'pass' if passed else 'FAIL'}  {label}")
    ok = all(results.values())
    print("\nPASS" if ok else "\nFAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
