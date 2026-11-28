"""Stores of the dashboard: where runs are kept, and how the program `fmc` is called there.

The dashboard holds no logic about runs. For every store it has a client that calls `fmc`
and gives back what `fmc` printed. Built: kind `local` (fmc as a subprocess on this machine).
A store on another machine (kind `ssh`, step 5e) only needs a client that sends the same
command line through ssh.

Settings file (not in the repository): ~/.config/fastmc/stores.json, or the file named by
the environment variable FASTMC_STORES.

    {"default": "local",
     "stores": {"local": {"kind": "local", "runs": "~/fastmc/runs",
                          "software": "~/Documents/AcceleratedMC/fastmc-geant4", "env": "fastmc"}}}

Without the file there is one store `local` with the run folder of the repository
(webapp/runs, or the environment variable FASTMC_RUNS).
"""

import json
import os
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
    def version(self):
        return self.call("version")

    def check(self):
        return self.call("check")

    def choices(self):
        return self.call("choices")

    def macro(self, form):
        return self.call("macro", "--config", "-", stdin=json.dumps(form))

    def submit(self, form, name="", comment="", tags=""):
        return self.call("submit", "--config", "-", "--name", name, "--comment", comment,
                         "--tags", tags, stdin=json.dumps(form))

    def list(self):
        return self.call("list")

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

    def compare(self, folders, nsites=None, low=None, high=None):
        arguments = ["compare", *folders]
        for key, value in (("nsites", nsites), ("low", low), ("high", high)):
            if value is not None:
                arguments += [f"--{key}", value]
        return self.call(*arguments)

    def cat(self, number, name):
        return self.call("cat", number, name, binary=True)

    def delete(self, number):
        return self.call("delete", number)

    def summary_folder(self, number):
        """A folder on this machine with run.json and summary.npz of a run, for comparisons
        between stores. For a local store that is the run folder itself."""
        raise NotImplementedError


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


class SshClient(Client):
    """Store on another machine. Not built yet (step 5e)."""

    def command(self, arguments):
        raise StoreError(f"store {self.name}: stores reached over ssh are not built yet (step 5e)")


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
