"""Run store of fastmc: run folders, run documents, summary files, starting runs.

This is the logic behind the command-line program `fmc` (bin/fmc). It runs where
the data are; the dashboard only calls `fmc` and shows what it gives.

A store is a folder with one folder per run:

    <runs>/<number>/run.json      run document: identity, provenance, settings, execution,
                                  results, files. Written by this module only.
                   /summary.npz   standard histograms and per-primary sums (see summarise)
                   /events.mac    the macro that was executed
                   /events.log    output of the application
                   /events.h5     weighted events
                   /jobs/000.json state of job 0, written by the job itself
                   /figures/      figures made by `fmc figure`

A run of more than one job has events_000.mac, .log, .h5, events_001.*, ... instead of
events.*: the same settings with seed + job number and a share of the primaries. Every job
writes its own state file, so jobs that run at the same time never write the same file.
When the last job has ended the run is merged: the summary is made from the event files of
all finished jobs, and run.json gets the results.

Run numbers are six digits, sequential per store. The identity of a run is
<store>:<number>, for example local:000003.

Two interfaces keep the place of the data and the way of running apart:
Store (a folder with run folders) and Runner (how the jobs of a run are executed). Built:
Store on a local folder, LocalRunner (a subprocess), CondorRunner (HTCondor jobs).
"""

import getpass
import json
import math
import os
import re
import resource
import shutil
import signal
import socket
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def site_folder():
    """Folder with the settings of a batch site (site.sh, condor.extra), outside the checkout:
    $FASTMC_SITE, else <home>/site with <home> = $FASTMC_HOME or the folder that holds the
    checkout. Examples of both files: cluster/ in the repository."""
    if os.environ.get("FASTMC_SITE"):
        return Path(os.environ["FASTMC_SITE"])
    return Path(os.environ.get("FASTMC_HOME") or ROOT.parent) / "site"
FMC = ROOT / "bin" / "fmc"
INTERFACE = 2   # version of the fmc command-line interface; raised when commands or output change
SCHEMA = 1      # version of the layout of run.json and summary.npz

# Edges in keV of the standard histogram of the summed deposit. Selections on the deposit
# made from a summary file use these edges. The last bin takes everything above 3 MeV.
EDGES = ([float(e) for e in range(0, 50)] + [float(e) for e in range(50, 500, 10)]
         + [float(e) for e in range(500, 3001, 50)] + [math.inf])
# Fine histogram of the summed deposit, for figures only: 1 keV bins up to 3 MeV. Figures
# rebin it to a width that is a whole number of keV (BIN_WIDTHS).
FINE_MAX = 3000
BIN_WIDTHS = (1, 2, 5, 10, 20, 50, 100)
UP_TO = (2, 3)      # combined selections "1 to k sites", stored as class -k
MAX_CLASSES = 8     # numbers of sites with their own histograms (the smallest ones present)
# States of a job: queued (in a batch system), starting (local process not yet in the event
# loop), running, done, failed, stopped. A run also has: merging (jobs ended, summary not yet
# made) and incomplete (some jobs done, some failed or stopped; results from the done ones).
ACTIVE = ("queued", "starting", "running")
UNFINISHED = ACTIVE + ("merging",)
STATES = UNFINISHED + ("done", "incomplete", "failed", "stopped")
LOCK_SECONDS = 1800   # a merge lock older than this is from a merge that died


def run_state(jobs, merged=True, merge_error=None):
    """State of a run from the states of its jobs."""
    states = [job["state"] for job in jobs]
    if any(state in ACTIVE for state in states):
        if any(state not in ("queued", "starting") for state in states):
            return "running"
        return "starting" if "starting" in states else "queued"
    if not merged:
        return "merging"
    if merge_error or "done" not in states:
        return "stopped" if "stopped" in states and not merge_error else "failed"
    return "done" if all(state == "done" for state in states) else "incomplete"


def job_stem(document, job):
    """Name without suffix of the macro, log and event file of a job."""
    return "events" if len(document["execution"]["jobs"]) == 1 else f"events_{int(job['job']):03d}"


def job_macro(document, job):
    """The macro of a job: the macro of the run document with the seed, the number of
    primaries and the output file of the job. For a run of one job that is the macro itself."""
    text = document["settings"]["macro"]
    if len(document["execution"]["jobs"]) == 1:
        return text
    n, seed = int(job["primaries"]), int(job["seed"])
    for pattern, line in ((r"/random/setSeeds \d+ \d+", f"/random/setSeeds {seed} {seed + 7919}"),
                          (r"/run/printProgress \d+", f"/run/printProgress {max(1, n // 10)}"),
                          (r"/fastmc/output/file \S+", f"/fastmc/output/file {job['events']}"),
                          (r"/run/beamOn \d+", f"/run/beamOn {n}")):
        text, count = re.subn(rf"^{pattern}$", line, text, flags=re.MULTILINE)
        if count != 1:
            raise FmcError(f"macro of the run document: {count} lines match {pattern!r}, expected one")
    return text


class FmcError(Exception):
    """An error to report to the caller of fmc (no traceback)."""


def _modules():
    """analysis/fmc.py, analysis/fmcrun.py and webapp/backend.py (form of a run)."""
    for folder in (ROOT / "analysis", ROOT / "webapp"):
        if str(folder) not in sys.path:
            sys.path.insert(0, str(folder))
    import backend
    import fmc
    import fmcrun

    return fmc, fmcrun, backend


