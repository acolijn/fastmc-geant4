#!/usr/bin/env python3
"""Stand-in for HTCondor in the tests: condor_submit, condor_q and condor_rm (links to this
file). Jobs are processes on this machine; the state is kept in the folder FAKE_CONDOR.

FAKE_CONDOR_LOSE: job numbers (comma separated, as in the queue list) that are accepted but
never run, like a job removed by the batch system.
"""
import json
import os
import signal
import subprocess
import sys
from pathlib import Path

STATE = Path(os.environ["FAKE_CONDOR"])
STATE.mkdir(parents=True, exist_ok=True)
JOBS = STATE / "jobs.json"
(STATE / "calls.log").open("a").write(" ".join([Path(sys.argv[0]).name, *sys.argv[1:]]) + "\n")


def load():
    return json.loads(JOBS.read_text()) if JOBS.exists() else {}


def running(jobs):
    """Jobs whose process exists and is not a zombie."""
    result = {}
    for identity, pid in jobs.items():
        if pid is None:
            continue
        state = subprocess.run(["ps", "-o", "stat=", "-p", str(pid)], capture_output=True, text=True).stdout.strip()
        if state and not state.startswith("Z"):
            result[identity] = pid
    return result


def submit(path):
    settings, queue, inside = {}, [], False
    for line in Path(path).read_text().splitlines():
        line = line.strip()
        if inside:
            if line == ")":
                inside = False
            else:
                queue.append(line)
        elif line.startswith("queue job from"):
            inside = True
        elif "=" in line and not line.startswith("#"):
            key, _, value = line.partition("=")
            settings[key.strip()] = value.strip()
    jobs = load()
    cluster = 1000 + len({identity.split(".")[0] for identity in jobs})
    lost = [item for item in os.environ.get("FAKE_CONDOR_LOSE", "").split(",") if item]
    for index, job in enumerate(queue):
        pid = None
        if job not in lost:
            out = open(Path(settings["initialdir"]) / settings["output"].replace("$(job)", job), "w")
            pid = subprocess.Popen([settings["executable"], job], cwd=settings["initialdir"], stdout=out,
                                   stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                                   start_new_session=True).pid
        jobs[f"{cluster}.{index}"] = pid
    JOBS.write_text(json.dumps(jobs))
    print(f"Submitting job(s){'.' * len(queue)}\n{len(queue)} job(s) submitted to cluster {cluster}.")


def main():
    program, arguments = Path(sys.argv[0]).name, sys.argv[1:]
    if program == "condor_submit":
        submit(arguments[0])
    elif program == "condor_q":
        wanted = [a for a in arguments[:arguments.index("-af")] if a.isdigit()] if "-af" in arguments else []
        fields = arguments[arguments.index("-af") + 1:] if "-af" in arguments else []
        for identity in running(load()):
            cluster, process = identity.split(".")
            if wanted and cluster not in wanted:
                continue
            values = dict(ClusterId=cluster, ProcId=process, JobStatus="2", HoldReason="undefined")
            print(" ".join(values[field] for field in fields))
    elif program == "condor_rm":
        jobs = load()
        for identity in arguments:
            pid = jobs.get(identity)
            if pid:
                try:
                    os.killpg(pid, signal.SIGTERM)
                except (ProcessLookupError, PermissionError):
                    pass
        print(f"{len(arguments)} job(s) marked for removal")
    return 0


if __name__ == "__main__":
    sys.exit(main())
