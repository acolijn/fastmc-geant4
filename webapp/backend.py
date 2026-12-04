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

# Other choices of the field "spectrum" (energy of the source).
ISOTOPE = "isotope (radioactive ion at rest)"
SPECTRUM_FILE = "spectrum from a file"

DEFAULT_CONFIG = dict(
    name="", preset="paper", target="xenon", mode="kernel", em="livermore", particle="gamma",
    source="surface of the target cylinder", energy_MeV=1.0, spectrum="single energy",
    ion_z=27, ion_a=60, spectrum_file="",
    fv_radius=57.0, fv_height=134.0, window=True, window_min=0.0, window_max=250.0,
    nscatter=[1, 2], doppler=False, scattering_function=True, passive_scatters=True,
    track_electrons=False, electron_threshold_keV=200.0, window_margin_keV=0.0,
    kernel_rayleigh=False, kernel_rayleigh_cut=50.0, rayleigh=True, hp_doppler=False,
    roulette=False, roulette_threshold=1e-12, roulette_survival=0.1,
    neutron_min_energy_keV=10.0, neutron_secondaries=True, neutron_force_elastic=False,
    follow_out="neutron", companions="auto", companion_window_ms=1.0, veto_threshold_keV=0.0,
    veto_thresholds="", cluster_sites=False, n=200000, threads=1, seed=1)

# Settings whose default changed: a form of a run made before the setting existed ran with the old value.
# hp_doppler: added on 30 November 2026 with default on; default off since release 1.1.0.
OLDER_RUN_DEFAULTS = dict(hp_doppler=True)

MODES = ["kernel", "analog-gamma", "analog-deposits", "analog-neutron"]
PHYSICS = ["livermore", "option4", "penelope", "standard"]
PARTICLES = ["gamma", "neutron"]
# Liquid of target and skin; the presets are made for xenon.
TARGETS = ["xenon", "argon"]
FOLLOW_OUT = ["none", "neutron", "all"]
# Other particles of the event veto or add sites: auto = on for events with a primary neutron.
COMPANIONS = ["auto", "on", "off"]
NSCATTER = [1, 2, 3, 4, 5, 6]

# Layers around the target cylinder from the inside out, for the drawing: name, thickness in cm, colour.
SHIELDED_LAYERS = [("PTFE", 0.5, "#e8e8e8"), ("steel", 2.0, "#8c8c8c"), ("water", 50.0, "#d9f0f7")]
CRYOSTAT_LAYERS = [("PTFE", 1.5, "#e8e8e8"), ("skin", 4.0, "#a9cdea"),
                   ("inner vessel (Ti)", 0.7, "#8c8c8c"), ("vacuum", 5.0, "#ffffff"),
                   ("outer vessel (Ti)", 0.7, "#6f6f6f"), ("water", 50.0, "#d9f0f7")]
# The presets "size-...": the same layers around targets of four sizes.
SIZE_LAYERS = [("PTFE", 1.0, "#e8e8e8"), ("skin", 7.0, "#a9cdea"),
               ("inner vessel (Ti)", 1.0, "#8c8c8c"), ("vacuum", 5.0, "#ffffff"),
               ("outer vessel (Ti)", 1.0, "#6f6f6f"), ("water", 50.0, "#d9f0f7")]
# Name: target radius and height, radius and height of the fiducial volume (cm). Target sizes
# and fiducial masses from Table 1 of the XLZD design book (arXiv:2410.17137); the fiducial
# volume has the same distance to the target surface on all sides (see the preset macros).
SIZES = {
    "size-xenonnt": (65.0, 150.0, 57.17, 134.34),
    "size-lz": (75.0, 150.0, 67.08, 134.16),
    "size-xlzd60": (149.0, 297.0, 138.28, 275.55),
    "size-xlzd80": (149.0, 396.0, 137.31, 372.61),}


def _preset(geometry, source, text, active=("Target",), layers=(), drawn=None, lxe=None, fiducial=(57.0, 134.0)):
    """lxe: radius and height of the target in cm; fiducial: the fiducial volume the form proposes."""
    lxe = lxe or (PAPER["lxe_radius"], PAPER["lxe_height"])
    return dict(geometry=f"presets/{geometry}.mac", source=f"presets/{source}.mac", text=text,
                active=active, layers=list(layers), drawn=drawn, lxe=tuple(lxe), fiducial=tuple(fiducial))


