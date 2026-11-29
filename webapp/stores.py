"""Stores of the dashboard: where runs are kept, and how the program `fmc` is called there.

The dashboard holds no logic about runs. For every store it has a client that calls `fmc`
and gives back what `fmc` printed. Kind `local`: fmc as a subprocess on this machine. Kind
`ssh`: the same command line sent through ssh to the machine of the store (the STBC cluster);
the connection is kept open between calls and never asks for a password (if the login needs
one, the call fails with a message).

Settings file (not in the repository): ~/.config/fastmc/stores.json, or the file named by
the environment variable FASTMC_STORES.

    {"default": "local",
     "stores": {"local": {"kind": "local", "runs": "~/fastmc/runs",
                          "software": "~/Documents/AcceleratedMC/fastmc-geant4", "env": "fastmc"},
                "stbc": {"kind": "ssh", "host": "stbc-i1", "runs": "/data/xenon/acolijn/fastmc/runs",
                         "software": "/data/xenon/acolijn/fastmc/fastmc-geant4", "run": "condor"}}}

Keys of a store: kind, runs (folder of the run folders), software (checkout of fastmc there),
host (ssh), run (how jobs run: local or condor; default local, for ssh condor), fetch (folder
on this machine for runs copied from an ssh store; default ~/fastmc/fetched/<store>).

Without the file there is one store `local` with the run folder of the repository
(webapp/runs, or the environment variable FASTMC_RUNS).
"""

import hashlib
import json
import os
import shlex
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
KINDS = ("local", "ssh")


class StoreError(Exception):
    """fmc reported an error, or could not be called."""


def settings_path():
    return Path(os.environ.get("FASTMC_STORES", "~/.config/fastmc/stores.json")).expanduser()


def default_settings():
    runs = os.environ.get("FASTMC_RUNS", str(ROOT / "webapp" / "runs"))
    return dict(default="local", stores=dict(local=dict(kind="local", runs=runs, software=str(ROOT),
                                                       env="fastmc")))


def load_settings():
    """The stores, from the settings file or the default. Returns (settings, from_file)."""
    path = settings_path()
    if not path.exists():
        return default_settings(), False
    settings = json.loads(path.read_text())
    check_settings(settings)
    return settings, True


def check_settings(settings):
    stores = settings.get("stores")
    if not isinstance(stores, dict) or not stores:
        raise StoreError("settings need at least one store")
    for name, spec in stores.items():
        if not name.replace("_", "").replace("-", "").isalnum():
            raise StoreError(f"store name {name!r}: letters, digits, - and _ only")
        if spec.get("kind") not in KINDS:
            raise StoreError(f"store {name}: kind must be one of {KINDS}")
        if not spec.get("runs"):
            raise StoreError(f"store {name}: folder of the runs missing")
        if spec["kind"] == "ssh":
            if not spec.get("host") or not spec.get("software"):
                raise StoreError(f"store {name}: a store of kind ssh needs the ssh host and the software folder")
            for key in ("runs", "software"):
                if not spec[key].startswith("/"):
                    raise StoreError(f"store {name}: {key} must be a full path on {spec['host']}")
        if spec.get("run", "local") not in ("local", "condor"):
            raise StoreError(f"store {name}: run must be local or condor")
    if settings.get("default") not in stores:
        raise StoreError("the default store is not one of the stores")


def save_settings(settings):
    check_settings(settings)
    path = settings_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(settings, indent=1) + "\n")


