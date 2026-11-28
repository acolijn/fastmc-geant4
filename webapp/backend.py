"""Back end of the web application: run folders, starting runs, numbers and plots.

Everything the web pages show comes from here, and the numbers come from
analysis/fmc.py, so that the application and the test scripts use the same code.
Each run has its own folder:

    <runs directory>/<run id>/config.json   settings of the run
                             /events.mac    the macro that was executed
                             /events.log    output of the application
                             /events.h5     weighted events
                             /status.json   state, start time, duration
"""

import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "analysis"))
import fmc  # noqa: E402
import fmcrun  # noqa: E402

# Built-in sources: discrete gamma energies in MeV with relative intensities.
SPECTRA = {
    "Co-60": [(1.1732, 0.9985), (1.3325, 0.9998)],
    "K-40": [(1.4608, 1.0)],
    "Tl-208 (2.6 MeV line)": [(2.6145, 1.0)],
    "Th-232 chain, main lines": [(0.2386, 0.436), (0.5832, 0.306), (0.9112, 0.258), (0.9690, 0.158),
                                 (2.6145, 0.359)],
    "U-238 chain, main lines": [(0.3519, 0.356), (0.6093, 0.455), (1.1203, 0.149), (1.7645, 0.153),
                                (2.2041, 0.049)],
}

# Geometry of the preset "paper" in cm, for the drawing.
PAPER = dict(lxe_radius=65.0, lxe_height=150.0)

DEFAULT_CONFIG = dict(
    name="", preset="paper", mode="kernel", em="livermore", particle="gamma",
    source="surface of the LXe cylinder", energy_MeV=1.0, spectrum="single energy",
    fv_radius=57.0, fv_height=134.0, window=True, window_min=0.0, window_max=250.0,
    nscatter=[1, 2], doppler=False, scattering_function=True, passive_scatters=True,
    track_electrons=False, n=200000, threads=1, seed=1)

# Geometry presets: macro of the geometry, macro of the source, description of the source.
PRESETS = {
    "paper": ("presets/paper.mac", "presets/paper_source.mac", "surface of the LXe cylinder"),
    "shielded": ("presets/shielded.mac", "presets/shielded_source.mac", "uniform in the steel vessel"),
}
SHIELDED_LAYERS = [("PTFE", 0.5, "#e8e8e8"), ("steel", 2.0, "#8c8c8c"), ("water", 50.0, "#d9f0f7")]


def executable():
    return Path(os.environ.get("FASTMC_EXE", ROOT / "build" / "examples" / "detector" / "detector"))


def runs_directory():
    path = Path(os.environ.get("FASTMC_RUNS", ROOT / "webapp" / "runs"))
    path.mkdir(parents=True, exist_ok=True)
    return path


def settings_of(config):
    """The keyword arguments of fmcrun.run for a configuration of the web application."""
    settings = dict(
        mode=config["mode"], em=config["em"], particle=config["particle"],
        energy_MeV=config["energy_MeV"], n=int(config["n"]), seed=int(config["seed"]),
        threads=int(config["threads"]),
        fv=("cylinder", float(config["fv_radius"]), float(config["fv_height"]), 0.0, 0.0, 0.0),
        nscatter=tuple(int(k) for k in config["nscatter"]),
        doppler=bool(config["doppler"]), scattering_function=bool(config["scattering_function"]),
        passive_scatters=bool(config.get("passive_scatters", True)),
        track_electrons=bool(config.get("track_electrons", False)),
        preset=PRESETS[config.get("preset", "paper")][0],
        source=PRESETS[config.get("preset", "paper")][1])
    if config["spectrum"] != "single energy":
        settings["lines"] = SPECTRA[config["spectrum"]]
    if config["window"]:
        settings["window_keV"] = (float(config["window_min"]), float(config["window_max"]))
    return settings