# Geometry presets: macro of the geometry, macro of the source, description of the source, the
# active volumes, the layers for the drawing and the layer that holds the source.
PRESETS = {
    "paper": _preset("paper", "paper_source", "surface of the target cylinder"),
    "shielded": _preset("shielded", "shielded_source", "uniform in the steel vessel",
                        layers=SHIELDED_LAYERS, drawn="steel"),
    "cryostat-innervessel": _preset("cryostat", "cryostat_source_innervessel",
                                    "uniform in the titanium inner vessel", ("Target", "Skin"),
                                    CRYOSTAT_LAYERS, "inner vessel (Ti)"),
    "cryostat-outervessel": _preset("cryostat", "cryostat_source_outervessel",
                                    "uniform in the titanium outer vessel", ("Target", "Skin"),
                                    CRYOSTAT_LAYERS, "outer vessel (Ti)"),
    "cryostat-ptfe": _preset("cryostat", "cryostat_source_ptfe", "uniform in the PTFE",
                             ("Target", "Skin"), CRYOSTAT_LAYERS, "PTFE"),
}
for _name, (_radius, _height, _fv_radius, _fv_height) in SIZES.items():
    for _vessel in ("inner", "outer"):
        PRESETS[f"{_name}-{_vessel}vessel"] = _preset(
            _name.replace("-", "_"), f"{_name.replace('-', '_')}_source_{_vessel}vessel",
            f"uniform in the titanium {_vessel} vessel", ("Target", "Skin"), SIZE_LAYERS,
            f"{_vessel} vessel (Ti)", lxe=(_radius, _height), fiducial=(_fv_radius, _fv_height))


# Volume names of the example before release 1.1.0, in forms of older runs.
OLD_VOLUME_NAMES = {"LXe": "Target", "LXeSkin": "Skin"}


def veto_thresholds(text):
    """'Skin=100, Water=200' -> {volume name: threshold in keV}. Raises ValueError.
    Old volume names (LXeSkin) are translated to the present ones."""
    result = {}
    for item in text.replace(";", ",").split(","):
        if not item.strip():
            continue
        name, mark, value = item.partition("=")
        try:
            result[name.strip()] = float(value)
        except ValueError:
            mark = ""
        if not mark or not name.strip() or " " in name.strip() or result[name.strip()] < 0:
            raise ValueError(f"veto thresholds per volume: {item.strip()!r} is not 'volume=keV'")
    return {OLD_VOLUME_NAMES.get(name, name): value for name, value in result.items()}


def settings_of(config):
    """The keyword arguments of fmcrun.run for a configuration of the web application."""
    settings = dict(
        mode=config["mode"], em=config["em"], particle=config["particle"],
        target_element="Ar" if config.get("target") == "argon" else None,
        energy_MeV=config["energy_MeV"], n=int(config["n"]), seed=int(config["seed"]),
        threads=int(config["threads"]),
        fv=("cylinder", float(config["fv_radius"]), float(config["fv_height"]), 0.0, 0.0, 0.0),
        nscatter=tuple(int(k) for k in config["nscatter"]),
        doppler=bool(config["doppler"]), scattering_function=bool(config["scattering_function"]),
        passive_scatters=bool(config.get("passive_scatters", True)),
        track_electrons=bool(config.get("track_electrons", False)),
        kernel_rayleigh=bool(config.get("kernel_rayleigh", False)),
        rayleigh=bool(config.get("rayleigh", True)))
    preset = PRESETS[config.get("preset", "paper")]
    settings.update(preset=preset["geometry"], source=preset["source"], active=tuple(preset["active"]))
    # Settings of later versions: a form of an older run does not have them.
    defaults = DEFAULT_CONFIG
    get = lambda key: config.get(key, defaults[key])  # noqa: E731
    settings.update(
        neutron_min_energy_keV=float(get("neutron_min_energy_keV")),
        neutron_secondaries=bool(get("neutron_secondaries")),
        neutron_force_elastic=bool(get("neutron_force_elastic")),
        follow_out=get("follow_out"), companions="auto" if get("companions") == "auto" else get("companions") == "on",
        companion_window_ms=float(get("companion_window_ms")),
        veto_threshold_keV=float(get("veto_threshold_keV")),
        veto_thresholds_keV=veto_thresholds(get("veto_thresholds")) or None,
        cluster_sites=bool(get("cluster_sites")),
        electron_threshold_keV=float(get("electron_threshold_keV")),
        window_margin_keV=float(get("window_margin_keV")),
        kernel_rayleigh_cut=float(get("kernel_rayleigh_cut")),
        roulette=bool(get("roulette")), roulette_threshold=float(get("roulette_threshold")),
        roulette_survival=float(get("roulette_survival")))
    hp_doppler = config.get("hp_doppler", OLDER_RUN_DEFAULTS["hp_doppler"])
    if config["particle"] == "neutron" and not bool(hp_doppler):
        # Neutron cross-sections of Geant4 (ParticleHP) at 0 K: no on-the-fly thermal averaging.
        settings["extra"] = ("/process/had/particle_hp/neglect_Doppler_broadening true",)
    if config["spectrum"] == ISOTOPE:
        settings["ion"] = (int(get("ion_z")), int(get("ion_a")))
    elif config["spectrum"] == SPECTRUM_FILE:
        settings["spectrum"] = str(Path(get("spectrum_file")).expanduser())
    elif config["spectrum"] != "single energy":
        settings["lines"] = SPECTRA[config["spectrum"]]
    if config["window"]:
        settings["window_keV"] = (float(config["window_min"]), float(config["window_max"]))
    return settings


