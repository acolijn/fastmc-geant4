#!/usr/bin/env python3
"""Test of step 5e: runs of several jobs, merge, HTCondor, a store reached over ssh.

No cluster is needed. HTCondor and ssh are replaced by stand-ins (tests/fake): jobs are
processes on this machine, and "the other machine" is a second checkout of the software
with its own run folder, reached through the same command lines as STBC. What this cannot
show (a real worker node, real ssh, the real batch system) is tested after the installation
on STBC.

 1. A run of M jobs gives event tables identical to M single runs with the seeds
    seed, seed + 1, ...; primaries of the merged run = sum over the jobs.
 2. Results of the merged run = analysis/fmc.py on the M files together.
 3. One run as 1 job and as M jobs with other seeds: rates agree within errors.
 4. c^2 of the merged run against c^2 from the spread of the rates of the jobs.
 5. HTCondor: jobs are submitted, their state reaches run.json, the result equals that of
    the same jobs run locally. Job description as expected.
 6. A lost job: run incomplete with the primaries that finished; resubmit completes it.
 7. Job limit; stop of a run.
 8. Store over ssh: run started from the dashboard, Runs list, Run page with summary and
    figures, no event file on this machine; fetch gives identical files (checksums).
 9. Compare of a local run with a run of the other store = comparison on the event files.
10. Version check: other git hash = warning; uncommitted changes or other interface = refused.
11. Store not reachable: the dashboard works, local runs work, the other runs are marked.
12. Update of the software of the other store from the page Setup; log shown.
13. Run management from the pages: stop, edit name and tags, delete several, state "starting".
"""

import argparse
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "analysis"), str(ROOT / "webapp"), str(ROOT / "tests")]
FMC = [sys.executable, str(ROOT / "bin" / "fmc")]


def fmc_json(runs, *arguments, stdin=None, program=FMC):
    done = subprocess.run([*program, "--runs", str(runs), *map(str, arguments)], capture_output=True,
                          input=stdin, text=True)
    try:
        return json.loads(done.stdout)
    except ValueError:
        raise RuntimeError(f"fmc {' '.join(map(str, arguments))}: {done.stdout[-500:]} {done.stderr[-1500:]}") from None


def wait(runs, number, seconds=240, program=FMC, until=("done", "incomplete", "failed", "stopped")):
    for _ in range(seconds * 2):
        document = fmc_json(runs, "status", number, program=program)
        if document.get("execution", {}).get("state") in until:
            return document
        time.sleep(0.5)
    return document


def git(folder, *arguments):
    return subprocess.run(["git", "-C", str(folder), "-c", "user.name=test", "-c", "user.email=test@example.org",
                           *arguments], capture_output=True, text=True, check=True).stdout.strip()