def new_run(config):
    """Create the folder of a run and start it in the background. Returns the run id."""
    run_id = time.strftime("%Y%m%d-%H%M%S")
    folder = runs_directory() / run_id
    suffix = 1
    while folder.exists():
        suffix += 1
        folder = runs_directory() / f"{run_id}-{suffix}"
    folder.mkdir(parents=True)
    (folder / "config.json").write_text(json.dumps(config, indent=1))
    _write_status(folder, state="queued", started=time.time())
    subprocess.Popen([sys.executable, str(Path(__file__).resolve()), "--execute", str(folder)],
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    return folder.name


def execute(folder):
    """Run the application for a run folder (blocking). Used by new_run and by the tests."""
    folder = Path(folder)
    config = json.loads((folder / "config.json").read_text())
    started = time.time()
    _write_status(folder, state="running", started=started)
    try:
        seconds = fmcrun.run(executable(), folder / "events.h5", data=ROOT / "data",
                             **settings_of(config))
        _write_status(folder, state="done", started=started, seconds=seconds)
    except Exception as error:  # noqa: BLE001
        _write_status(folder, state="failed", started=started, error=str(error)[-2000:])


def _write_status(folder, **status):
    (Path(folder) / "status.json").write_text(json.dumps(status))


def status(run_id):
    folder = runs_directory() / run_id
    result = json.loads((folder / "status.json").read_text())
    if result["state"] == "running":
        result["progress"] = progress(run_id)
    return result


def progress(run_id):
    """Fraction of the primaries done, from the log of the application."""
    folder = runs_directory() / run_id
    config = json.loads((folder / "config.json").read_text())
    log = folder / "events.log"
    last = 0
    if log.exists():
        for line in open(log, errors="replace"):
            if "--> Event" in line and "starts" in line:
                try:
                    last = max(last, int(line.split("--> Event")[1].split()[0]))
                except ValueError:
                    pass
    return min(1.0, last / max(1, int(config["n"])))


def list_runs():
    """All runs, newest first: id, configuration, status."""
    result = []
    for folder in sorted(runs_directory().iterdir(), reverse=True):
        if (folder / "config.json").exists() and (folder / "status.json").exists():
            result.append(dict(id=folder.name, config=json.loads((folder / "config.json").read_text()),
                               status=status(folder.name)))
    return result


def delete_run(run_id):
    shutil.rmtree(runs_directory() / run_id)


def load(run_id):
    return fmc.load(runs_directory() / run_id / "events.h5")


def summary(run_id, nsites=None):
    """Headline numbers of a finished run, from analysis/fmc.py."""
    run = load(run_id)
    result = fmc.score(run, run.select(nsites=nsites) if nsites else None)
    value, error = fmc.alpha(result) if result["rate"] > 0 else (0.0, 0.0)
    result.update(alpha=value, alpha_error=error, mode=run.meta[0]["mode"],
                  wall_seconds=run.meta[0]["wall_seconds"],
                  classes=sorted(int(k) for k in run.events.nsites.unique()))
    return result


def spectrum(run, edges, nsites=None):
    return fmc.histogram(run, "edep", edges, run.select(nsites=nsites) if nsites else None)


def default_edges(run, bins=50):
    high = float(run.events.edep.max()) if len(run.events) else 1.0
    return np.linspace(0.0, high * 1.0001, bins + 1)


def draw_geometry(config, axis):
    """Cross-section of the geometry, the fiducial volume and the source (r-z plane)."""
    radius, half = PAPER["lxe_radius"], PAPER["lxe_height"] / 2
    shielded = config.get("preset", "paper") == "shielded"
    outer_radius, outer_half = radius, half
    if shielded:
        sizes = []
        for name, thickness, colour in SHIELDED_LAYERS:
            outer_radius += thickness
            outer_half += thickness
            sizes.append((name, outer_radius, outer_half, colour))
        for name, r, h, colour in reversed(sizes):
            axis.add_patch(_box(r, h, facecolor=colour, edgecolor="#555555", lw=0.5, label=name))
    axis.add_patch(_box(radius, half, facecolor="#cfe3f5", edgecolor="#2b6ca3", label="LXe"))
    axis.add_patch(_box(config["fv_radius"], config["fv_height"] / 2, facecolor="#fbe3c0",
                        edgecolor="#c97a12", label="fiducial volume"))
    if shielded:
        axis.plot([], [], color="#8c8c8c", lw=4, label="source (in the steel)")
    else:
        axis.plot([-radius, radius, radius, -radius, -radius], [half, half, -half, -half, half],
                  color="#b3261e", lw=2.5, label="source (surface)")
    axis.set_xlim(-outer_radius * 1.25, outer_radius * 1.25)
    axis.set_ylim(-outer_half * 1.2, outer_half * 1.2)
    axis.set_aspect("equal")
    axis.set_xlabel("x (cm)")
    axis.set_ylabel("z (cm)")
    axis.legend(fontsize=7, loc="upper right")
    if shielded:
        # The thin layers (5 mm PTFE) are below one pixel at full scale: enlarged view of the wall.
        inset = axis.inset_axes([0.03, 0.03, 0.34, 0.30])
        edge = radius
        inset.axvspan(radius - 2.0, radius, color="#cfe3f5")
        inset.text(radius - 1.0, 0.5, "LXe", rotation=90, ha="center", va="center", fontsize=6)
        for name, thickness, colour in SHIELDED_LAYERS:
            shown = min(thickness, 2.5)  # water cut off
            inset.axvspan(edge, edge + shown, facecolor=colour, edgecolor="#555555", lw=0.5)
            inset.text(edge + shown / 2, 0.5, f"{name} {thickness:g} cm", rotation=90, ha="center",
                       va="center", fontsize=6)
            edge += thickness if thickness <= 2.5 else shown
        inset.set_xlim(radius - 2.0, edge)
        inset.set_ylim(0, 1)
        inset.set_yticks([])
        inset.tick_params(labelsize=6)
        inset.set_title("wall, enlarged; r (cm)", fontsize=6, pad=2)


def _box(radius, half, **style):
    from matplotlib.patches import Rectangle

    return Rectangle((-radius, -half), 2 * radius, 2 * half, **style)


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--execute":
        execute(sys.argv[2])
