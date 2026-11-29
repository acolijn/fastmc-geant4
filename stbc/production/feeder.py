"""Feeds the paper jobs (notes: jobs.md of the kernel session, 29 November 2026) to HTCondor
on STBC through `fmc`, keeping the queue of the user below the limit. Started by the dashboard
session under the user's standing go-ahead. State: state.json next to this file; log: feeder.log.

Every cycle: `fmc list` (brings finished runs to their merged state), resubmit of failed jobs
(at most twice per run), submit of the next runs of the list while there is room in the queue.
Ends when every run of the list is submitted and none is unfinished.
"""
import json
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
SOFTWARE = HERE.parent / "fastmc-geant4"
RUNS = HERE.parent / "runs"
FMC = [sys.executable, str(SOFTWARE / "bin" / "fmc"), "--runs", str(RUNS), "--store", "stbc"]
STATE = HERE / "state.json"
LIMIT = 390          # jobs of the user in the queue (the limit of fmc is 400)
CYCLE = 300          # seconds


def log(*text):
    with open(HERE / "feeder.log", "a") as handle:
        handle.write(time.strftime("%Y-%m-%d %H:%M:%S ") + " ".join(str(t) for t in text) + "\n")


def fmc(*arguments, stdin=None):
    done = subprocess.run([*FMC, *map(str, arguments)], input=stdin, capture_output=True, text=True, timeout=3600)
    return json.loads(done.stdout)


def queued():
    import getpass
    out = subprocess.run(["condor_q", getpass.getuser(), "-af", "ClusterId"], capture_output=True, text=True,
                         timeout=120)
    if out.returncode != 0:
        raise RuntimeError("condor_q failed")
    return len(out.stdout.split())


def jobs_list(defaults, isotope):
    base = dict(defaults, fv_radius=57.0, fv_height=134.0, threads=1, spectrum="single energy", particle="gamma",
                window=True, window_min=0.0, window_max=250.0, companions=False, cluster_sites=False,
                doppler=False, kernel_rayleigh=False, track_electrons=False, passive_scatters=True,
                scattering_function=True, rayleigh=True, em="livermore", preset="paper")
    matched = dict(em="standard", rayleigh=False)
    kernel_b = dict(mode="kernel", scattering_function=True, cluster_sites=True, nscatter=[1, 2, 3, 4])
    neutron = dict(particle="neutron", window_min=1.0, window_max=100.0)
    kernel_n = dict(neutron, mode="kernel", nscatter=[1, 2, 3], follow_out="neutron", neutron_secondaries=True,
                    neutron_force_elastic=False, companions=True, cluster_sites=True)
    plain_n = dict(neutron, mode="analog-deposits")
    kernel_d = dict(kernel_b, companions=True)
    cobalt = dict(preset="shielded", spectrum=isotope, ion_z=27, ion_a=60, window_max=500.0)
    rows = [
        # name, jobs, primaries, first seed, settings
        ("A2 kernel 1.5 MeV matched", 200, 100000000, 4000,
         dict(matched, mode="kernel", scattering_function=False, nscatter=[1, 2, 3], energy_MeV=1.5)),
        ("A4 kernel 1.0 MeV matched", 200, 100000000, 5000,
         dict(matched, mode="kernel", scattering_function=False, nscatter=[1, 2, 3], energy_MeV=1.0)),
        ("B2 kernel 1.5 MeV realistic", 200, 100000000, 6000, dict(kernel_b, energy_MeV=1.5)),
        ("B5 plain deposits 1.0 MeV realistic", 75, 2000000000, 9000, dict(mode="analog-deposits", energy_MeV=1.0)),
        ("B6 kernel 1.0 MeV realistic", 200, 100000000, 10000, dict(kernel_b, energy_MeV=1.0)),
        ("B3 kernel 1.5 MeV Doppler", 100, 50000000, 7000, dict(kernel_b, energy_MeV=1.5, doppler=True)),
        ("B4 kernel 1.5 MeV kernel Rayleigh", 100, 50000000, 8000, dict(kernel_b, energy_MeV=1.5, kernel_rayleigh=True)),
        ("C1 plain neutrons 2 MeV cryostat", 40, 20000000, 11000, dict(plain_n, preset="cryostat-innervessel", energy_MeV=2.0)),
        ("C2 kernel neutrons 2 MeV cryostat", 100, 2000000, 12000, dict(kernel_n, preset="cryostat-innervessel", energy_MeV=2.0)),
        ("C3 plain neutrons 5 MeV cryostat", 40, 20000000, 13000, dict(plain_n, preset="cryostat-innervessel", energy_MeV=5.0)),
        ("C4 kernel neutrons 5 MeV cryostat", 100, 2000000, 14000, dict(kernel_n, preset="cryostat-innervessel", energy_MeV=5.0)),
        ("C5 plain neutrons 2 MeV shielded", 40, 20000000, 15000, dict(plain_n, preset="shielded", energy_MeV=2.0)),
        ("C6 kernel neutrons 2 MeV shielded", 100, 2000000, 16000, dict(kernel_n, preset="shielded", energy_MeV=2.0)),
        ("C7 plain neutrons 2 MeV bare xenon", 20, 10000000, 17000, dict(plain_n, preset="paper", energy_MeV=2.0)),
        ("C8 kernel neutrons 2 MeV bare xenon", 50, 1000000, 18000, dict(kernel_n, preset="paper", energy_MeV=2.0)),
        ("D2 kernel 1 MeV shielded", 100, 20000000, 20000, dict(kernel_d, preset="shielded", energy_MeV=1.0)),
        ("D3 kernel 1 MeV shielded no passive scatters", 50, 10000000, 21000,
         dict(kernel_d, preset="shielded", energy_MeV=1.0, passive_scatters=False)),
        ("D5 kernel 1 MeV cryostat", 100, 20000000, 23000, dict(kernel_d, preset="cryostat-innervessel", energy_MeV=1.0)),
        ("D7 kernel Co-60 shielded", 100, 10000000, 25000, dict(kernel_d, **cobalt, nscatter=[1, 2, 3, 4, 5])),
        ("D1 plain deposits 1 MeV shielded", 200, 4000000000, 19000, dict(mode="analog-deposits", preset="shielded", energy_MeV=1.0)),
        ("D4 plain deposits 1 MeV cryostat", 200, 4000000000, 22000,
         dict(mode="analog-deposits", preset="cryostat-innervessel", energy_MeV=1.0)),
        ("D6 plain deposits Co-60 shielded", 150, 1000000000, 24000, dict(cobalt, mode="analog-deposits")),
    ]
    return [(name, jobs, dict(base, **settings, n=n, seed=seed)) for name, jobs, n, seed, settings in rows]


