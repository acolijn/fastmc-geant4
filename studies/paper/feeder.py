#!/usr/bin/env python
"""Submits the runs of the paper (runplan.py) on STBC through `fmc submit`, keeping the jobs of
the user in the queue below the limit. Every run appears in the run list with the name, tags and
comment of the plan. Started on the login node, next to the run store:

    nohup python studies/paper/feeder.py --runs /data/xenon/acolijn/fastmc/runs > feeder.out 2>&1 &

State (run numbers per label): feeder_state.json, log: feeder.log, both in the folder given by
--state (default: the parent of the run store, folder production-v1). Each cycle: `fmc list`,
resubmit of failed jobs (at most twice per run), submit of the next runs while there is room.
Ends when every run is submitted and finished.
"""
import argparse
import getpass
import json
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import runplan  # noqa: E402

# Kernel runs first (short), the long plain runs in between so that they start early.
ORDER = ["X2", "X4", "N2", "N4", "N6", "S2", "S4", "X1", "X3", "N1", "N3", "N5", "X5", "X6", "S5", "N7",
         "R4", "S1", "S3"] + [label for label in runplan.RUNS if label[0] in "PZF"]
LIMIT = 390
CYCLE = 300


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--runs", required=True)
    parser.add_argument("--state")
    args = parser.parse_args()
    folder = Path(args.state) if args.state else Path(args.runs).resolve().parent / "production-v1"
    folder.mkdir(exist_ok=True)
    state_file, log_file = folder / "feeder_state.json", folder / "feeder.log"
    command = [sys.executable, str(HERE.parents[1] / "bin" / "fmc"), "--runs", args.runs, "--store", "stbc"]
    assert sorted(ORDER) == sorted(runplan.RUNS), "ORDER must hold every run of the plan once"

    def log(*text):
        with open(log_file, "a") as handle:
            handle.write(time.strftime("%Y-%m-%d %H:%M:%S ") + " ".join(map(str, text)) + "\n")

    def fmc(*arguments, stdin=None):
        done = subprocess.run([*command, *map(str, arguments)], input=stdin, capture_output=True, text=True,
                              timeout=3600)
        return json.loads(done.stdout)

    def queued():
        out = subprocess.run(["condor_q", getpass.getuser(), "-af", "ClusterId"], capture_output=True, text=True,
                             timeout=120)
        if out.returncode:
            raise RuntimeError("condor_q failed")
        return len(out.stdout.split())

    state = json.loads(state_file.read_text()) if state_file.exists() else dict(submitted={}, resubmitted={},
                                                                                 refused={})
    log("feeder started,", len(ORDER), "runs,", len(state["submitted"]), "submitted before")
    while True:
        try:
            rows = {row["number"]: row for row in fmc("list")}
            for label, number in state["submitted"].items():
                row = rows.get(number)
                if row and row["state"] == "incomplete" and state["resubmitted"].get(label, 0) < 2:
                    fmc("resubmit", number)
                    state["resubmitted"][label] = state["resubmitted"].get(label, 0) + 1
                    log("resubmitted failed jobs of", row["id"], label)
            for label in ORDER:
                if label in state["submitted"] or label in state["refused"]:
                    continue
                run = runplan.RUNS[label]
                if queued() + run["jobs"] > LIMIT:
                    break
                document = fmc("submit", "--config", "-", "--jobs", run["jobs"], "--where", "condor",
                               "--name", run["name"], "--comment", run["comment"], "--tags", ",".join(run["tags"]),
                               stdin=json.dumps(run["form"]))
                if "error" in document:
                    state["refused"][label] = document["error"]
                    log("REFUSED", label, document["error"])
                else:
                    state["submitted"][label] = document["identity"]["number"]
                    log("submitted", document["identity"]["id"], run["name"], run["jobs"], "jobs")
                state_file.write_text(json.dumps(state, indent=1))
            state_file.write_text(json.dumps(state, indent=1))
            unfinished = [label for label, number in state["submitted"].items()
                          if rows.get(number) is None
                          or rows[number]["state"] in ("queued", "starting", "running", "merging")]
            waiting = [label for label in ORDER if label not in state["submitted"] and label not in state["refused"]]
            if not waiting and not unfinished:
                log("all runs finished")
                return
        except Exception as error:  # noqa: BLE001  (the next cycle tries again)
            log("cycle failed:", repr(error)[:300])
        time.sleep(CYCLE)


if __name__ == "__main__":
    main()