def second_checkout(target):
    """A second checkout with the files of this working tree, all committed: the software of
    "the other machine"."""
    git(ROOT, "clone", "-q", str(ROOT), str(target))
    changed = git(ROOT, "ls-files", "-m", "-o", "-d", "--exclude-standard").splitlines()
    for name in changed:
        source = ROOT / name
        if source.is_symlink() or source.is_file():
            (target / name).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, target / name, follow_symlinks=False)
        elif not source.exists() and (target / name).exists():
            (target / name).unlink()
    # The update of this checkout in the test: no network, no build.
    (target / "install" / "update.sh").write_text("#!/bin/bash\necho 'stand-in update of the test'\n")
    git(target, "add", "-A")
    git(target, "commit", "-q", "--allow-empty", "-m", "state of the working tree under test")
    return target


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--exe", required=True)
    args = parser.parse_args()
    results = {}

    with tempfile.TemporaryDirectory() as directory:
        directory = Path(directory).resolve()
        runs = directory / "runs"
        exe = os.path.abspath(args.exe)
        os.environ.update(FASTMC_RUNS=str(runs), FASTMC_EXE=exe, FASTMC_STORES=str(directory / "stores.json"),
                          FASTMC_CACHE=str(directory / "cache"), FASTMC_SSH=str(ROOT / "tests" / "fake" / "ssh"),
                          FAKE_CONDOR=str(directory / "condor"),
                          PATH=str(ROOT / "tests" / "fake") + os.pathsep + os.environ["PATH"])
        os.environ.pop("FASTMC_WHERE", None)
        # Settings of the site, outside the checkout (FASTMC_SITE): extra lines of every job.
        site = directory / "site"
        site.mkdir()
        (site / "condor.extra").write_text('# comment, not copied\n+UseOS = "el9"\n+JobCategory = "medium"\n')
        os.environ["FASTMC_SITE"] = str(site)
        import backend
        import fmc
        import fmcrun
        import fmcstore
        from check_dashboard import FormReader, post_data
        from check_dashboard import same_tables as same

        def same_tables(a, b):
            return same(fmc.read_tables(a), fmc.read_tables(b))

        # ------------------------------------------------------------ 1 to 4: jobs and merge
        form = dict(n=60000, seed=21, nscatter=[1, 2])
        merged = fmc_json(runs, "submit", "--config", "-", "--jobs", 3, "--wait", stdin=json.dumps(form))
        folder = runs / merged["identity"]["number"]
        jobs = merged["execution"]["jobs"]
        results["3 jobs: seeds 21, 22, 23, 20000 primaries each, run done"] = (
            merged["execution"]["state"] == "done" and [job["seed"] for job in jobs] == [21, 22, 23]
            and [job["primaries"] for job in jobs] == [20000] * 3
            and merged["results"]["primaries"] == 60000)
        singles = []
        settings = backend.settings_of(backend.validate(form))
        for seed in (21, 22, 23):
            single = directory / f"single_{seed}.h5"
            fmcrun.run(exe, single, **{**settings, "n": 20000, "seed": seed})
            singles.append(single)
        results["event tables of the jobs identical to single runs with these seeds"] = all(
            same_tables(folder / job["events"], single) for job, single in zip(jobs, singles))
        together = fmc.load(singles)
        by_hand = fmc.score(together, together.select(nsites=1))
        stored = merged["results"]["selections"]["1"]
        results["merged results equal analysis/fmc.py on the files together"] = (
            together.primaries == 60000 and abs(stored["rate"] - by_hand["rate"]) <= 1e-12 * by_hand["rate"]
            and abs(stored["error"] - by_hand["error"]) <= 1e-9 * by_hand["error"])
        # The summary is made file by file: same numbers as from all files loaded together,
        # also the variance of the variance, c^2 against the number of primaries and the pair sums.
        whole = fmcstore.summarise(together, 1, (57.0, 134.0))
        with np.load(folder / "summary.npz") as handle:
            kept = {key: handle[key] for key in handle.files}
        results["summary made file by file equals the summary of all files together"] = bool(
            # A bin holds weights of very different size: the order of the sum shows at 1e-16 of the largest.
            all(np.allclose(kept[key], value, rtol=1e-9, equal_nan=True,
                            atol=1e-12 * float(np.nanmax(np.abs(np.asarray(value, dtype=float)), initial=0.0)))
                for key, value in whole[1].items() if key != "weight_names")
            and all(abs(merged["results"]["selections"][key][name] - numbers[name]) <= 1e-9 * abs(numbers[name])
                    for key, numbers in whole[0]["selections"].items()
                    for name in ("rate", "error", "c2", "vov", "weight_efficiency", "largest_share", "alpha")
                    if numbers[name]))
        one = fmc_json(runs, "submit", "--config", "-", "--wait", stdin=json.dumps(dict(form, seed=99)))
        a, b = one["results"]["selections"]["all"], merged["results"]["selections"]["all"]
        pull = (a["rate"] - b["rate"]) / np.hypot(a["error"], b["error"])
        results["1 job and 3 jobs with other seeds agree within 4 errors"] = abs(pull) < 4
        print(f"1 job {a['rate']:.3e} ± {a['error']:.1e}, 3 jobs {b['rate']:.3e} ± {b['error']:.1e}, "
              f"difference / error {pull:+.2f}")
        many = fmc_json(runs, "submit", "--config", "-", "--jobs", 16, "--wait",
                        stdin=json.dumps(dict(form, n=320000, seed=40)))
        many_folder = runs / many["identity"]["number"]
        rates = []
        for job in many["execution"]["jobs"]:
            run = fmc.load(many_folder / job["events"])
            rates.append(fmc.score(run)["rate"])
        rates = np.array(rates)
        m, total = len(rates), many["results"]["selections"]["all"]
        c2_spread = 320000 * (rates.var(ddof=1) / m) / rates.mean() ** 2
        tolerance = 3 * np.sqrt(2.0 / (m - 1))
        results["c² of the merged run equals c² from the spread over 16 jobs within 3 errors"] = (
            abs(c2_spread / total["c2"] - 1) < tolerance)
        print(f"c² merged {total['c2']:.1f}, from the spread of 16 jobs {c2_spread:.1f} "
              f"(ratio {c2_spread / total['c2']:.2f}, allowed 1 ± {tolerance:.2f})")

        # ------------------------------------------------------------ 5 to 7: HTCondor (stand-in)
        batch = fmc_json(runs, "submit", "--config", "-", "--jobs", 3, "--where", "condor", stdin=json.dumps(form))
        first_state = batch.get("execution", {}).get("state")
        number = batch["identity"]["number"]
        text = (runs / number / "condor.sub").read_text()
        results["HTCondor: job description"] = all(line in text for line in (
            f"executable = {runs / number / 'job.sh'}", "arguments = $(job)", "request_cpus = 1",
            "request_memory = 2 GB", '+UseOS = "el9"', '+JobCategory = "medium"', "queue job from (", "  000", "  002"))
        batch = wait(runs, number)
        ids = [str(job["batch_id"]) for job in batch["execution"]["jobs"]]
        results["HTCondor: run submitted, jobs get batch identities, run done"] = (
            first_state in ("queued", "running") and batch["execution"]["state"] == "done"
            and batch["execution"]["where"] == "condor" and len(set(ids)) == 3
            and all(identity.count(".") == 1 for identity in ids))
        results["HTCondor: result equals that of the same jobs run locally"] = (
            batch["results"]["selections"] == merged["results"]["selections"]
            and all(same_tables(runs / number / job["events"], single)
                    for job, single in zip(batch["execution"]["jobs"], singles)))

        # A merge killed on a worker node (memory limit): the job is done, the lock is left behind.
        document = json.loads((runs / number / "run.json").read_text())
        document["execution"].update(merged=False, state="merging")
        document["results"] = None
        (runs / number / "run.json").write_text(json.dumps(document))
        (runs / number / "summary.npz").unlink()
        (runs / number / ".lock").mkdir()
        owner = dict(host="worker.elsewhere", pid=1, job=None)
        (runs / number / ".lock" / "owner.json").write_text(json.dumps(owner))
        held = fmc_json(runs, "status", number)["execution"]["state"]   # owner not known: lock stays
        (runs / number / ".lock" / "owner.json").write_text(json.dumps(dict(owner, job=2)))
        taken = fmc_json(runs, "status", number)
        store = fmcstore.Store(runs)
        (runs / number / ".lock").mkdir()
        (runs / number / ".lock" / "owner.json").write_text(json.dumps(dict(host=socket.gethostname(), pid=os.getpid())))
        alive = store.lock(number)
        gone = subprocess.Popen([sys.executable, "-c", "pass"])
        gone.wait()
        (runs / number / ".lock" / "owner.json").write_text(json.dumps(dict(host=socket.gethostname(), pid=gone.pid)))
        dead = store.lock(number)
        store.unlock(number)
        results["lock left by a killed merge: taken over when its job or process is gone, run merged"] = (
            held == "merging" and taken["execution"]["state"] == "done"
            and taken["results"]["selections"] == merged["results"]["selections"]
            and alive is False and dead is True and not (runs / number / ".lock").exists())

        os.environ["FAKE_CONDOR_LOSE"] = "001"
        lost = fmc_json(runs, "submit", "--config", "-", "--jobs", 3, "--where", "condor", stdin=json.dumps(form))
        number = lost["identity"]["number"]
        del os.environ["FAKE_CONDOR_LOSE"]
        for _ in range(240):   # the batch system is asked at most every 30 s
            (runs / number / ".condor_q.json").unlink(missing_ok=True)
            lost = fmc_json(runs, "status", number)
            if lost["execution"]["state"] not in ("queued", "running", "merging"):
                break
            time.sleep(0.5)
        states = [job["state"] for job in lost["execution"]["jobs"]]
        results["lost job: failed, run incomplete with the primaries that finished"] = (
            lost["execution"]["state"] == "incomplete" and states == ["done", "failed", "done"]
            and lost["results"]["primaries"] == 40000 and lost["execution"]["primaries_done"] == 40000
            and "left the batch system" in lost["execution"]["jobs"][1]["error"])
        again = fmc_json(runs, "resubmit", number)
        again_state = again.get("execution", {}).get("state")
        again = wait(runs, number)
        results["resubmit runs only the failed job and completes the run"] = (
            again_state in ("queued", "running") and again["execution"]["state"] == "done"
            and again["results"]["selections"] == merged["results"]["selections"]
            and again["execution"]["jobs"][0]["batch_id"] == lost["execution"]["jobs"][0]["batch_id"]
            and again["execution"]["jobs"][1]["batch_id"] != lost["execution"]["jobs"][1]["batch_id"])
        refused = fmc_json(runs, "submit", "--config", "-", "--jobs", 201, "--where", "condor",
                           stdin=json.dumps(dict(form, n=10**6)))
        results["more than 200 jobs per run refused; no run folder left"] = (
            "at most 200" in refused.get("error", "") and len(fmc_json(runs, "list")) == 5)
        slow = fmc_json(runs, "submit", "--config", "-", "--jobs", 2, "--where", "condor",
                        stdin=json.dumps(dict(form, n=40_000_000)))
        number = slow["identity"]["number"]
        wait(runs, number, seconds=60, until=("running",))
        stopped = fmc_json(runs, "stop", number)
        time.sleep(1.0)
        left = subprocess.run(["condor_q", "-af", "ClusterId", "ProcId", "JobStatus", "HoldReason"],
                              capture_output=True, text=True).stdout
        results["stop: jobs removed from the batch system, run stopped"] = (
            stopped.get("execution", {}).get("state") == "stopped" and not left.strip()
            and "not finished" not in json.dumps(fmc_json(runs, "delete", number)))

        # ------------------------------------------------------------ 8 to 12: store over ssh
        other = second_checkout(directory / "other" / "fastmc-geant4")
        other_runs = directory / "other" / "runs"
        other_fmc = [sys.executable, str(other / "bin" / "fmc")]
        Path(os.environ["FASTMC_STORES"]).write_text(json.dumps(dict(default="local", stores=dict(
            local=dict(kind="local", runs=str(runs), software=str(ROOT)),
            stbc=dict(kind="ssh", host="stbc-test", runs=str(other_runs), software=str(other), run="condor",
                      fetch=str(directory / "fetched"))))))
        from dashboard import create_app
        client = create_app(token="secret").test_client()
        client.get("/?token=secret")

        reader = FormReader()
        page = client.get("/new?store=stbc")
        reader.feed(page.get_data(as_text=True))
        data = post_data(reader.fields)
        data.update(name=["on the other machine"], n=["60000"], seed=["21"], jobs=["3"], store=["stbc"])
        response = client.post("/new", data=data)
        results["ssh store: run of 3 jobs started from the form"] = response.status_code == 302
        if response.status_code != 302:
            print(response.get_data(as_text=True)[-1500:])
        remote_id = response.headers.get("Location", "/stbc:000001").rsplit("/", 1)[-1]
        remote = wait(other_runs, remote_id.split(":")[1], program=other_fmc)
        rows = {row["id"]: row for row in client.get("/api/runs").get_json()["runs"]}
        html = client.get(f"/run/{remote_id}").get_data(as_text=True)
        figures = [client.get(f"/figure/{remote_id}/{kind}.png").status_code
                   for kind in ("spectrum", "r2", "z", "positions", "c2", "weights")]
        here = [str(path) for path in list((directory / "cache").rglob("*")) + list(runs.rglob("*"))
                if remote_id.split(":")[1] in path.parts and path.suffix == ".h5"
                and str(path).startswith(str(directory / "cache"))]
        results["ssh store: run in the Runs list, page with summary and figures, no event file here"] = (
            remote["execution"]["state"] == "done" and remote["execution"]["where"] == "condor"
            and rows.get(remote_id, {}).get("state") == "done" and rows[remote_id]["jobs"] == 3
            and f"{remote['results']['selections']['all']['rate']:.4e}" in html and figures == [200] * 6
            and not here and (directory / "cache" / "stbc" / remote_id.split(":")[1] / "summary.npz").exists())
        results["ssh store: same result as the same run on this machine"] = (
            remote["results"]["selections"] == merged["results"]["selections"])
        response = client.post(f"/run/{remote_id}/fetch")
        fetched = directory / "fetched" / remote_id.split(":")[1]
        there = other_runs / remote_id.split(":")[1]
        names = [path.relative_to(there) for path in there.rglob("*") if path.is_file() and not path.name.startswith(".")]
        results["fetch: files identical to those of the other store, checksums reported equal"] = (
            response.status_code == 302 and "checksums+equal" in response.headers["Location"].replace("%20", "+")
            and len(names) > 9 and all((fetched / name).read_bytes() == (there / name).read_bytes() for name in names))

        local_id = one["identity"]["id"]
        compared = client.get(f"/api/compare?run={local_id}&run={remote_id}&nsites=1&high=250").get_json()
        expected = fmcstore.compare([runs / one["identity"]["number"], there], nsites=1, high=250, from_events=True)
        got, want = compared["runs"][1], expected["runs"][1]
        results["compare local run with run of the other store = comparison on the event files"] = all(
            abs(got[key] - want[key]) <= 1e-9 * abs(want[key]) for key in ("rate", "error", "ratio", "pull"))

        # The second checkout has a commit of its own: another git hash than this machine.
        warned = client.get("/new?store=stbc").get_data(as_text=True)
        allowed = client.post("/new", data=dict(data, n=["2000"], jobs=["1"]))
        results["other git hash on the other store: warning, run still started"] = (
            "has another version of fastmc" in warned and allowed.status_code == 302)
        wait(other_runs, 2, program=other_fmc)
        (other / "README.md").write_text((other / "README.md").read_text() + "\nchanged\n")
        dirty = client.post("/new", data=dict(data, n=["2000"], jobs=["1"]))
        results["uncommitted changes on the other store: run refused"] = (
            dirty.status_code == 400 and "uncommitted changes" in dirty.get_data(as_text=True)
            and len(fmc_json(other_runs, "list", program=other_fmc)) == 2)
        git(other, "checkout", "README.md")
        source = other / "analysis" / "fmcstore.py"
        source.write_text(source.read_text().replace(f"INTERFACE = {fmcstore.INTERFACE} ", "INTERFACE = 99 "))
        git(other, "commit", "-q", "-am", "another interface")
        interface = client.post("/new", data=dict(data, n=["2000"], jobs=["1"]))
        results["other fmc interface on the other store: run refused"] = (
            interface.status_code == 400 and "fmc interface 99" in interface.get_data(as_text=True)
            and len(fmc_json(other_runs, "list", program=other_fmc)) == 2)
        git(other, "reset", "-q", "--hard", "HEAD~1")

        response = client.post("/setup/update/stbc")
        for _ in range(40):
            setup = client.get("/setup?check=1").get_data(as_text=True)
            if "stand-in update of the test" in setup and "fastmc update: exit code 0" in setup:
                break
            time.sleep(0.25)
        results["Setup: update of the other store started, log and state shown"] = (
            response.status_code == 302 and "stand-in update of the test" in setup
            and "fastmc update: exit code 0" in setup and "not the version of this machine" in setup)

        settings = json.loads(Path(os.environ["FASTMC_STORES"]).read_text())
        settings["stores"]["stbc"]["host"] = "down"
        Path(os.environ["FASTMC_STORES"]).write_text(json.dumps(settings))
        front = client.get("/")
        listed = {row["id"]: row for row in client.get("/api/runs").get_json()["runs"]}
        reader = FormReader()
        reader.feed(client.get("/new").get_data(as_text=True))
        data = post_data(reader.fields)
        data.update(name=["while the other store is down"], n=["4000000"], seed=["77"])
        response = client.post("/new", data=data)
        results["other store not reachable: pages answer, its runs marked as last seen, local run starts"] = (
            front.status_code == 200 and "cannot be reached" in front.get_data(as_text=True)
            and listed.get(remote_id, {}).get("stale") is True and listed[local_id].get("stale") is None
            and client.get(f"/run/{local_id}").status_code == 200
            and client.get(f"/run/{remote_id}").status_code == 400 and response.status_code == 302)

        # ------------------------------------------------------------ 13: run management
        running_id = response.headers["Location"].rsplit("/", 1)[-1]
        number = running_id.split(":")[1]
        first = fmc_json(runs, "status", number)["execution"]["state"]
        wait(runs, number, seconds=60, until=("running",))
        page = client.get(f"/run/{running_id}").get_data(as_text=True)
        response = client.post(f"/run/{running_id}/stop")
        stopped = fmc_json(runs, "status", number)
        process = stopped["execution"]["jobs"][0]["batch_id"]
        time.sleep(0.5)
        gone = subprocess.run(["ps", "-p", str(process)], capture_output=True).returncode != 0
        results["local run: state starting (not queued), then running; stop from the page ends it"] = (
            first in ("starting", "running") and "Stop this run" in page and response.status_code == 302
            and stopped["execution"]["state"] == "stopped" and gone)
        response = client.post(f"/run/{running_id}/edit", data=dict(name="renamed", comment="a comment", tags="x, y"))
        identity = fmc_json(runs, "status", number)["identity"]
        results["edit of name, comment and tags from the page"] = (
            response.status_code == 302 and (identity["name"], identity["comment"], identity["tags"])
            == ("renamed", "a comment", ["x", "y"]) and fmc_json(runs, "status", number)["settings"]["macro"]
            == stopped["settings"]["macro"])
        response = client.post(f"/run/{running_id}/resubmit")
        again = wait(runs, number, seconds=30, until=("running",))
        results["stopped run started again from the page"] = (
            response.status_code == 302 and again["execution"]["state"] in ("starting", "running"))
        refused = client.post("/runs/delete", data=dict(run=[running_id, local_id]))
        results["delete of several runs: refused as a whole while one is running"] = (
            refused.status_code == 400 and (runs / one["identity"]["number"]).exists())
        client.post(f"/run/{running_id}/stop")
        response = client.post("/runs/delete", data=dict(run=[running_id, local_id]))
        results["delete of several runs from the Runs page"] = (
            response.status_code == 302 and not (runs / number).exists()
            and not (runs / one["identity"]["number"]).exists() and folder.exists())

    for label, passed in results.items():
        print(f"  {'pass' if passed else 'FAIL'}  {label}")
    ok = all(results.values())
    print("\nPASS" if ok else "\nFAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