def choices():
    """What the form of a new run offers, and its default values."""
    return dict(presets={name: preset["text"] for name, preset in PRESETS.items()},
                fiducial={name: list(preset["fiducial"]) for name, preset in PRESETS.items()}, modes=MODES,
                physics=PHYSICS, particles=PARTICLES, targets=TARGETS, spectra=energies(), follow_out=FOLLOW_OUT, companions=COMPANIONS,
                nscatter=NSCATTER, defaults=validate({}))


def energies():
    """The choices of the field "spectrum": how the energy of the source is given."""
    return ["single energy"] + list(SPECTRA) + [ISOTOPE, SPECTRUM_FILE]


def form_of_run(form):
    """The form stored with a run, with the settings it lacks filled in as they were when it ran."""
    return {**OLDER_RUN_DEFAULTS, **{key: value for key, value in form.items() if key in DEFAULT_CONFIG}}


def validate(config):
    """The settings of a form, complete and with the right types. Raises ValueError.

    Name, comment and tags of a run are not settings; they are dropped here. A form stored with a run
    goes through form_of_run first.
    """
    defaults = {key: value for key, value in DEFAULT_CONFIG.items() if key != "name"}
    unknown = set(config) - set(DEFAULT_CONFIG)
    if unknown:
        raise ValueError(f"unknown settings: {sorted(unknown)}")
    result = {}
    for key, default in defaults.items():
        value = config.get(key, default)
        if key == "companions" and not isinstance(value, str):   # runs made when this was yes or no
            value = "on" if value else "off"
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
    for key, allowed in (("preset", PRESETS), ("target", TARGETS), ("mode", MODES), ("em", PHYSICS),
                         ("particle", PARTICLES), ("spectrum", energies()),
                         ("follow_out", FOLLOW_OUT), ("companions", COMPANIONS)):
        if result[key] not in allowed:
            raise ValueError(f"setting {key}: {result[key]!r} is not one of {list(allowed)}")
    result["source"] = PRESETS[result["preset"]]["text"]
    neutron = result["particle"] == "neutron"
    lowest = 1e-6 if neutron else 0.01
    if not lowest <= result["energy_MeV"] <= 20.0:
        raise ValueError(f"energy must be between {lowest:g} and 20 MeV")
    if result["spectrum"] == ISOTOPE:
        if not (1 <= result["ion_z"] <= 118 and result["ion_z"] <= result["ion_a"] <= 300):
            raise ValueError("isotope: Z must be 1 to 118 and A at least Z")
    elif result["spectrum"] == SPECTRUM_FILE:
        if not result["spectrum_file"].strip():
            raise ValueError("spectrum from a file: give the path of the file")
        if not Path(result["spectrum_file"]).expanduser().is_file():
            raise ValueError(f"spectrum file {result['spectrum_file']!r} not found where the run is made")
    elif result["spectrum"] != "single energy" and neutron:
        raise ValueError(f"{result['spectrum']} is a set of gamma lines: not for neutrons")
    if result["mode"] == "analog-neutron" and (not neutron or result["spectrum"] == ISOTOPE):
        raise ValueError("run mode analog-neutron needs neutrons as primary particle")
    if result["mode"] == "analog-gamma" and neutron and result["spectrum"] != ISOTOPE:
        raise ValueError("run mode analog-gamma needs gammas as primary particle")
    if result["neutron_min_energy_keV"] < 0 or result["veto_threshold_keV"] < 0:
        raise ValueError("neutron energy threshold and veto threshold cannot be negative")
    if result["companion_window_ms"] <= 0:
        raise ValueError("the time window for companions must be above 0")
    veto_thresholds(result["veto_thresholds"])
    lxe_radius, lxe_height = PRESETS[result["preset"]]["lxe"]
    if not (0 < result["fv_radius"] <= lxe_radius and 0 < result["fv_height"] <= lxe_height):
        raise ValueError("the fiducial volume must fit in the target cylinder "
                         f"(radius {lxe_radius:g} cm, height {lxe_height:g} cm)")
    if result["electron_threshold_keV"] <= 0 or result["window_margin_keV"] < 0:
        raise ValueError("electron threshold must be above 0 and the window margin cannot be negative")
    if result["kernel_rayleigh_cut"] < 0:
        raise ValueError("the Rayleigh cut cannot be negative (0 = no cut)")
    if result["roulette_threshold"] < 0 or not 0 < result["roulette_survival"] <= 1:
        raise ValueError("roulette: the threshold cannot be negative and q must be above 0 and at most 1")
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
    """Short text for the source of a run: particle with energy, name of the spectrum, isotope."""
    spectrum = config.get("spectrum", "single energy")
    if spectrum == ISOTOPE:
        return f"isotope Z={config.get('ion_z')} A={config.get('ion_a')}"
    particle = "neutron, " if config.get("particle") == "neutron" else ""
    if spectrum == SPECTRUM_FILE:
        return f"{particle}spectrum {Path(config.get('spectrum_file', '')).name}"
    if spectrum != "single energy":
        return spectrum
    return f"{particle}{config['energy_MeV']:g} MeV"