def clean(value):
    """A structure that json can write: numpy types converted, infinity and NaN as null."""
    if isinstance(value, dict):
        return {str(key): clean(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [clean(item) for item in value]
    if hasattr(value, "tolist"):
        return clean(value.tolist())
    if isinstance(value, float) and not math.isfinite(value):
        return None
    return value


def write_atomic(path, text):
    """Write a file so that a reader never sees half of it."""
    path = Path(path)
    temporary = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    temporary.write_text(text)
    os.replace(temporary, path)


# --------------------------------------------------------------------------- version
def executable(exe=None):
    return Path(exe or os.environ.get("FASTMC_EXE")
                or ROOT / "build" / "examples" / "detector" / "detector").expanduser()


def _git(*arguments):
    try:
        return subprocess.run(["git", "-C", str(ROOT), *arguments], capture_output=True, text=True,
                              timeout=20, check=True).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return None


def geant4_version():
    """Version of the Geant4 installation of this environment, or None."""
    for program in (Path(sys.executable).parent / "geant4-config", "geant4-config"):
        try:
            return subprocess.run([str(program), "--version"], capture_output=True, text=True,
                                  timeout=20, check=True).stdout.strip()
        except (OSError, subprocess.SubprocessError):
            continue
    return None


def version(exe=None):
    """What `fmc version` gives, and what the provenance block of run.json stores."""
    changes = _git("status", "--porcelain", "--untracked-files=no")
    return dict(interface=INTERFACE, schema=SCHEMA, git_hash=_git("rev-parse", "HEAD"),
                git_dirty=None if changes is None else bool(changes),
                geant4_version=geant4_version(), host=socket.gethostname(),
                software=str(ROOT), executable=str(executable(exe)),
                executable_exists=executable(exe).exists())


def update(start=False, tests=False):
    """State and log of the update of this software folder (install/update.sh: git pull,
    build, a short test run; with tests: the whole test suite). start: begin an update; it
    goes on when the caller leaves. The log is build/update.log."""
    log = ROOT / "build" / "update.log"
    noted = ROOT / "build" / "update.json"

    def running():
        try:
            os.kill(int(json.loads(noted.read_text())["pid"]), 0)
            return True
        except (OSError, ValueError, KeyError):
            return False

    if start:
        if running():
            raise FmcError("an update of the software is running")
        script = ROOT / "install" / "update.sh"
        log.parent.mkdir(exist_ok=True)
        with open(log, "w") as handle:
            process = subprocess.Popen(
                ["bash", "-c", 'bash "$0" "$@"; echo "fastmc update: exit code $?"', str(script),
                 *(["--tests"] if tests else [])],
                stdin=subprocess.DEVNULL, stdout=handle, stderr=subprocess.STDOUT, start_new_session=True,
                cwd=ROOT)
        write_atomic(noted, json.dumps(dict(pid=process.pid, started=time.strftime("%Y-%m-%d %H:%M:%S"))))
    lines = log.read_text(errors="replace").splitlines() if log.exists() else []
    state = "never"
    if running():
        state = "running"
    elif lines:
        match = re.fullmatch(r"fastmc update: exit code (\d+)", lines[-1].strip())
        state = "failed" if not match or match.group(1) != "0" else "done"
    started = None
    if noted.exists():
        try:
            started = json.loads(noted.read_text()).get("started")
        except ValueError:
            pass
    return dict(state=state, started=started, log="\n".join(lines[-80:]), version=version())


# --------------------------------------------------------------------------- runners
def _now():
    return time.strftime("%Y-%m-%d %H:%M:%S")


def _fmc(store, *arguments):
    """Command line of fmc for this store."""
    return [sys.executable, str(FMC), "--runs", str(store.runs), "--store", store.name,
            "--exe", str(store.exe), *map(str, arguments)]


class Runner:
    """A way of running the jobs of a run."""

    name = ""
    first_state = "queued"   # state of a job between submit and the start of its process

    def check(self, store, jobs):
        """Raise FmcError if a run of this many jobs cannot be started."""

    def start(self, store, number, jobs):
        """Start jobs (list of job numbers) of a run that has its run document. Returns at once."""
        raise NotImplementedError

    def refresh(self, store, number, document):
        """Mark jobs that the document calls unfinished but that are known to be gone."""

    def ended(self, store, number, job):
        """True if the process of this job, on another machine, is known to exist no longer
        (asked for a lock that the job left behind). Not known: False."""
        return False

    def stop(self, store, number, jobs):
        """End the processes of unfinished jobs (list of job entries)."""
        raise NotImplementedError


class LocalRunner(Runner):
    """A subprocess on this machine, detached from the caller, that runs the jobs in turn."""

    name = "local"
    first_state = "starting"

    def check(self, store, jobs):
        limit = int(os.environ.get("FASTMC_MAX_LOCAL_JOBS", 50))
        if jobs > limit:
            raise FmcError(f"{jobs} jobs: at most {limit} for a local run (the jobs run one after another)")

    def start(self, store, number, jobs):
        arguments = [argument for job in jobs for argument in ("--job", job)]
        process = subprocess.Popen(_fmc(store, "execute", number, *arguments),
                                   stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                   stderr=subprocess.DEVNULL, start_new_session=True)
        store.write_batch(number, {job: process.pid for job in jobs}, host=socket.gethostname())

    @staticmethod
    def _alive(job):
        if job.get("host") != socket.gethostname() or not job.get("batch_id"):
            return True
        try:
            os.kill(int(job["batch_id"]), 0)
        except ProcessLookupError:
            return False
        except (PermissionError, ValueError):
            pass
        return True

    def refresh(self, store, number, document):
        for job in document["execution"]["jobs"]:
            if job["state"] in ACTIVE and not self._alive(job):
                store.write_job(number, job["job"], state="failed", finished=_now(),
                                error="the process of this job is gone", only_if=job["state"])

    def stop(self, store, number, jobs):
        for process in {int(job["batch_id"]) for job in jobs
                        if job.get("batch_id") and job.get("host") == socket.gethostname()}:
            try:
                if os.getpgid(process) == process:
                    os.killpg(process, signal.SIGTERM)   # the fmc process and the application
                else:
                    os.kill(process, signal.SIGTERM)
            except (ProcessLookupError, PermissionError):
                pass


class CondorRunner(Runner):
    """One HTCondor job per job of the run. The job runs `fmc execute RUN --job K` on a
    worker node, in the environment set up by setup_fastmc.sh of the software folder.

    Settings, from the environment (set them in site.sh of the site folder, see site_folder()):
      FASTMC_MAX_JOBS        jobs per run, default 200
      FASTMC_MAX_USER_JOBS   jobs of this user in the queue, default 400
      FASTMC_CONDOR_MEMORY   memory request per job, default 2 GB
    Lines of the file condor.extra of the site folder are added to every job description
    (job category, operating system and the like).
    """

    name = "condor"
    first_state = "queued"
    QUEUE_SECONDS = 30    # the batch system is asked for the state of a run at most this often
    # JobStatus of HTCondor.
    STATUS = {1: "idle", 2: "running", 3: "removed", 4: "completed", 5: "held", 6: "transferring output",
              7: "suspended"}

    @staticmethod
    def _run(*command, timeout=120):
        try:
            done = subprocess.run(command, capture_output=True, text=True, timeout=timeout)
        except FileNotFoundError:
            raise FmcError(f"{command[0]} not found: no HTCondor on this machine") from None
        except subprocess.SubprocessError as error:
            raise FmcError(f"{command[0]}: {error}") from None
        if done.returncode != 0:
            raise FmcError(f"{' '.join(command[:2])} failed: {(done.stderr or done.stdout).strip()[-600:]}")
        return done.stdout

    def check(self, store, jobs):
        limit = int(os.environ.get("FASTMC_MAX_JOBS", 200))
        if jobs > limit:
            raise FmcError(f"{jobs} jobs: at most {limit} per run (FASTMC_MAX_JOBS)")
        user_limit = int(os.environ.get("FASTMC_MAX_USER_JOBS", 400))
        queued = len(self._run("condor_q", getpass.getuser(), "-af", "ClusterId").split())
        if queued + jobs > user_limit:
            raise FmcError(f"{queued} jobs of {getpass.getuser()} in the queue, {jobs} more would pass the "
                           f"limit of {user_limit} (FASTMC_MAX_USER_JOBS)")

    def description(self, store, number, jobs, threads=1):
        """Text of the job description (submit file) and of the script that a job runs."""
        folder = store.folder(number)
        setup = ROOT / "setup_fastmc.sh"
        script = "\n".join([
            "#!/bin/bash",
            "# Job of a fastmc run; made by fmc, do not edit.",
            f"source {setup}" if setup.exists() else "# no setup_fastmc.sh in the software folder",
            f"exec {' '.join(_quote(part) for part in _fmc(store, 'execute', number))} --job \"$1\"", ""])
        extra = site_folder() / "condor.extra"
        lines = ["# Job description of a fastmc run; made by fmc, do not edit.",
                 "universe = vanilla",
                 f"executable = {folder / 'job.sh'}",
                 "arguments = $(job)",
                 f"initialdir = {folder}",
                 "output = jobs/$(job).out",
                 "error = jobs/$(job).err",
                 "log = condor.log",
                 "getenv = false",
                 f"request_cpus = {int(threads)}",
                 f"request_memory = {os.environ.get('FASTMC_CONDOR_MEMORY', '2 GB')}",
                 f"batch_name = fastmc-{store.name}-{number}"]
        if extra.exists():
            lines += [line for line in extra.read_text().splitlines() if line.strip() and not line.startswith("#")]
        lines += ["queue job from (", *[f"  {int(job):03d}" for job in jobs], ")", ""]
        return "\n".join(lines), script

    def start(self, store, number, jobs):
        folder = store.folder(number)
        threads = int(store.read(number)["settings"]["form"].get("threads", 1))
        text, script = self.description(store, number, jobs, threads)
        (folder / "jobs").mkdir(exist_ok=True)
        (folder / "job.sh").write_text(script)
        (folder / "job.sh").chmod(0o755)
        (folder / "condor.sub").write_text(text)
        output = self._run("condor_submit", str(folder / "condor.sub"))
        match = re.search(r"submitted to cluster (\d+)", output)
        if not match:
            raise FmcError(f"condor_submit: no cluster number in its output: {output.strip()[-300:]}")
        store.write_batch(number, {job: f"{match.group(1)}.{index}" for index, job in enumerate(jobs)})
        (folder / ".condor_q.json").unlink(missing_ok=True)

    def queue(self, store, number, clusters):
        """{batch id: (JobStatus, HoldReason)} of the jobs of these clusters in the queue, or
        None if the batch system does not answer. Kept for QUEUE_SECONDS."""
        kept = store.folder(number) / ".condor_q.json"
        if kept.exists() and time.time() - kept.stat().st_mtime < self.QUEUE_SECONDS:
            return json.loads(kept.read_text())
        try:
            output = self._run("condor_q", *sorted(clusters), "-af", "ClusterId", "ProcId", "JobStatus",
                               "HoldReason")
        except FmcError:
            return None
        queue = {}
        for line in output.splitlines():
            parts = line.split(None, 3)
            if len(parts) >= 3 and parts[2].isdigit():
                queue[f"{parts[0]}.{parts[1]}"] = [int(parts[2]), parts[3] if len(parts) > 3 else ""]
        write_atomic(kept, json.dumps(queue))
        return queue

    def refresh(self, store, number, document):
        unfinished = [job for job in document["execution"]["jobs"] if job["state"] in ACTIVE and job.get("batch_id")]
        if not unfinished:
            return
        queue = self.queue(store, number, {str(job["batch_id"]).split(".")[0] for job in unfinished})
        if queue is None:
            return
        for job in unfinished:
            status, reason = queue.get(str(job["batch_id"]), (None, ""))
            if status == 5:
                error = f"held by the batch system: {reason}"
            elif status in (None, 3, 4):
                # Not in the queue any more. The job writes its state as its last action: read it again.
                if store.read_job(number, job["job"]).get("state", job["state"]) not in ACTIVE:
                    continue
                error = "the job left the batch system without finishing (see jobs/*.err and condor.log)"
            else:
                continue
            store.write_job(number, job["job"], state="failed", finished=_now(), error=error,
                            only_if=job["state"])

    def ended(self, store, number, job):
        """The batch system is asked now, without the kept answer: the job is not in the
        queue any more, or it is held (ended by the batch system, for instance over its
        memory limit). A held job is removed from the queue."""
        if not job.get("batch_id"):
            return False
        identity = str(job["batch_id"])
        try:
            output = self._run("condor_q", identity.split(".")[0], "-af", "ClusterId", "ProcId", "JobStatus")
        except FmcError:
            return False
        status = {f"{parts[0]}.{parts[1]}": parts[2] for parts in map(str.split, output.splitlines())
                  if len(parts) >= 3}.get(identity)
        if status == "5":
            try:
                self._run("condor_rm", identity)
            except FmcError:
                pass
        return status in (None, "3", "4", "5")

    def stop(self, store, number, jobs):
        identities = [str(job["batch_id"]) for job in jobs if job.get("batch_id")]
        if identities:
            self._run("condor_rm", *identities)
        (store.folder(number) / ".condor_q.json").unlink(missing_ok=True)


def _quote(text):
    import shlex

    return shlex.quote(str(text))


RUNNERS = {"local": LocalRunner, "condor": CondorRunner}


# --------------------------------------------------------------------------- store
class Store:
    """A folder with run folders."""

    def __init__(self, runs, name="local", exe=None):
        self.runs = Path(runs).expanduser().resolve()
        self.name = name
        self.exe = executable(exe)

    # -- folders and numbers
    def folder(self, number):
        if not re.fullmatch(r"\d{6}", str(number)):
            raise FmcError(f"not a run number: {number!r} (six digits)")
        return self.runs / str(number)

    def numbers(self):
        if not self.runs.is_dir():
            return []
        return sorted(path.name for path in self.runs.iterdir()
                      if re.fullmatch(r"\d{6}", path.name) and (path / "run.json").exists())

    def allocate(self):
        """Make the folder of a new run and return its number. Creating a folder either
        succeeds or fails as a whole, so two programs never get the same number."""
        self.runs.mkdir(parents=True, exist_ok=True)
        while True:
            used = [int(path.name) for path in self.runs.iterdir() if re.fullmatch(r"\d{6}", path.name)]
            number = f"{max(used, default=0) + 1:06d}"
            try:
                (self.runs / number).mkdir()
                return number
            except FileExistsError:
                continue

    # -- run document
    def read(self, number):
        """The run document, with the state of each job as the job itself wrote it."""
        path = self.folder(number) / "run.json"
        if not path.exists():
            raise FmcError(f"no run {self.name}:{number} in {self.runs}")
        document = json.loads(path.read_text())
        form = document.get("settings", {}).get("form")
        if form is not None:   # settings this run lacks: filled in as they were when it ran
            _, _, backend = _modules()
            for key, value in backend.OLDER_RUN_DEFAULTS.items():
                form.setdefault(key, value)
        execution = document["execution"]
        for job in execution["jobs"]:
            job.update(self.read_job(number, job["job"]))
        execution["state"] = run_state(execution["jobs"], execution.get("merged", True),
                                       execution.get("merge_error"))
        return document

    def write(self, number, document):
        write_atomic(self.folder(number) / "run.json", json.dumps(clean(document), indent=1))

    def files(self, number):
        folder = self.folder(number)
        return [dict(name=str(path.relative_to(folder)), bytes=path.stat().st_size)
                for path in sorted(folder.rglob("*"))
                if path.is_file() and not path.name.startswith(".")]

    # -- state of a job: one file per job, written by the job
    def job_path(self, number, job):
        return self.folder(number) / "jobs" / f"{int(job):03d}.json"

    def read_job(self, number, job):
        """State of a job from its own file, with the batch identity that the submitter noted."""
        try:
            state = json.loads(self.job_path(number, job).read_text())
        except (OSError, ValueError):
            state = {}
        try:
            noted = json.loads((self.folder(number) / "jobs" / "batch.json").read_text()).get(str(int(job)))
        except (OSError, ValueError):
            noted = None
        if noted and not state.get("batch_id"):
            state.update(batch_id=noted["batch_id"], **({"host": noted["host"]} if noted.get("host") and
                                                        not state.get("host") else {}))
        return state

    def write_batch(self, number, identities, host=None):
        """Note the batch identities of jobs just submitted ({job: identity}). A file of its
        own, written by the submitter only: the state files belong to the jobs."""
        path = self.folder(number) / "jobs" / "batch.json"
        path.parent.mkdir(exist_ok=True)
        try:
            noted = json.loads(path.read_text())
        except (OSError, ValueError):
            noted = {}
        noted.update({str(int(job)): dict(batch_id=identity, host=host) for job, identity in identities.items()})
        write_atomic(path, json.dumps(noted, indent=1))

    def write_job(self, number, job, only_if=None, **changes):
        """Change the state file of a job. only_if: only when the job is in this state now
        (a job that has ended is not set back by a late caller)."""
        present = self.read_job(number, job)
        if only_if is not None and present.get("state", only_if) != only_if:
            return present
        present.update(job=int(job), **changes)
        path = self.job_path(number, job)
        path.parent.mkdir(exist_ok=True)
        write_atomic(path, json.dumps(clean(present), indent=1))
        return present

    def lock(self, number, wait=0.0, job=None):
        """Take the lock of a run folder (merge, change of name). True if taken.
        The lock is a folder with a note on its owner: host, process and, for a merge at the
        end of a job, that job. A lock whose owner is gone is taken over (lock_dead)."""
        path = self.folder(number) / ".lock"
        end = time.time() + wait
        while True:
            try:
                path.mkdir()
                write_atomic(path / "owner.json", json.dumps(dict(
                    host=socket.gethostname(), pid=os.getpid(), job=job, time=_now())))
                return True
            except FileExistsError:
                if self.lock_dead(number):
                    self.unlock(number)
                    continue
            if time.time() >= end:
                return False
            time.sleep(0.1)

    def lock_dead(self, number):
        """True if the lock of a run is left behind by a process that no longer exists:
        older than LOCK_SECONDS; or its process, on this machine, is gone; or it was taken by
        a job that the batch system has ended (a merge killed on a worker node)."""
        path = self.folder(number) / ".lock"
        try:
            if time.time() - path.stat().st_mtime > LOCK_SECONDS:
                return True
            owner = json.loads((path / "owner.json").read_text())
        except (OSError, ValueError):
            return False   # just taken or just released: the age decides
        if owner.get("host") == socket.gethostname():
            try:
                os.kill(int(owner["pid"]), 0)
            except ProcessLookupError:
                return True
            except (PermissionError, ValueError, KeyError, TypeError):
                pass
            return False
        if owner.get("job") is None:
            return False
        document = self.read(number)
        entry = [job for job in document["execution"]["jobs"] if job["job"] == owner["job"]]
        return bool(entry) and RUNNERS.get(document["execution"]["where"], Runner)().ended(self, number, entry[0])

    def unlock(self, number):
        path = self.folder(number) / ".lock"
        try:
            (path / "owner.json").unlink(missing_ok=True)
            path.rmdir()
        except OSError:
            pass

    # -- new run
    def document(self, number, form, name="", comment="", tags=(), where="local", jobs=1):
        """The run document of a new run, from the settings of the form."""
        _, fmcrun, backend = _modules()
        form = backend.validate(form)
        if where not in RUNNERS:
            raise FmcError(f"unknown way of running: {where!r} (known: {sorted(RUNNERS)})")
        jobs = int(jobs)
        if not 1 <= jobs <= form["n"]:
            raise FmcError(f"number of jobs must be between 1 and the number of primaries ({form['n']})")
        text, em = fmcrun.macro("events.h5", **backend.settings_of(form))
        information = version(self.exe)
        first = RUNNERS[where].first_state
        share, rest = divmod(form["n"], jobs)
        return dict(
            schema=SCHEMA,
            identity=dict(store=self.name, number=number, id=f"{self.name}:{number}", name=name,
                          comment=comment, tags=list(tags), user=getpass.getuser(),
                          date=time.strftime("%Y-%m-%d %H:%M:%S")),
            provenance={key: information[key] for key in
                        ("git_hash", "git_dirty", "interface", "geant4_version", "host",
                         "software", "executable")},
            settings=dict(form=form, macro=text, em=em),
            execution=dict(where=where, state=first, merged=False, primaries=form["n"], cpu_seconds=None,
                           wall_seconds=None,
                           jobs=[dict(job=k, seed=form["seed"] + k, primaries=share + (k < rest),
                                      batch_id=None, host=None, state=first, cpu_seconds=None,
                                      wall_seconds=None, started=None, finished=None, error=None,
                                      events="events.h5" if jobs == 1 else f"events_{k:03d}.h5")
                                 for k in range(jobs)]),
            results=None,
            files=[])

    def submit(self, form, name="", comment="", tags=(), where="local", wait=False, jobs=1):
        """Create a run and start it. wait: run it here and return when it is finished."""
        if not self.exe.exists():
            raise FmcError(f"application not found: {self.exe} (build it, or give --exe)")
        _, _, backend = _modules()
        form = backend.validate(form)   # before a number is taken
        if where not in RUNNERS:
            raise FmcError(f"unknown way of running: {where!r} (known: {sorted(RUNNERS)})")
        runner = RUNNERS[where]()
        if not wait:
            runner.check(self, int(jobs))
        number = self.allocate()
        try:
            self.write(number, self.document(number, form, name, comment, tags, where, jobs))
            if wait:
                self.execute(number)
            else:
                runner.start(self, number, list(range(int(jobs))))
        except Exception:
            shutil.rmtree(self.folder(number), ignore_errors=True)
            raise
        return self.status(number)

    def execute(self, number, jobs=None):
        """Run jobs of a run here, one after another, and wait for them; then merge the run if
        no job is left. jobs: job numbers; default all jobs that have not started."""
        document = self.read(number)
        if jobs is None:
            jobs = [job["job"] for job in document["execution"]["jobs"] if job["state"] in ("queued", "starting")]
        for job in jobs:
            self.run_job(number, int(job))
        self.merge(number, job=int(jobs[-1]) if jobs else None)
        return self.read(number)

    def run_job(self, number, job):
        """Run one job here. The macro executed is that of the run document (job_macro), so
        the document alone defines the run. The job writes its own state file only."""
        _, fmcrun, _ = _modules()
        folder = self.folder(number)
        document = self.read(number)
        entries = {entry["job"]: entry for entry in document["execution"]["jobs"]}
        if job not in entries:
            raise FmcError(f"run {document['identity']['id']} has no job {job}")
        entry = entries[job]
        if entry["state"] not in ("queued", "starting"):
            return entry   # stopped or started by another process in the meantime
        stem = job_stem(document, entry)
        (folder / f"{stem}.mac").write_text(job_macro(document, entry))
        local = document["execution"]["where"] == "local"
        self.write_job(number, job, state="running", host=socket.gethostname(), started=_now(),
                       finished=None, error=None, **(dict(batch_id=os.getpid()) if local else {}))
        before = resource.getrusage(resource.RUSAGE_CHILDREN)
        start = time.time()
        try:
            fmcrun.execute(self.exe, folder / f"{stem}.mac", document["settings"]["em"], data=ROOT / "data")
            used = resource.getrusage(resource.RUSAGE_CHILDREN)
            changes = dict(state="done", cpu_seconds=(used.ru_utime + used.ru_stime)
                           - (before.ru_utime + before.ru_stime))
        except Exception as error:  # noqa: BLE001  (the reason goes into the state of the job)
            changes = dict(state="failed", error=str(error)[-3000:])
        return self.write_job(number, job, only_if="running", finished=_now(),
                              wall_seconds=time.time() - start, **changes)

    def merge(self, number, force=False, job=None):
        """When no job of the run is unfinished: make the summary from the event files of the
        finished jobs and complete the run document. Returns True if this call did it.
        Several jobs can end at the same moment: a lock lets one of them merge."""
        document = self.read(number)
        execution = document["execution"]
        if any(job["state"] in ACTIVE for job in execution["jobs"]):
            return False
        if execution.get("merged", True) and not force:
            return False
        if not self.lock(number, job=job):
            return False
        try:
            document = self.read(number)
            execution = document["execution"]
            if any(job["state"] in ACTIVE for job in execution["jobs"]):
                return False
            done = [job for job in execution["jobs"] if job["state"] == "done"]
            execution.update(merged=True, merge_error=None)
            document["results"] = None
            if done:
                try:
                    document["results"] = self.summarise(number)
                    version_in_log = _version_in_log(self.folder(number) / f"{job_stem(document, done[0])}.log")
                    document["provenance"]["geant4_version"] = (
                        version_in_log or document["provenance"]["geant4_version"])
                except Exception as error:  # noqa: BLE001  (the reason goes into the document)
                    execution["merge_error"] = f"no summary: {error}"[-3000:]
            execution.update(
                state=run_state(execution["jobs"], True, execution["merge_error"]),
                primaries_done=sum(job["primaries"] for job in done),
                cpu_seconds=sum(job.get("cpu_seconds") or 0.0 for job in execution["jobs"]),
                wall_seconds=sum(job.get("wall_seconds") or 0.0 for job in execution["jobs"]))
            document["files"] = self.files(number)
            self.write(number, document)
            document["files"] = self.files(number)
            self.write(number, document)   # with the final size of run.json itself
            return True
        finally:
            self.unlock(number)

    def resubmit(self, number):
        """Start the failed and stopped jobs of a run again; the finished jobs are kept."""
        document = self.read(number)
        execution = document["execution"]
        if execution["state"] in UNFINISHED:
            raise FmcError(f"run {document['identity']['id']} is not finished (state {execution['state']})")
        again = [job for job in execution["jobs"] if job["state"] in ("failed", "stopped")]
        if not again:
            raise FmcError(f"run {document['identity']['id']} has no failed or stopped job")
        runner = RUNNERS[execution["where"]]()
        runner.check(self, len(again))
        try:
            runner.stop(self, number, again)   # a held job is still in the batch system
        except (FmcError, NotImplementedError):
            pass
        folder = self.folder(number)
        for job in again:
            for suffix in (".h5", ".log"):
                (folder / f"{job_stem(document, job)}{suffix}").unlink(missing_ok=True)
            self.write_job(number, job["job"], state=runner.first_state, batch_id=None, host=None,
                           started=None, finished=None, error=None, cpu_seconds=None, wall_seconds=None)
        self.write_batch(number, {job["job"]: None for job in again})
        stored = json.loads((folder / "run.json").read_text())
        stored["execution"].update(merged=False, merge_error=None)
        self.write(number, stored)
        runner.start(self, number, [job["job"] for job in again])
        return self.status(number)

    def stop(self, number):
        """End the unfinished jobs of a run. Jobs that are done are kept, and merged."""
        document = self.read(number)
        execution = document["execution"]
        unfinished = [job for job in execution["jobs"] if job["state"] in ACTIVE]
        if not unfinished:
            raise FmcError(f"run {document['identity']['id']} has no unfinished job (state {execution['state']})")
        RUNNERS.get(execution["where"], LocalRunner)().stop(self, number, unfinished)
        for job in unfinished:
            self.write_job(number, job["job"], state="stopped", finished=_now(), error="stopped by the user")
        self.merge(number)
        return self.status(number)

    def edit(self, number, name=None, comment=None, tags=None):
        """Change name, comment or tags of a run. Nothing else of a run document can be changed."""
        if not self.lock(number, wait=20.0):
            raise FmcError(f"run {self.name}:{number} is being merged; try again")
        try:
            stored = json.loads((self.folder(number) / "run.json").read_text())
            for key, value in (("name", name), ("comment", comment), ("tags", tags)):
                if value is not None:
                    stored["identity"][key] = value
            self.write(number, stored)
        finally:
            self.unlock(number)
        return self.status(number)

    # -- reading runs
    def status(self, number):
        """The run document with the present state: progress of running jobs, list of files."""
        document = self.read(number)
        execution = document["execution"]
        if execution["state"] in ACTIVE:
            RUNNERS.get(execution["where"], Runner)().refresh(self, number, document)
            document = self.read(number)
            execution = document["execution"]
        if execution["state"] == "merging" and self.merge(number):
            document = self.read(number)
            execution = document["execution"]
        if execution["state"] in UNFINISHED:
            done = 0.0
            for job in execution["jobs"]:
                job["progress"] = 1.0 if job["state"] == "done" else 0.0 if job["state"] not in ACTIVE else (
                    _progress(self.folder(number) / f"{job_stem(document, job)}.log", job["primaries"]))
                done += job["progress"] * job["primaries"]
            execution["progress"] = done / max(1, execution["primaries"])
            document["files"] = self.files(number)
        document["folder"] = str(self.folder(number))
        return document

    def list(self):
        """One short row per run, newest first: what the Runs table shows."""
        _, _, backend = _modules()
        rows = []
        for number in reversed(self.numbers()):
            try:
                document = self.status(number)
                form, execution = document["settings"]["form"], document["execution"]
                jobs = execution["jobs"]
                row = dict(id=document["identity"]["id"], store=self.name, number=number,
                           name=document["identity"]["name"], date=document["identity"]["date"],
                           tags=document["identity"].get("tags", []),
                           mode=form.get("mode"), preset=form.get("preset"),
                           source=backend.source_label(form), primaries=execution["primaries"],
                           primaries_done=execution.get("primaries_done"),
                           state=execution["state"], progress=execution.get("progress"),
                           where=execution.get("where"), jobs=len(jobs),
                           jobs_done=sum(job["state"] == "done" for job in jobs),
                           jobs_failed=sum(job["state"] in ("failed", "stopped") for job in jobs),
                           git_hash=document["provenance"].get("git_hash"),
                           rate=None, error=None, alpha=None, alpha_call=None, cpu_per_primary_s=None)
            except (FmcError, ValueError, KeyError, TypeError) as error:
                rows.append(dict(id=f"{self.name}:{number}", store=self.name, number=number,
                                 state="unreadable", error=str(error)))
                continue
            if document.get("results"):
                headline = document["results"]["selections"]["all"]
                row.update(rate=headline["rate"], error=headline["error"], alpha=headline["alpha"],
                           alpha_call=headline["alpha_call"],
                           cpu_per_primary_s=document["results"]["cpu_per_primary_s"])
            rows.append(row)
        return rows

    def delete(self, numbers):
        """Remove finished runs with their folders. Nothing is removed if one is not finished."""
        documents = [self.status(number) for number in numbers]
        for document in documents:
            if document["execution"]["state"] in UNFINISHED:
                raise FmcError(f"run {document['identity']['id']} is not finished: stop it first")
        for number in numbers:
            shutil.rmtree(self.folder(number))
        return dict(deleted=[document["identity"]["id"] for document in documents])

    def checksums(self, number):
        """SHA-256 of every file of a run folder."""
        import hashlib

        result = {}
        for entry in self.files(number):
            digest = hashlib.sha256()
            with open(self.folder(number) / entry["name"], "rb") as handle:
                while block := handle.read(1 << 20):
                    digest.update(block)
            result[entry["name"]] = digest.hexdigest()
        return dict(id=f"{self.name}:{number}", folder=str(self.folder(number)), files=result)

    # -- summary
    def events(self, number):
        """The events of a run, read with analysis/fmc.py."""
        fmc, _, _ = _modules()
        document = self.read(number)
        paths = [self.folder(number) / job["events"] for job in document["execution"]["jobs"]
                 if job["state"] == "done"]
        if not paths:
            raise FmcError(f"run {document['identity']['id']} has no finished job")
        missing = [str(path) for path in paths if not path.exists()]
        if missing:
            raise FmcError(f"event file missing: {', '.join(missing)}")
        return fmc.load(paths)

    def summarise(self, number, write=True):
        """Make the summary of a run from its event files; returns the results block."""
        import numpy as np

        fmc, _, _ = _modules()
        document = self.read(number)
        form = document["settings"]["form"]
        paths = [self.folder(number) / job["events"] for job in document["execution"]["jobs"]
                 if job["state"] == "done"]
        if not paths:
            raise FmcError(f"run {document['identity']['id']} has no finished job")
        missing = [str(path) for path in paths if not path.exists()]
        if missing:
            raise FmcError(f"event file missing: {', '.join(missing)}")
        # Position bins from the fiducial volume of the form (a centred cylinder), so that
        # runs with the same fiducial volume have the same bins and can be divided.
        try:
            fiducial = (float(form["fv_radius"]), float(form["fv_height"]))
        except (KeyError, TypeError, ValueError):
            fiducial = None
        # One job file at a time: the memory needed is that of one file, whatever the run.
        total, position = None, None
        for path in paths:
            part = fmc.load([path])
            if position is None:
                position = position_edges(part, fiducial)
            total = combine(total, partial(part, *position))
            del part
        results, arrays = finish(total, int(form.get("threads", 1)))
        # Cross-sections of Geant4: the same in every job file, taken from the first one.
        listed, stored = physics_arrays(fmc.read_physics(paths[0]))
        results["physics"] = listed
        arrays.update(stored)
        if write:
            folder = self.folder(number)
            temporary = folder / f".summary.{os.getpid()}.npz"
            np.savez_compressed(temporary, **arrays)
            os.replace(temporary, folder / "summary.npz")
        return results

    def summary(self, number, from_events=False):
        """The numbers of the Run page. Default: as stored in the run document when the run
        finished; from_events: computed again from the event files."""
        document = self.read(number)
        if from_events:
            results = self.summarise(number, write=False)
        else:
            results = document.get("results")
            if results is None:
                raise FmcError(f"run {document['identity']['id']} has no results "
                               f"(state {document['execution']['state']})")
        return dict(id=document["identity"]["id"], source="events" if from_events else "summary",
                    results=clean(results))

    def check(self):
        """State of the store, for the page Setup."""
        result = dict(store=self.name, runs=str(self.runs), exists=self.runs.is_dir(), writable=False,
                      number_of_runs=0, free_GB=None, version=version(self.exe))
        if result["exists"]:
            result["writable"] = os.access(self.runs, os.W_OK | os.X_OK)
            result["number_of_runs"] = len(self.numbers())
            result["free_GB"] = shutil.disk_usage(self.runs).free / 1e9
        problems = []
        if not result["exists"]:
            problems.append(f"folder {self.runs} does not exist")
        elif not result["writable"]:
            problems.append(f"folder {self.runs} is not writable")
        if not result["version"]["executable_exists"]:
            problems.append(f"application {self.exe} not found")
        result.update(ok=not problems, problems=problems)
        return result

    # -- run folders of the Streamlit version
    def convert(self, source=None):
        """Give run folders of the first web application (config.json, status.json, events.*)
        a run number and a run document. The folder is renamed; its content is kept."""
        _, fmcrun, backend = _modules()
        source = Path(source).expanduser().resolve() if source else self.runs
        converted = []
        if not source.is_dir():
            return converted
        old = sorted(path for path in source.iterdir()
                     if path.is_dir() and (path / "config.json").exists()
                     and not (path / "run.json").exists())
        for path in old:
            config = json.loads((path / "config.json").read_text())
            status = json.loads((path / "status.json").read_text()) if (path / "status.json").exists() else {}
            number = self.allocate()
            folder = self.folder(number)
            folder.rmdir()
            path.rename(folder)
            form = backend.validate(backend.form_of_run(config))
            document = self.document(number, form, name=config.get("name", ""),
                                     comment=f"converted from run folder {path.name} of the first web application")
            started = status.get("started")
            if started:
                document["identity"]["date"] = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(started))
            # The software that made the run is not known; the macro is the one that was executed.
            document["provenance"].update(git_hash=None, git_dirty=None, converted_from=path.name,
                                          geant4_version=_version_in_log(folder / "events.log"))
            if (folder / "events.mac").exists():
                document["settings"]["macro"] = (folder / "events.mac").read_text()
            state = status.get("state", "failed")
            state = state if state in ("done", "failed") else "failed"
            job = document["execution"]["jobs"][0]
            job.update(state=state, error=status.get("error"), started=document["identity"]["date"])
            document["execution"].update(state=state, merged=True, wall_seconds=status.get("seconds"))
            self.write(number, document)
            if state == "done":
                try:
                    document["results"] = self.summarise(number)
                except Exception as error:  # noqa: BLE001
                    job.update(state="failed", error=f"no summary: {error}")
                    document["execution"]["state"] = "failed"
            document["files"] = self.files(number)
            self.write(number, document)
            converted.append(dict(old=path.name, id=document["identity"]["id"],
                                  state=document["execution"]["state"]))
        return converted


def _progress(log, primaries):
    """Fraction of the primaries done, from the log of the application."""
    last = 0
    if Path(log).exists():
        for line in open(log, errors="replace"):
            if "--> Event" in line and "starts" in line:
                try:
                    last = max(last, int(line.split("--> Event")[1].split()[0]))
                except ValueError:
                    pass
    return min(1.0, last / max(1, int(primaries)))


def _version_in_log(log):
    """Geant4 version as the application printed it."""
    if Path(log).exists():
        for line in open(log, errors="replace"):
            match = re.search(r"Geant4 version Name:\s*(\S+)", line)
            if match:
                numbers = re.fullmatch(r"geant4-(\d+)-(\d+)(?:-patch-(\d+))?", match.group(1))
                if numbers:
                    return ".".join(str(int(k)) for k in numbers.groups(default="0"))
                return match.group(1)
    return None


# --------------------------------------------------------------------------- summary
def selection_numbers(fmc, run, mask, calls_per_primary):   # kept for studies; the summary uses _numbers
    """Numbers of one selection: analysis/fmc.py score, acceleration factor per primary and
    per kernel call."""
    numbers = fmc.score(run, mask)
    numbers.setdefault("fraction", 0.0)   # a selection without events
    value, error = fmc.alpha(numbers) if numbers["rate"] > 0 else (0.0, 0.0)
    numbers.update(alpha=value, alpha_error=error, alpha_call=None, alpha_call_error=None)
    if calls_per_primary > 0:
        numbers.update(alpha_call=value / calls_per_primary, alpha_call_error=error / calls_per_primary)
    return numbers


POINTS = 10                 # points of c^2 against the number of primaries
WEIGHT_NAMES = ["weight", "p1", "p2", "p3", "p4", "pm", "p_roulette"]   # every factor on its own
WEIGHT_FINE = (-60.0, 20.0, 1600)   # log10 of a weight: range and bins of the sums per job file
WEIGHT_BINS = 60            # bins of the weight histograms of the summary


def position_edges(run, fiducial=None):
    """Edges of the r^2 and z bins (40 each): over the fiducial cylinder (radius and height in
    cm), else over the events of this run."""
    import numpy as np

    events = run.events
    if fiducial:
        return np.linspace(0.0, fiducial[0] ** 2, 41), np.linspace(-fiducial[1] / 2, fiducial[1] / 2, 41)
    if len(events):
        low, high = float(events.z.min()), float(events.z.max())
        return (np.linspace(0.0, float(events.r2.max()) * 1.0001 + 1e-9, 41),
                np.linspace(low - 1e-6, high + 1e-6, 41))
    return np.linspace(0, 1, 41), np.linspace(0, 1, 41)


def partial(run, r2_edges, z_edges):
    """The sums of one part of a run (an fmc.Run, usually one job file) from which the summary
    is made. Every item adds up over parts with different primaries, so a run of any size
    is summarised file by file (combine, finish) without holding all events in memory.

    Per selection k (0 all events, k > 0 that number of sites, -k of UP_TO 1 to k sites):
    histograms, pair sums and position maps as in the summary file, and of the per-primary
    scores x the count, the sums of x, x^2, x^3, x^4, the largest x, the number of events and
    the sums of the weights and squared weights; for c^2 against the number of primaries the
    sums over the first tenths of the primaries of every file.
    """
    import numpy as np
    from scipy import sparse

    events, meta = run.events, run.meta
    edges = np.array(EDGES)
    bins = len(edges) - 1
    fine_edges = np.arange(0.0, FINE_MAX + 1.0)
    result = dict(
        primaries=int(run.primaries), events=len(events), mode=meta[0].get("mode"),
        kernel_calls=float(sum(m.get("kernel_calls", 0.0) for m in meta)),
        wall=float(sum(m.get("wall_seconds", 0.0) for m in meta)),
        r2_edges=r2_edges, z_edges=z_edges, selections={},
        weights=np.zeros((len(WEIGHT_NAMES), WEIGHT_FINE[2])))
    # Shares of the primaries of every file for c^2 against the number of primaries.
    counts = np.array([m["primaries"] for m in meta], dtype=np.int64)
    result["c2_n"] = np.array([float(sum(count * k // POINTS for count in counts)) for k in range(1, POINTS + 1)])
    if not len(events):
        return result
    sites = events.nsites.values
    weight = events.weight.values
    edep = events.edep.values
    primary_index = np.unique(events.primary.values, return_inverse=True)[1]
    rows = int(primary_index.max()) + 1
    column = np.clip(np.searchsorted(edges, edep, side="right") - 1, 0, bins - 1)
    # A site on the surface of the fiducial volume belongs to the outer bin.
    r2 = np.clip(events.r2.values, r2_edges[0], np.nextafter(r2_edges[-1], 0))
    z = np.clip(events.z.values, z_edges[0], np.nextafter(z_edges[-1], 0))
    ids = events.primary.values
    file_index, number = ids >> 40, ids & ((1 << 40) - 1)
    share = np.full(len(events), POINTS, dtype=np.int64)   # first tenth in which the primary of the event is
    for k in range(POINTS, 0, -1):
        share[number < counts[file_index] * k // POINTS] = k - 1
    present = sorted(int(k) for k in np.unique(sites))
    for k in [0] + present + [-u for u in UP_TO]:
        mask = np.ones(len(events), dtype=bool) if k == 0 else (sites == k if k > 0 else (sites >= 1) & (sites <= -k))
        w = weight[mask]
        entry = dict(
            spectrum_w=np.histogram(edep[mask], bins=edges, weights=w)[0],
            spectrum_w2=np.histogram(edep[mask], bins=edges, weights=w**2)[0],
            fine_w=np.histogram(edep[mask], bins=fine_edges, weights=w)[0],
            fine_w2=np.histogram(edep[mask], bins=fine_edges, weights=w**2)[0],
            positions=np.histogram2d(r2[mask], z[mask], bins=[r2_edges, z_edges], weights=w)[0],
            positions2=np.histogram2d(r2[mask], z[mask], bins=[r2_edges, z_edges], weights=w**2)[0])
        scores = sparse.coo_matrix((w, (primary_index[mask], column[mask])), shape=(rows, bins)).tocsr()
        entry["pair"] = (scores.T @ scores).toarray()
        x = np.bincount(primary_index[mask], weights=w, minlength=rows)
        hit = np.bincount(primary_index[mask], minlength=rows) > 0
        x = x[hit]
        entry["moments"] = np.array([len(x), x.sum(), (x**2).sum(), (x**3).sum(), (x**4).sum(),
                                     len(w), w.sum(), (w**2).sum()])
        entry["largest"] = float(x.max()) if len(x) else 0.0
        # Sums of x and x^2 over the primaries of the first k tenths of every file.
        first = np.full(rows, POINTS, dtype=np.int64)
        first[primary_index[mask]] = share[mask]
        first = first[hit]
        s1 = np.bincount(first, weights=x, minlength=POINTS + 1)[:POINTS]
        s2 = np.bincount(first, weights=x**2, minlength=POINTS + 1)[:POINTS]
        entry["c2_s1"], entry["c2_s2"] = np.cumsum(s1), np.cumsum(s2)
        result["selections"][k] = entry
    low, high, fine = WEIGHT_FINE
    for index, name in enumerate(WEIGHT_NAMES):
        if name not in events:      # event files of versions without this factor
            continue
        values = events[name].values
        values = np.clip(np.log10(values[values > 0]), low, np.nextafter(high, low))
        result["weights"][index] = np.histogram(values, bins=fine, range=(low, high))[0]
    return result


def combine(total, part):
    """Add the sums of a part of a run (partial) to those of the parts before it."""
    if total is None:
        return part
    for key in ("primaries", "events", "kernel_calls", "wall", "weights", "c2_n"):
        total[key] = total[key] + part[key]
    for k, entry in part["selections"].items():
        kept = total["selections"].get(k)
        if kept is None:
            total["selections"][k] = entry
            continue
        for key, value in entry.items():
            kept[key] = max(kept[key], value) if key == "largest" else kept[key] + value
    return total


def _numbers(fmc, n, entry, calls_per_primary):
    """Numbers of one selection from its sums; the same quantities as fmc.score of the
    whole run, the acceleration factor per primary and per kernel call."""
    import numpy as np

    count, s1, s2, s3, s4, events, w1, w2 = (entry["moments"] if entry is not None else np.zeros(8))
    numbers = {"primaries": n, "events": int(events), "primaries_with_event": int(count)}
    if count == 0:
        numbers.update(rate=0.0, error=0.0, c2=np.inf, c2_error=np.inf, vov=np.inf, weight_efficiency=0.0,
                       largest_share=0.0, fraction=0.0, alpha=0.0, alpha_error=0.0)
    else:
        rate = s1 / n
        variance = (s2 / n - rate**2) / n
        c2 = n * variance / rate**2
        # Variance of the variance, primaries without an event included.
        m2 = s2 - n * rate**2
        m4 = s4 - 4 * rate * s3 + 6 * rate**2 * s2 - 3 * n * rate**4
        vov = m4 / m2**2 - 1.0 / n
        numbers.update(rate=rate, error=np.sqrt(max(variance, 0.0)), c2=c2, c2_error=c2 * np.sqrt(max(vov, 0.0)),
                       vov=vov, fraction=count / n, weight_efficiency=w1**2 / (events * w2),
                       largest_share=entry["largest"] / s1)
        numbers["alpha"], numbers["alpha_error"] = fmc.alpha(numbers)
    numbers.update(alpha_call=None, alpha_call_error=None)
    if calls_per_primary > 0:
        numbers.update(alpha_call=numbers["alpha"] / calls_per_primary,
                       alpha_call_error=numbers["alpha_error"] / calls_per_primary)
    return numbers


def _weight_histogram(counts):
    """WEIGHT_BINS bins over the filled part of the fine histogram of log10 of a weight."""
    import numpy as np

    low, high, fine = WEIGHT_FINE
    edges = np.linspace(low, high, fine + 1)
    if not counts.sum():
        return np.linspace(0.0, 1.0, WEIGHT_BINS + 1), np.zeros(WEIGHT_BINS)
    # The lowest 0.01 % of the entries do not set the range (a few events have a weight of
    # almost zero); they are counted in the first bin.
    counts = counts.copy()
    lowest = int(np.searchsorted(np.cumsum(counts), 1e-4 * counts.sum(), side="right"))
    counts[lowest] += counts[:lowest].sum()
    counts[:lowest] = 0
    filled = np.nonzero(counts)[0]
    group = -(-(int(filled[-1]) - int(filled[0]) + 1) // WEIGHT_BINS)   # fine bins per bin, rounded up
    centre = (int(filled[0]) + int(filled[-1]) + 1) // 2
    start = min(max(centre - group * WEIGHT_BINS // 2, 0), fine - group * WEIGHT_BINS)
    chosen = counts[start:start + group * WEIGHT_BINS].reshape(WEIGHT_BINS, group).sum(axis=1)
    return edges[start:start + group * WEIGHT_BINS + 1:group], chosen


def finish(total, threads=1):
    """Results block and arrays of the summary file from the sums of a run (partial, combine)."""
    import numpy as np

    fmc, _, _ = _modules()
    n = total["primaries"]
    calls_per_primary = total["kernel_calls"] / n if n else 0.0
    present = sorted(k for k in total["selections"] if k > 0)
    # Classes: all (0), every number of sites present (up to MAX_CLASSES), and the combined
    # selections 1 to k sites (-k), which a kernel run of classes 1..k and a plain run share.
    classes = [0] + present[:MAX_CLASSES] + ([-k for k in UP_TO] if present else [])
    edges = np.array(EDGES)
    bins = len(edges) - 1
    shape = dict(spectrum_w=(bins,), spectrum_w2=(bins,), fine_w=(FINE_MAX,), fine_w2=(FINE_MAX,),
                 pair=(bins, bins), positions=(40, 40), positions2=(40, 40))
    stacked = {key: np.zeros((len(classes), *size)) for key, size in shape.items()}
    c2 = np.full((len(classes), POINTS), np.nan)
    selections = {}
    for c, k in enumerate(classes):
        entry = total["selections"].get(k)
        selections["all" if k == 0 else str(k)] = _numbers(fmc, n, entry, calls_per_primary)
        if entry is None:
            continue
        for key in shape:
            stacked[key][c] = entry[key]
        with np.errstate(divide="ignore", invalid="ignore"):
            c2[c] = np.where(entry["c2_s1"] > 0, total["c2_n"] * entry["c2_s2"] / entry["c2_s1"] ** 2 - 1.0, np.nan)
    weight_edges = np.zeros((len(WEIGHT_NAMES), WEIGHT_BINS + 1))
    weight_counts = np.zeros((len(WEIGHT_NAMES), WEIGHT_BINS))
    for index in range(len(WEIGHT_NAMES)):
        weight_edges[index], weight_counts[index] = _weight_histogram(total["weights"][index])
    wall = total["wall"]
    results = dict(
        mode=total["mode"], primaries=n, events=total["events"], kernel_calls=total["kernel_calls"],
        kernel_calls_per_primary=calls_per_primary, wall_seconds=wall, threads=threads,
        # CPU time per primary of the event loop (initialisation excluded): wall time of the
        # run as the application measured it, times the number of threads.
        cpu_per_primary_s=wall * threads / n if n else None,
        classes=classes[1:], classes_not_shown=present[MAX_CLASSES:],
        selections=selections)
    arrays = dict(schema=SCHEMA, edges=edges, classes=np.array(classes), primaries=n,
                  spectrum_w=stacked["spectrum_w"], spectrum_w2=stacked["spectrum_w2"], pair=stacked["pair"],
                  fine_edges=np.arange(0.0, FINE_MAX + 1.0), fine_w=stacked["fine_w"], fine_w2=stacked["fine_w2"],
                  r2_edges=total["r2_edges"], z_edges=total["z_edges"], positions=stacked["positions"][0],
                  positions_c=stacked["positions"], positions_c2=stacked["positions2"],
                  weight_names=np.array(WEIGHT_NAMES), weight_edges=weight_edges, weight_counts=weight_counts,
                  c2_primaries=total["c2_n"], c2=c2)
    return clean(results), arrays


def summarise(run, threads=1, fiducial=None):
    """Results block and summary arrays of a run (an fmc.Run).

    Results: the numbers of the Run page, for all events and per number of sites.
    Arrays (summary.npz), with c = index of the selection (classes[c] = number of sites,
    0 = all events, -k = 1 to k sites together, for k of UP_TO) and b = bin of the summed deposit:
      edges                 edges of the deposit bins in keV (EDGES)
      classes, primaries
      spectrum_w[c, b]      sum of weights
      spectrum_w2[c, b]     sum of squared weights
      fine_edges, fine_w[c, f], fine_w2[c, f]   the same on 1 keV bins up to 3 MeV, for
                            figures (rebinned on drawing); no pair sums on these bins
      pair[c, b, b']        sum over primaries of x_b x_b', x_b = summed weight of the primary
                            in bin b. The sum over a block of bins is the sum of squared
                            per-primary scores of that deposit range: exact error of the rate.
      r2_edges, z_edges, positions[i, j]    first site, sum of weights, all events
      positions_c[c, i, j], positions_c2[c, i, j]   the same per selection: sum of weights,
                            sum of squared weights. Bins: 40 x 40 over the fiducial cylinder
                            (fiducial = radius and height in cm), else over the events.
      weight_edges[k, :], weight_counts[k, :]   log10 of weight, p1, p2, p3, p4 (weight_names)
      c2_primaries[k], c2[c, k]             c^2 from the first primaries (must be flat)
    Store.summarise adds the cross-sections of Geant4 stored with the run (physics_arrays).
    """
    return finish(partial(run, *position_edges(run, fiducial)), threads)


VACUUM = 1e-10   # g/cm3: a material below this density is a vacuum, not shown with cross-sections


def _target(name):
    """True for a liquid-noble target material: xenon (LXe, G4_Xe, ...) or argon (LAr, G4_lAr, ...)."""
    name = name.lower()
    return "xe" in name or "lar" in name or "argon" in name


def _xenon_first(names):
    """Materials with the target liquid (xenon or argon) first, then by name."""
    return sorted(names, key=lambda name: (not _target(name), name.lower()))


def physics_arrays(tables):
    """The cross-sections of Geant4 of a run (fmc.read_physics) as arrays of the summary file.

    Returns (listed, arrays). listed, for the results block: per particle the materials
    (target liquid first) and the processes that have a value; None for an event file without the
    tables. Arrays, with p = gamma or neutron:
      physics|p|energy               grid energies in MeV
      physics|p|<material>|density   g/cm3
      physics|p|<material>|<process> 1/cm at the grid energies, as Geant4 uses them
    Processes that are zero at every energy, and materials below VACUUM g/cm3, are left out.
    """
    import numpy as np

    if not tables:
        return None, {}
    listed, arrays = {}, {}
    for particle, table in tables.items():
        materials = {}
        for name, entry in table["materials"].items():
            curves = {process: np.asarray(values, dtype=float) for process, values in entry["curves"].items()
                      if np.any(np.asarray(values) > 0)}
            if curves and float(entry["density"]) >= VACUUM:
                materials[name] = (float(entry["density"]), curves)
        if not materials:
            continue
        arrays[f"physics|{particle}|energy"] = np.asarray(table["energy"], dtype=float)
        processes = []
        for name in _xenon_first(materials):
            density, curves = materials[name]
            arrays[f"physics|{particle}|{name}|density"] = np.array(density)
            for process, values in curves.items():
                arrays[f"physics|{particle}|{name}|{process}"] = values
                if process not in processes:
                    processes.append(process)
        listed[particle] = dict(materials=_xenon_first(materials), processes=processes,
                                energies=len(table["energy"]))
    return listed or None, arrays


def physics_table(arrays, particle):
    """The table of a particle from the arrays of a summary file (see physics_arrays):
    {"energy": MeV, "materials": {name: {"density": g/cm3, "curves": {process: 1/cm}}}},
    or None when the summary file has none."""
    prefix = f"physics|{particle}|"
    if prefix + "energy" not in arrays:
        return None
    materials = {}
    for key, values in arrays.items():
        if not key.startswith(prefix) or key == prefix + "energy":
            continue
        name, item = key[len(prefix):].rsplit("|", 1)
        entry = materials.setdefault(name, dict(density=None, curves={}))
        if item == "density":
            entry["density"] = float(values)
        else:
            entry["curves"][item] = values
    return dict(energy=arrays[prefix + "energy"],
                materials={name: materials[name] for name in _xenon_first(materials)})


def load_summary(folder):
    """run.json and summary.npz of a run folder."""
    import numpy as np

    folder = Path(folder)
    if not (folder / "run.json").exists():
        raise FmcError(f"no run document in {folder}")
    if not (folder / "summary.npz").exists():
        raise FmcError(f"no summary file in {folder} (run not finished?)")
    document = json.loads((folder / "run.json").read_text())
    with np.load(folder / "summary.npz") as handle:
        arrays = {key: handle[key] for key in handle.files}
    return document, arrays


def rebinned(arrays, c, width, low=0.0, high=None):
    """Spectrum of selection c from the fine histogram, in bins of `width` keV between low
    and high: (edges, sum of weights, sum of squared weights). None if the summary file has
    no fine histogram (made before 29 November 2026: make it again with fmc summarise)."""
    import numpy as np

    width = int(width)
    if width not in BIN_WIDTHS:
        raise FmcError(f"bin width {width} keV: one of {', '.join(map(str, BIN_WIDTHS))}")
    if "fine_w" not in arrays:
        return None
    first = int(low or 0) // width * width
    last = FINE_MAX if high is None or not math.isfinite(high) else min(FINE_MAX, int(math.ceil(high)))
    last = first + max(1, (last - first) // width) * width
    starts = np.arange(first, last, width)
    edges = np.append(starts, last).astype(float)
    if c is None:
        return edges, np.zeros(len(starts)), np.zeros(len(starts))
    sums = [np.add.reduceat(arrays[name][c, first:last], starts - first) for name in ("fine_w", "fine_w2")]
    return edges, sums[0], sums[1]


def deposit_range(low=None, high=None):
    """Indices of the bins of EDGES for a deposit range; the limits move to the nearest edge."""
    import numpy as np

    edges = np.array(EDGES)
    first = 0 if low is None else int(np.argmin(np.abs(edges[:-1] - low)))
    last = len(edges) - 1 if high is None or high > edges[-2] else int(np.argmin(np.abs(edges[:-1] - high)))
    if last <= first:
        raise FmcError(f"empty deposit range: {low} to {high} keV")
    return first, last


def sites_of(k):
    """Numbers of sites of a class of the summary: k > 0 that number, k < 0 the numbers 1 to
    -k together, 0 or None all (None is returned)."""
    if not k:
        return None
    return int(k) if k > 0 else list(range(1, -int(k) + 1))


def sites_label(k):
    """Text for a class of the summary."""
    if not k:
        return "all"
    k = int(k)
    if k < 0:
        return "1 or 2 sites" if k == -2 else f"1 to {-k} sites"
    return f"{k} site{'s' if k > 1 else ''}"


def _asked_classes(document):
    """Numbers of interactions a kernel run was asked for (sorted list); None for a run that
    holds every number of sites (plain Geant4)."""
    form = document["settings"]["form"]
    if form.get("mode", "kernel") != "kernel":
        return None
    try:
        return sorted(int(k) for k in form.get("nscatter") or []) or None
    except (TypeError, ValueError):
        return None


def compare(folders, nsites=None, low=None, high=None, from_events=False, bin=None):
    """Rates of runs in one selection (number of sites, deposit range), the first run as the
    reference: ratio, difference in units of the error, acceleration factor, spectra.

    Works on the summary files only. from_events: the same numbers from the event files with
    analysis/fmc.py, as a check. bin: width in keV of the bins of the spectra (from the fine
    histogram of the summary files); default: the standard deposit bins. The rates and their
    errors do not depend on it.

    per_class: the rate of every run per number of sites in the same deposit range, with ratio
    and difference / error to the reference (always from the summary files). A warning says
    when the runs do not hold the same numbers of sites.
    """
    import numpy as np

    fmc, _, _ = _modules()
    if len(folders) < 2:
        raise FmcError("compare needs at least two runs")
    first, last = deposit_range(low, high)
    edges = np.array(EDGES)
    rows, reference = [], None
    drawn, no_fine, no_class = None, [], []
    for folder in folders:
        document, arrays = load_summary(folder)
        if not np.array_equal(arrays["edges"], edges):
            raise FmcError(f"{folder}: summary file has other deposit bins; make it again (fmc summarise)")
        n = int(arrays["primaries"])
        if from_events:
            run = fmc.load([Path(folder) / job["events"] for job in document["execution"]["jobs"]
                            if job.get("state", "done") == "done"])
            numbers = fmc.score(run, run.select(nsites=sites_of(nsites), edep=(edges[first], edges[last])))
            rate, error = numbers["rate"], numbers["error"]
            values, errors = fmc.histogram(run, "edep", edges[first:last + 1],
                                           run.select(nsites=sites_of(nsites)) if nsites else None)
        else:
            classes = list(arrays["classes"])
            if (nsites or 0) in classes:
                c = classes.index(nsites or 0)
                weights = arrays["spectrum_w"][c, first:last]
                squares = arrays["pair"][c, first:last, first:last].sum()
                rate = weights.sum() / n
                error = float(np.sqrt(max(squares / n - rate**2, 0.0) / n))
                values, errors = weights / n, np.sqrt(arrays["spectrum_w2"][c, first:last]) / n
            else:
                rate, error = 0.0, 0.0
                values = errors = np.zeros(last - first)
                if (nsites or 0) < 0:
                    no_class.append(document["identity"]["id"])
            if bin:
                fine = rebinned(arrays, classes.index(nsites or 0) if (nsites or 0) in classes else None,
                                bin, edges[first], edges[last])
                if fine is None:
                    no_fine.append(document["identity"]["id"])
                else:
                    drawn, values, errors = fine[0], fine[1] / n, np.sqrt(fine[2]) / n
        results = document.get("results") or {}
        row = dict(id=document["identity"]["id"], name=document["identity"]["name"],
                   mode=results.get("mode"), primaries=n, rate=float(rate), error=float(error),
                   c2=n * (error / rate) ** 2 if rate > 0 else None,
                   cpu_per_primary_s=results.get("cpu_per_primary_s"),
                   git_hash=document["provenance"].get("git_hash"),
                   values=values, errors=errors)
        if reference is None:
            reference = row
            row.update(ratio=1.0, ratio_error=0.0, pull=None)
        else:
            if reference["rate"] > 0 and rate > 0:
                ratio = rate / reference["rate"]
                row.update(ratio=ratio, ratio_error=ratio * float(np.hypot(
                    error / rate, reference["error"] / reference["rate"])))
            else:
                row.update(ratio=None, ratio_error=None)
            # A run without events in the selection has no error estimate: no difference / error.
            row["pull"] = fmc.compare(row, reference) if rate > 0 and reference["rate"] > 0 else None
        rows.append(row)
    # Acceleration factor: c^2 of plain Monte Carlo over c^2 of the run. The plain rate is the
    # rate of the reference if that is a plain Geant4 run, else the rate of the run itself.
    plain = str(reference["mode"] or "").startswith("analog") and reference["rate"] > 0
    for row in rows:
        rate = reference["rate"] if plain else row["rate"]
        row["alpha"] = fmc.c2_plain(rate) / row["c2"] if row["c2"] and rate > 0 else None
    warnings = []
    if no_class:
        warnings.append(f"no selection '{sites_label(nsites)}' in the summary of {', '.join(no_class)} "
                        "(made before it existed): shown as zero; make the summary again with `fmc merge RUN`")
    if no_fine:
        # One spectrum on other bins cannot be drawn with the others: all on the standard bins.
        drawn = None
        warnings.append(f"no 1 keV histogram in the summary of {', '.join(no_fine)} (made before it existed): "
                        "spectra drawn on the standard bins; make the summary again with `fmc summarise RUN`")
        for folder, row in zip(folders, rows):
            arrays = load_summary(folder)[1]
            classes = list(arrays["classes"])
            if (nsites or 0) in classes:
                c = classes.index(nsites or 0)
                row.update(values=arrays["spectrum_w"][c, first:last] / row["primaries"],
                           errors=np.sqrt(arrays["spectrum_w2"][c, first:last]) / row["primaries"])
            else:
                row.update(values=np.zeros(last - first), errors=np.zeros(last - first))
    if len({row["git_hash"] for row in rows}) > 1:
        warnings.append("the runs were made with different versions of the software")
    # Per number of sites, from the summary files: the like-for-like rows. A kernel run holds the
    # classes that were asked for (/fastmc/nscatter), a plain Geant4 run every number of sites.
    loaded = [load_summary(folder) for folder in folders]
    asked = [_asked_classes(document) for document, _ in loaded]
    if len({tuple(a) if a else None for a in asked}) > 1:
        described = "; ".join(f"{document['identity']['id']}: "
                              + (f"{', '.join(map(str, a))} only (classes of the kernel)" if a else "all")
                              for (document, _), a in zip(loaded, asked))
        warnings.insert(0, "the runs do not hold the same numbers of sites (" + described + "): the rates of "
                        "all events together cannot be compared; compare per number of sites")
    per_class = []
    found = {int(k) for _, arrays in loaded for k in arrays["classes"] if int(k) != 0}
    numbers = sorted(k for k in found if k > 0) + sorted((k for k in found if k < 0), reverse=True)
    for k in numbers:
        entries, base = [], None
        for (document, arrays), a in zip(loaded, asked):
            n = int(arrays["primaries"])
            classes = [int(c) for c in arrays["classes"]]
            entry = dict(id=document["identity"]["id"], rate=0.0, error=0.0, ratio=None, ratio_error=None,
                         pull=None, asked=not a or set(np.atleast_1d(sites_of(k)).tolist()) <= set(a))
            if k in classes:
                c = classes.index(k)
                rate = float(arrays["spectrum_w"][c, first:last].sum() / n)
                squares = float(arrays["pair"][c, first:last, first:last].sum())
                entry.update(rate=rate, error=float(np.sqrt(max(squares / n - rate**2, 0.0) / n)))
            if base is None:
                base = entry
            elif base["rate"] > 0 and entry["rate"] > 0:
                ratio = entry["rate"] / base["rate"]
                entry.update(ratio=ratio, ratio_error=ratio * float(np.hypot(
                    entry["error"] / entry["rate"], base["error"] / base["rate"])),
                    pull=fmc.compare(entry, base))
            entries.append(entry)
        per_class.append(dict(nsites=k, label=sites_label(k), runs=entries))
    return clean(dict(source="events" if from_events else "summary", nsites=nsites, label=sites_label(nsites), per_class=per_class,
                      range_keV=[edges[first], edges[last]], bin_keV=bin if drawn is not None else None,
                      edges=edges[first:last + 1] if drawn is None else drawn,
                      alpha_plain_rate="reference" if plain else "own", runs=rows, warnings=warnings))