class Client:
    """Calls fmc for one store. Subclasses give the command line that reaches the store."""

    def __init__(self, name, spec):
        self.name, self.spec = name, spec

    def command(self, arguments):
        raise NotImplementedError

    def call(self, *arguments, stdin=None, binary=False, timeout=600):
        """Run `fmc <arguments>`; returns the parsed JSON, or the bytes for binary output."""
        try:
            done = subprocess.run(self.command([str(a) for a in arguments]), capture_output=True,
                                  input=None if stdin is None else stdin.encode(), timeout=timeout)
        except (OSError, subprocess.SubprocessError) as error:
            raise StoreError(f"store {self.name}: fmc could not be called: {error}") from None
        if done.returncode != 0:
            try:
                message = json.loads(done.stdout)["error"]
            except (ValueError, KeyError, TypeError):
                message = (done.stderr.decode(errors="replace").strip().splitlines() or ["fmc failed"])[-1]
            raise StoreError(message)
        return done.stdout if binary else json.loads(done.stdout)

    # The commands of fmc that the pages use.
    @property
    def where(self):
        """How the jobs of this store run: local or condor."""
        return self.spec.get("run") or ("condor" if self.spec["kind"] == "ssh" else "local")

    def version(self):
        return self.call("version")

    def check(self):
        return self.call("check")

    def choices(self):
        return self.call("choices")

    def macro(self, form):
        return self.call("macro", "--config", "-", stdin=json.dumps(form))

    def version_problem(self):
        """Difference between the software of this store and that of the dashboard:
        dict(warning=text or None, refuse=text or None). A local store has none."""
        return dict(warning=None, refuse=None)

    def submit(self, form, name="", comment="", tags="", jobs=1):
        refuse = self.version_problem()["refuse"]
        if refuse:
            raise StoreError(refuse)
        return self.call("submit", "--config", "-", "--name", name, "--comment", comment,
                         "--tags", tags, "--jobs", jobs, "--where", self.where, stdin=json.dumps(form))

    def list(self):
        return self.call("list")

    def last_known(self):
        """Rows of the last list that was read, for a store that does not answer."""
        return []

    def status(self, number):
        return self.call("status", number)

    def summary(self, number):
        return self.call("summary", number)

    def figure(self, kind, runs=(), fmt="png", form=None, **selection):
        arguments = ["figure", kind, *runs, "--format", fmt, "--stdout"]
        for key, value in selection.items():
            if value is not None:
                arguments += [f"--{key}", value]
        if form is not None:
            return self.call(*arguments, "--config", "-", stdin=json.dumps(form), binary=True)
        return self.call(*arguments, binary=True)

    def compare(self, folders, nsites=None, low=None, high=None, bin=None):
        arguments = ["compare", *folders]
        for key, value in (("nsites", nsites), ("low", low), ("high", high), ("bin", bin)):
            if value is not None:
                arguments += [f"--{key}", value]
        return self.call(*arguments)

    def cat(self, number, name):
        return self.call("cat", number, name, binary=True)

    def delete(self, *numbers):
        return self.call("delete", *numbers)

    def stop(self, number):
        return self.call("stop", number)

    def resubmit(self, number):
        return self.call("resubmit", number)

    def edit(self, number, name, comment, tags):
        return self.call("edit", number, "--name", name, "--comment", comment, "--tags", tags)

    def update(self, start=False, tests=False):
        return self.call("update", *(["--start"] if start else []), *(["--tests"] if tests else []))

    def summary_folder(self, number):
        """A folder on this machine with run.json and summary.npz of a run, for comparisons
        between stores. For a local store that is the run folder itself."""
        raise NotImplementedError

    def fetch(self, number):
        """Copy the whole run folder to this machine; only for stores on another machine."""
        raise StoreError(f"store {self.name} is on this machine: nothing to fetch")


class LocalClient(Client):
    """fmc of the software folder of the store, as a subprocess with this Python."""

    def command(self, arguments):
        software = Path(self.spec.get("software") or ROOT).expanduser()
        program = software / "bin" / "fmc"
        if not program.exists():
            raise StoreError(f"store {self.name}: {program} not found (software folder of the store)")
        return [sys.executable, str(program), "--runs", str(Path(self.spec["runs"]).expanduser()),
                "--store", self.name, *arguments]

    def summary_folder(self, number):
        return self.status(number)["folder"]


def here():
    """Client for fmc of this checkout, for work on files that are on this machine
    (figures and comparisons from summary files, version of the dashboard's software)."""
    return LocalClient("local", dict(kind="local", runs=str(cache_folder() / "none"), software=str(ROOT)))


def cache_folder():
    return Path(os.environ.get("FASTMC_CACHE", "~/.cache/fastmc")).expanduser()


def ssh_command():
    """ssh with the options of the dashboard: no password prompt, connection kept open."""
    return [*shlex.split(os.environ.get("FASTMC_SSH", "ssh")), "-o", "BatchMode=yes", "-o", "ConnectTimeout=10",
            "-o", "ControlMaster=auto", "-o", "ControlPath=~/.ssh/fastmc-%C", "-o", "ControlPersist=600"]


