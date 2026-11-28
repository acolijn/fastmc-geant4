"""Form of a run: presets, built-in sources, default values, and the translation of the
settings of the form into the keyword arguments of analysis/fmcrun.py; the drawing of the
geometry. Used by the program fmc (analysis/fmcstore.py); the dashboard gets it through fmc.
"""

import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "analysis"))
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
    track_electrons=False, kernel_rayleigh=False, rayleigh=True, n=200000, threads=1, seed=1)

MODES = ["kernel", "analog-gamma", "analog-deposits"]
PHYSICS = ["livermore", "option4", "penelope", "standard"]
NSCATTER = [1, 2, 3, 4, 5, 6]

# Geometry presets: macro of the geometry, macro of the source, description of the source.
PRESETS = {
    "paper": ("presets/paper.mac", "presets/paper_source.mac", "surface of the LXe cylinder"),
    "shielded": ("presets/shielded.mac", "presets/shielded_source.mac", "uniform in the steel vessel"),
}
SHIELDED_LAYERS = [("PTFE", 0.5, "#e8e8e8"), ("steel", 2.0, "#8c8c8c"), ("water", 50.0, "#d9f0f7")]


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
        kernel_rayleigh=bool(config.get("kernel_rayleigh", False)),
        rayleigh=bool(config.get("rayleigh", True)),
        preset=PRESETS[config.get("preset", "paper")][0],
        source=PRESETS[config.get("preset", "paper")][1])
    if config["spectrum"] != "single energy":
        settings["lines"] = SPECTRA[config["spectrum"]]
    if config["window"]:
        settings["window_keV"] = (float(config["window_min"]), float(config["window_max"]))
    return settings


def choices():
    """What the form of a new run offers, and its default values."""
    return dict(presets={name: preset[2] for name, preset in PRESETS.items()}, modes=MODES,
                physics=PHYSICS, particles=["gamma"], spectra=["single energy"] + list(SPECTRA),
                nscatter=NSCATTER, defaults=validate({}))


def validate(config):
    """The settings of a form, complete and with the right types. Raises ValueError.

    Name, comment and tags of a run are not settings; they are dropped here.
    """
    defaults = {key: value for key, value in DEFAULT_CONFIG.items() if key != "name"}
    unknown = set(config) - set(DEFAULT_CONFIG)
    if unknown:
        raise ValueError(f"unknown settings: {sorted(unknown)}")
    result = {}
    for key, default in defaults.items():
        value = config.get(key, default)
        try:
            if isinstance(default, bool):
                if isinstance(value, str):
                    value = value.lower() in ("1", "true", "on", "yes")
                value = bool(value)
            elif isinstance(default, int):
                value = int(float(value))
            elif isinstance(default, float):
                value = float(value)
            elif isinstance(default, list):
                value = sorted({int(k) for k in value})
            else:
                value = str(value)
        except (TypeError, ValueError):
            raise ValueError(f"setting {key}: {value!r} is not a valid value") from None
        result[key] = value
    for key, allowed in (("preset", PRESETS), ("mode", MODES), ("em", PHYSICS),
                         ("particle", ["gamma"]), ("spectrum", ["single energy"] + list(SPECTRA))):
        if result[key] not in allowed:
            raise ValueError(f"setting {key}: {result[key]!r} is not one of {list(allowed)}")
    result["source"] = PRESETS[result["preset"]][2]
    if not 0.01 <= result["energy_MeV"] <= 20.0:
        raise ValueError("energy must be between 0.01 and 20 MeV")
    if not (0 < result["fv_radius"] <= PAPER["lxe_radius"] and 0 < result["fv_height"] <= PAPER["lxe_height"]):
        raise ValueError("the fiducial volume must fit in the LXe cylinder "
                         f"(radius {PAPER['lxe_radius']:g} cm, height {PAPER['lxe_height']:g} cm)")
    if result["window"] and not 0 <= result["window_min"] < result["window_max"]:
        raise ValueError("recoil window: E min must be below E max")
    if result["mode"] == "kernel" and not result["nscatter"]:
        raise ValueError("kernel mode needs at least one number of interactions")
    if set(result["nscatter"]) - set(NSCATTER):
        raise ValueError(f"numbers of interactions must be from {NSCATTER}")
    if result["n"] < 1 or result["threads"] < 1 or result["seed"] < 1:
        raise ValueError("primaries, threads and seed must be at least 1")
    return result


def source_label(config):
    """Short text for the source of a run: energy or name of the spectrum."""
    if config.get("spectrum", "single energy") != "single energy":
        return config["spectrum"]
    return f"{config['energy_MeV']:g} MeV"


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

