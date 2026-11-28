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
                   /figures/      figures made by `fmc figure`

Run numbers are six digits, sequential per store. The identity of a run is
<store>:<number>, for example local:000003.

Two interfaces keep the place of the data and the way of running apart:
Store (a folder with run folders) and Runner (how a run is executed). Built:
Store on a local folder, LocalRunner (a subprocess).
"""

import getpass
import json
import math
import os
import re
import resource
import shutil
import socket
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FMC = ROOT / "bin" / "fmc"
INTERFACE = 1   # version of the fmc command-line interface; raised when commands or output change
SCHEMA = 1      # version of the layout of run.json and summary.npz

# Edges in keV of the standard histogram of the summed deposit. Selections on the deposit
# made from a summary file use these edges. The last bin takes everything above 3 MeV.
EDGES = ([float(e) for e in range(0, 50)] + [float(e) for e in range(50, 500, 10)]
         + [float(e) for e in range(500, 3001, 50)] + [math.inf])
MAX_CLASSES = 8     # numbers of sites with their own histograms (the smallest ones present)
STATES = ("queued", "running", "done", "failed")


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


# --------------------------------------------------------------------------- runners
class Runner:
    """A way of running the jobs of a run."""

    name = ""

    def start(self, store, number):
        """Start the jobs of a run that has its run document. Returns at once."""
        raise NotImplementedError

    def alive(self, job):
        """False if a job that the document calls running is known to be gone."""
        return True


class LocalRunner(Runner):
    """One job, a subprocess on this machine, detached from the caller."""

    name = "local"

    def start(self, store, number):
        subprocess.Popen([sys.executable, str(FMC), "--runs", str(store.runs), "--store", store.name,
                          "--exe", str(store.exe), "execute", number],
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         start_new_session=True)

    def alive(self, job):
        if job.get("host") != socket.gethostname() or not job.get("batch_id"):
            return True
        try:
            os.kill(int(job["batch_id"]), 0)
        except ProcessLookupError:
            return False
        except (PermissionError, ValueError):
            pass
        return True


RUNNERS = {"local": LocalRunner}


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
        path = self.folder(number) / "run.json"
        if not path.exists():
            raise FmcError(f"no run {self.name}:{number} in {self.runs}")
        return json.loads(path.read_text())

    def write(self, number, document):
        write_atomic(self.folder(number) / "run.json", json.dumps(clean(document), indent=1))

    def files(self, number):
        folder = self.folder(number)
        return [dict(name=str(path.relative_to(folder)), bytes=path.stat().st_size)
                for path in sorted(folder.rglob("*"))
                if path.is_file() and not path.name.startswith(".")]

    # -- new run
    def document(self, number, form, name="", comment="", tags=(), where="local"):
        """The run document of a new run, from the settings of the form."""
        _, fmcrun, backend = _modules()
        form = backend.validate(form)
        if where not in RUNNERS:
            raise FmcError(f"unknown way of running: {where!r} (known: {sorted(RUNNERS)})")
        text, em = fmcrun.macro("events.h5", **backend.settings_of(form))
        information = version(self.exe)
        return dict(
            schema=SCHEMA,
            identity=dict(store=self.name, number=number, id=f"{self.name}:{number}", name=name,
                          comment=comment, tags=list(tags), user=getpass.getuser(),
                          date=time.strftime("%Y-%m-%d %H:%M:%S")),
            provenance={key: information[key] for key in
                        ("git_hash", "git_dirty", "interface", "geant4_version", "host",
                         "software", "executable")},
            settings=dict(form=form, macro=text, em=em),
            execution=dict(where=where, state="queued", primaries=form["n"], cpu_seconds=None,
                           wall_seconds=None,
                           jobs=[dict(job=0, seed=form["seed"], primaries=form["n"], batch_id=None,
                                      host=None, state="queued", cpu_seconds=None, started=None,
                                      finished=None, error=None, events="events.h5")]),
            results=None,
            files=[])

    def submit(self, form, name="", comment="", tags=(), where="local", wait=False):
        """Create a run and start it. wait: run it here and return when it is finished."""
        if not self.exe.exists():
            raise FmcError(f"application not found: {self.exe} (build it, or give --exe)")
        _, _, backend = _modules()
        form = backend.validate(form)   # before a number is taken
        number = self.allocate()
        try:
            self.write(number, self.document(number, form, name, comment, tags, where))
        except Exception:
            shutil.rmtree(self.folder(number), ignore_errors=True)
            raise
        if wait:
            self.execute(number)
        else:
            RUNNERS[where]().start(self, number)
        return self.status(number)

    def execute(self, number):
        """Run the job of a run here and wait for it. The macro executed is the one stored in
        the run document, so the document alone defines the run."""
        _, fmcrun, _ = _modules()
        folder = self.folder(number)
        document = self.read(number)
        job = document["execution"]["jobs"][0]
        (folder / "events.mac").write_text(document["settings"]["macro"])
        job.update(state="running", batch_id=os.getpid(), host=socket.gethostname(),
                   started=time.strftime("%Y-%m-%d %H:%M:%S"))
        document["execution"]["state"] = "running"
        self.write(number, document)
        before = resource.getrusage(resource.RUSAGE_CHILDREN)
        start = time.time()
        try:
            fmcrun.execute(self.exe, folder / "events.mac", document["settings"]["em"], data=ROOT / "data")
            used = resource.getrusage(resource.RUSAGE_CHILDREN)
            job["cpu_seconds"] = (used.ru_utime + used.ru_stime) - (before.ru_utime + before.ru_stime)
            document["provenance"]["geant4_version"] = (
                _version_in_log(folder / "events.log") or document["provenance"]["geant4_version"])
            document["results"] = self.summarise(number)
            job["state"] = "done"
        except Exception as error:  # noqa: BLE001  (the reason goes into the document)
            job.update(state="failed", error=str(error)[-3000:])
        job["finished"] = time.strftime("%Y-%m-%d %H:%M:%S")
        document["execution"].update(state=job["state"], cpu_seconds=job["cpu_seconds"],
                                     wall_seconds=time.time() - start)
        document["files"] = self.files(number)
        self.write(number, document)
        document["files"] = self.files(number)
        self.write(number, document)   # with the final size of run.json itself
        return document

    # -- reading runs
    def status(self, number):
        """The run document with the present state: progress of running jobs, list of files."""
        document = self.read(number)
        execution = document["execution"]
        if execution["state"] in ("queued", "running"):
            runner = RUNNERS.get(execution["where"], Runner)()
            progress = _progress(self.folder(number) / "events.log", execution["primaries"])
            for job in execution["jobs"]:
                job["progress"] = progress
                if job["state"] == "running" and not runner.alive(job):
                    job.update(state="failed", error="the process of this job is gone")
                    execution["state"] = "failed"
            execution["progress"] = progress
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
            except (FmcError, ValueError, KeyError) as error:
                rows.append(dict(id=f"{self.name}:{number}", store=self.name, number=number,
                                 state="unreadable", error=str(error)))
                continue
            form, execution = document["settings"]["form"], document["execution"]
            row = dict(id=document["identity"]["id"], store=self.name, number=number,
                       name=document["identity"]["name"], date=document["identity"]["date"],
                       tags=document["identity"].get("tags", []),
                       mode=form.get("mode"), preset=form.get("preset"),
                       source=backend.source_label(form), primaries=execution["primaries"],
                       state=execution["state"], progress=execution.get("progress"),
                       git_hash=document["provenance"].get("git_hash"),
                       rate=None, error=None, alpha=None, alpha_call=None, cpu_per_primary_s=None)
            if document.get("results"):
                headline = document["results"]["selections"]["all"]
                row.update(rate=headline["rate"], error=headline["error"], alpha=headline["alpha"],
                           alpha_call=headline["alpha_call"],
                           cpu_per_primary_s=document["results"]["cpu_per_primary_s"])
            rows.append(row)
        return rows

    def delete(self, number):
        document = self.status(number)
        if document["execution"]["state"] in ("queued", "running"):
            raise FmcError(f"run {document['identity']['id']} is not finished")
        shutil.rmtree(self.folder(number))
        return dict(deleted=document["identity"]["id"])

    # -- summary
    def events(self, number):
        """The events of a run, read with analysis/fmc.py."""
        fmc, _, _ = _modules()
        document = self.read(number)
        paths = [self.folder(number) / job["events"] for job in document["execution"]["jobs"]]
        missing = [str(path) for path in paths if not path.exists()]
        if missing:
            raise FmcError(f"event file missing: {', '.join(missing)}")
        return fmc.load(paths)

    def summarise(self, number, write=True):
        """Make the summary of a run from its event files; returns the results block."""
        import numpy as np

        run = self.events(number)
        threads = int(self.read(number)["settings"]["form"].get("threads", 1))
        results, arrays = summarise(run, threads)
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
            form = backend.validate({key: value for key, value in config.items()
                                     if key in backend.DEFAULT_CONFIG})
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
            document["execution"].update(state=state, wall_seconds=status.get("seconds"))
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
def selection_numbers(fmc, run, mask, calls_per_primary):
    """Numbers of one selection: analysis/fmc.py score, acceleration factor per primary and
    per kernel call."""
    numbers = fmc.score(run, mask)
    value, error = fmc.alpha(numbers) if numbers["rate"] > 0 else (0.0, 0.0)
    numbers.update(alpha=value, alpha_error=error, alpha_call=None, alpha_call_error=None)
    if calls_per_primary > 0:
        numbers.update(alpha_call=value / calls_per_primary, alpha_call_error=error / calls_per_primary)
    return numbers


def summarise(run, threads=1):
    """Results block and summary arrays of a run (an fmc.Run).

    Results: the numbers of the Run page, for all events and per number of sites.
    Arrays (summary.npz), with c = index of the selection (classes[c] = number of sites,
    0 = all events) and b = bin of the summed deposit:
      edges                 edges of the deposit bins in keV (EDGES)
      classes, primaries
      spectrum_w[c, b]      sum of weights
      spectrum_w2[c, b]     sum of squared weights
      pair[c, b, b']        sum over primaries of x_b x_b', x_b = summed weight of the primary
                            in bin b. The sum over a block of bins is the sum of squared
                            per-primary scores of that deposit range: exact error of the rate.
      r2_edges, z_edges, positions[i, j]    first site, sum of weights
      weight_edges[k, :], weight_counts[k, :]   log10 of weight, p1, p2, p3, p4 (weight_names)
      c2_primaries[k], c2[c, k]             c^2 from the first primaries (must be flat)
    """
    import numpy as np
    from scipy import sparse

    fmc, _, _ = _modules()
    events, n = run.events, run.primaries
    meta = run.meta
    kernel_calls = float(sum(m.get("kernel_calls", 0.0) for m in meta))
    wall = float(sum(m.get("wall_seconds", 0.0) for m in meta))
    calls_per_primary = kernel_calls / n if n else 0.0
    present = sorted(int(k) for k in events.nsites.unique())
    classes = [0] + present[:MAX_CLASSES]

    edges = np.array(EDGES)
    bins = len(edges) - 1
    spectrum_w = np.zeros((len(classes), bins))
    spectrum_w2 = np.zeros_like(spectrum_w)
    pair = np.zeros((len(classes), bins, bins))
    points = 10
    c2 = np.full((len(classes), points), np.nan)
    c2_primaries = np.zeros(points)
    selections = {}
    primary_index = np.unique(events.primary.values, return_inverse=True)[1] if len(events) else None
    for c, k in enumerate(classes):
        mask = run.select(nsites=k) if k else np.ones(len(events), dtype=bool)
        selections["all" if k == 0 else str(k)] = selection_numbers(fmc, run, mask, calls_per_primary)
        if not mask.any():
            continue
        selected = events[mask]
        weights = selected.weight.values
        spectrum_w[c] = np.histogram(selected.edep.values, bins=edges, weights=weights)[0]
        spectrum_w2[c] = np.histogram(selected.edep.values, bins=edges, weights=weights**2)[0]
        column = np.clip(np.searchsorted(edges, selected.edep.values, side="right") - 1, 0, bins - 1)
        scores = sparse.coo_matrix((weights, (primary_index[mask], column)),
                                   shape=(primary_index.max() + 1, bins)).tocsr()
        pair[c] = (scores.T @ scores).toarray()
        cumulative = fmc.cumulative_c2(run, mask, points)
        c2_primaries = np.array([row[0] for row in cumulative], dtype=float)
        c2[c] = [row[1] if np.isfinite(row[1]) else np.nan for row in cumulative]

    # Positions of the first site, and the weight factors.
    if len(events):
        r2_edges = np.linspace(0.0, float(events.r2.max()) * 1.0001 + 1e-9, 41)
        low, high = float(events.z.min()), float(events.z.max())
        z_edges = np.linspace(low - 1e-6, high + 1e-6, 41)
        positions = np.histogram2d(events.r2.values, events.z.values, bins=[r2_edges, z_edges],
                                   weights=events.weight.values)[0]
    else:
        r2_edges, z_edges, positions = np.linspace(0, 1, 41), np.linspace(0, 1, 41), np.zeros((40, 40))
    names = ["weight", "p1", "p2", "p3", "p4"]
    weight_edges = np.zeros((len(names), 61))
    weight_counts = np.zeros((len(names), 60))
    for index, name in enumerate(names):
        values = events[name].values if len(events) else np.array([])
        values = np.log10(values[values > 0])
        low, high = (float(values.min()), float(values.max())) if len(values) else (0.0, 1.0)
        if high - low < 1e-6:
            low, high = low - 0.5, high + 0.5
        weight_edges[index] = np.linspace(low, high, 61)
        weight_counts[index] = np.histogram(values, bins=weight_edges[index])[0]

    results = dict(
        mode=meta[0].get("mode"), primaries=n, events=len(events), kernel_calls=kernel_calls,
        kernel_calls_per_primary=calls_per_primary, wall_seconds=wall, threads=threads,
        # CPU time per primary of the event loop (initialisation excluded): wall time of the
        # run as the application measured it, times the number of threads.
        cpu_per_primary_s=wall * threads / n if n else None,
        classes=classes[1:], classes_not_shown=present[MAX_CLASSES:],
        selections=selections)
    arrays = dict(schema=SCHEMA, edges=edges, classes=np.array(classes), primaries=n,
                  spectrum_w=spectrum_w, spectrum_w2=spectrum_w2, pair=pair,
                  r2_edges=r2_edges, z_edges=z_edges, positions=positions,
                  weight_names=np.array(names), weight_edges=weight_edges, weight_counts=weight_counts,
                  c2_primaries=c2_primaries, c2=c2)
    return clean(results), arrays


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


def deposit_range(low=None, high=None):
    """Indices of the bins of EDGES for a deposit range; the limits move to the nearest edge."""
    import numpy as np

    edges = np.array(EDGES)
    first = 0 if low is None else int(np.argmin(np.abs(edges[:-1] - low)))
    last = len(edges) - 1 if high is None or high > edges[-2] else int(np.argmin(np.abs(edges[:-1] - high)))
    if last <= first:
        raise FmcError(f"empty deposit range: {low} to {high} keV")
    return first, last


def compare(folders, nsites=None, low=None, high=None, from_events=False):
    """Rates of runs in one selection (number of sites, deposit range), the first run as the
    reference: ratio, difference in units of the error, acceleration factor, spectra.

    Works on the summary files only. from_events: the same numbers from the event files with
    analysis/fmc.py, as a check.
    """
    import numpy as np

    fmc, _, _ = _modules()
    if len(folders) < 2:
        raise FmcError("compare needs at least two runs")
    first, last = deposit_range(low, high)
    edges = np.array(EDGES)
    rows, reference = [], None
    for folder in folders:
        document, arrays = load_summary(folder)
        if not np.array_equal(arrays["edges"], edges):
            raise FmcError(f"{folder}: summary file has other deposit bins; make it again (fmc summarise)")
        n = int(arrays["primaries"])
        if from_events:
            run = fmc.load([Path(folder) / job["events"] for job in document["execution"]["jobs"]])
            numbers = fmc.score(run, run.select(nsites=nsites, edep=(edges[first], edges[last])))
            rate, error = numbers["rate"], numbers["error"]
            values, errors = fmc.histogram(run, "edep", edges[first:last + 1],
                                           run.select(nsites=nsites) if nsites else None)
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
    if len({row["git_hash"] for row in rows}) > 1:
        warnings.append("the runs were made with different versions of the software")
    return clean(dict(source="events" if from_events else "summary", nsites=nsites,
                      range_keV=[edges[first], edges[last]], edges=edges[first:last + 1],
                      alpha_plain_rate="reference" if plain else "own", runs=rows, warnings=warnings))