class SshClient(Client):
    """Store on another machine: `fmc` of the software folder there, called through ssh.

    setup_fastmc.sh of that folder sets the environment (conda environment, settings of the
    batch system). Event files stay on the other machine; run document, summary file and
    figures of finished runs are kept in a cache folder here (~/.cache/fastmc/<store>).
    """

    FINISHED = ("done", "incomplete", "failed", "stopped")

    def remote(self, arguments):
        software = self.spec["software"].rstrip("/")
        fmc = " ".join(shlex.quote(part) for part in
                       (f"{software}/bin/fmc", "--runs", self.spec["runs"], "--store", self.name, *arguments))
        setup = shlex.quote(f"{software}/setup_fastmc.sh")
        # bash whatever the login shell there is.
        return "bash -c " + shlex.quote(
            f"if [ -f {setup} ]; then source {setup} >/dev/null 2>&1; fi; exec python {fmc}")

    def command(self, arguments):
        return [*ssh_command(), self.spec["host"], self.remote(arguments)]

    def call(self, *arguments, **options):
        try:
            return super().call(*arguments, **options)
        except StoreError as error:
            text = str(error)
            if any(mark in text for mark in ("Permission denied", "Could not resolve", "timed out",
                                             "Connection refused", "Connection closed", "No route")):
                raise StoreError(f"store {self.name}: {self.spec['host']} cannot be reached without a password "
                                 f"prompt ({text}). Open the connection yourself: ssh {self.spec['host']}") from None
            raise

    def cache(self, *parts):
        folder = cache_folder() / self.name
        folder.mkdir(parents=True, exist_ok=True)
        return folder.joinpath(*parts)

    def version_problem(self):
        there, local = self.version(), here().version()
        warning = refuse = None
        if there.get("interface") != local.get("interface"):
            refuse = (f"store {self.name}: fmc interface {there.get('interface')} there, {local.get('interface')} "
                      "here: update the software of the store (page Setup) before starting runs")
        elif there.get("git_dirty"):
            refuse = (f"store {self.name}: the software there has uncommitted changes; runs are not started "
                      "from it (commit or remove the changes there)")
        elif not there.get("executable_exists"):
            refuse = f"store {self.name}: application not built there ({there.get('executable')})"
        elif there.get("git_hash") != local.get("git_hash"):
            warning = (f"store {self.name} has another version of fastmc ({(there.get('git_hash') or '?')[:10]}) "
                       f"than this machine ({(local.get('git_hash') or '?')[:10]})")
        return dict(warning=warning, refuse=refuse)

    def list(self):
        rows = self.call("list")
        self.cache("list.json").write_text(json.dumps(rows))
        return rows

    def last_known(self):
        try:
            rows = json.loads(self.cache("list.json").read_text())
        except (OSError, ValueError):
            return []
        return [dict(row, stale=True) for row in rows]

    def summary_folder(self, number):
        """Run document and summary file of a run, copied into the cache when they changed."""
        document = self.status(number)
        folder = self.cache(number)
        folder.mkdir(exist_ok=True)
        kept = folder / "run.json"
        same = False
        if kept.exists() and (folder / "summary.npz").exists():
            try:
                same = json.loads(kept.read_text()).get("results") == document.get("results")
            except ValueError:
                pass
        if not same:
            if not document.get("results"):
                raise StoreError(f"run {self.name}:{number} has no results (state {document['execution']['state']})")
            (folder / "summary.npz").write_bytes(self.cat(number, "summary.npz"))
        kept.write_text(json.dumps(document))
        return str(folder)

    def figure(self, kind, runs=(), fmt="png", form=None, **selection):
        # Figures of runs are made here from the cached summary; nothing but the summary file
        # crosses the network, once per run.
        if kind == "geometry" and runs:   # of a run: drawn there, from the settings of the run
            return self.call("figure", kind, *runs, "--format", fmt, "--stdout", binary=True)
        if kind == "geometry" or kind.startswith("comparison") or form is not None:
            return here().figure(kind, runs, fmt, form, **selection)
        return here().figure(kind, [self.summary_folder(number) for number in runs], fmt, **selection)

    def compare(self, folders, nsites=None, low=None, high=None, bin=None):
        return here().compare(folders, nsites, low, high, bin)   # the folders are on this machine

    def fetch(self, number):
        """Copy the run folder to this machine with rsync and compare the checksums of all
        files with those on the other machine."""
        target = Path(self.spec.get("fetch") or f"~/fastmc/fetched/{self.name}").expanduser() / number
        target.mkdir(parents=True, exist_ok=True)
        source = f"{self.spec['host']}:{self.spec['runs'].rstrip('/')}/{number}/"
        try:
            done = subprocess.run(["rsync", "-a", "--exclude", ".*", "-e", shlex.join(ssh_command()), source,
                                   f"{target}/"], capture_output=True, text=True, timeout=6 * 3600)
        except (OSError, subprocess.SubprocessError) as error:
            raise StoreError(f"store {self.name}: rsync could not be run: {error}") from None
        if done.returncode != 0:
            raise StoreError(f"store {self.name}: rsync failed: {done.stderr.strip()[-400:]}")
        there = self.call("checksum", number, timeout=3600)["files"]
        different = [name for name, value in there.items()
                     if not (target / name).is_file() or sha256(target / name) != value]
        return dict(id=f"{self.name}:{number}", folder=str(target), files=len(there), different=different,
                    ok=not different, bytes=sum((target / name).stat().st_size for name in there
                                               if (target / name).is_file()))


def sha256(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        while block := handle.read(1 << 20):
            digest.update(block)
    return digest.hexdigest()


CLIENTS = {"local": LocalClient, "ssh": SshClient}


def clients():
    """The clients of all stores, by name, and the name of the default store."""
    settings, _ = load_settings()
    return ({name: CLIENTS[spec["kind"]](name, spec) for name, spec in settings["stores"].items()},
            settings["default"])


def split(run_id):
    """Store name and run number of a run identity like local:000003."""
    store, _, number = str(run_id).partition(":")
    if not number.isdigit():
        raise StoreError(f"not a run identity: {run_id!r} (store:number)")
    return store, f"{int(number):06d}"