def main():
    state = json.loads(STATE.read_text()) if STATE.exists() else dict(submitted={}, resubmitted={}, refused={})
    choices = fmc("choices")
    isotope = [text for text in choices["spectra"] if text.lower().startswith("isotope")][0]
    todo = jobs_list(choices["defaults"], isotope)
    if "--check" in sys.argv:
        for name, jobs, form in todo:
            macro = fmc("macro", "--config", "-", stdin=json.dumps(form))
            print(name, "|", jobs, "jobs |", macro.get("error") or "macro ok")
        return
    log("feeder started,", len(todo), "runs in the list,", len(state["submitted"]), "submitted before")
    while True:
        try:
            rows = {row["number"]: row for row in fmc("list")}
            ours = {name: rows.get(number) for name, number in state["submitted"].items()}
            for name, row in ours.items():
                if row and row["state"] == "incomplete" and state["resubmitted"].get(name, 0) < 2:
                    fmc("resubmit", row["number"])
                    state["resubmitted"][name] = state["resubmitted"].get(name, 0) + 1
                    log("resubmitted failed jobs of", row["id"], name)
            for name, jobs, form in todo:
                if name in state["submitted"] or name in state["refused"]:
                    continue
                if queued() + jobs > LIMIT:
                    break   # in the order of the list: wait for room
                document = fmc("submit", "--config", "-", "--jobs", jobs, "--where", "condor", "--name", name,
                               "--comment", "paper production, jobs.md of the kernel session", stdin=json.dumps(form))
                if "error" in document:
                    state["refused"][name] = document["error"]
                    log("REFUSED", name, document["error"])
                else:
                    state["submitted"][name] = document["identity"]["number"]
                    log("submitted", document["identity"]["id"], name, jobs, "jobs,", form["n"], "primaries")
                STATE.write_text(json.dumps(state, indent=1))
            STATE.write_text(json.dumps(state, indent=1))
            unfinished = [name for name, row in ours.items()
                          if row is None or row["state"] in ("queued", "starting", "running", "merging")]
            waiting = [name for name, _, _ in todo if name not in state["submitted"] and name not in state["refused"]]
            if not waiting and not unfinished and len(ours) == len(state["submitted"]):
                log("all runs of the list are finished")
                return
        except Exception as error:  # noqa: BLE001  (the next cycle tries again)
            log("cycle failed:", repr(error)[:300])
        time.sleep(CYCLE)


if __name__ == "__main__":
    main()