def draw_geometry(config, axis):
    """Cross-section of the geometry, the fiducial volume and the source (r-z plane)."""
    preset = PRESETS[config.get("preset", "paper")]
    radius, half = preset["lxe"][0], preset["lxe"][1] / 2
    layers = preset["layers"]
    shielded = bool(layers)
    outer_radius, outer_half = radius, half
    if shielded:
        sizes = []
        for name, thickness, colour in layers:
            outer_radius += thickness
            outer_half += thickness
            sizes.append((name, outer_radius, outer_half, colour))
        for name, r, h, colour in reversed(sizes):
            axis.add_patch(_box(r, h, facecolor=colour, edgecolor="#555555", lw=0.5, label=name))
    axis.add_patch(_box(radius, half, facecolor="#cfe3f5", edgecolor="#2b6ca3", label="target"))
    axis.add_patch(_box(config["fv_radius"], config["fv_height"] / 2, facecolor="#fbe3c0",
                        edgecolor="#c97a12", label="fiducial volume"))
    if shielded:
        axis.plot([], [], color="#b3261e", lw=4, label=f"source (in: {preset['drawn']})")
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
        inset = axis.inset_axes([0.03, 0.03, 0.34 if len(layers) <= 3 else 0.55, 0.30])
        edge = radius
        inset.axvspan(radius - 2.0, radius, color="#cfe3f5")
        inset.text(radius - 1.0, 0.5, "target", rotation=90, ha="center", va="center", fontsize=6)
        for name, thickness, colour in layers:
            last = name == layers[-1][0]
            shown = min(thickness, 2.5) if last else thickness  # water cut off
            source = name == preset["drawn"]
            inset.axvspan(edge, edge + shown, facecolor=colour, edgecolor="#b3261e" if source else "#555555",
                          lw=1.5 if source else 0.5, zorder=3 if source else 2)
            inset.text(edge + shown / 2, 0.5, f"{name} {thickness:g} cm", rotation=90, ha="center",
                       va="center", fontsize=5 if len(layers) > 3 else 6, zorder=4)
            edge += shown
        inset.set_xlim(radius - 2.0, edge)
        inset.set_ylim(0, 1)
        inset.set_yticks([])
        inset.tick_params(labelsize=6)
        inset.set_title("wall, enlarged; r (cm)", fontsize=6, pad=2)


def _box(radius, half, **style):
    from matplotlib.patches import Rectangle

    return Rectangle((-radius, -half), 2 * radius, 2 * half, **style)

