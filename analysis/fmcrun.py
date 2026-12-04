"""Start runs of the example application `detector` from Python.

A run is described by keyword arguments; a macro is written from them and
executed. Used by the tests, analysis scripts and the web application.

    from fmcrun import run
    run(exe, out="events.csv", mode="kernel", energy_MeV=1.0, n=1000000)
"""

import os
import subprocess
import time
from pathlib import Path

DEFAULTS = dict(
    mode="kernel",            # kernel | analog-gamma | analog-deposits | analog-neutron
    em="livermore",           # electromagnetic physics of the application
    preset="presets/paper.mac",
    source="presets/paper_source.mac",
    target_element=None,      # None: the preset (xenon); "Xe" or "Ar": /detector/targetElement
    particle="gamma",
    ion=None,                 # (Z, A): radioactive ion at rest instead of particle and energy
    spectrum=None,            # file with two columns, energy in MeV and intensity: energy spectrum
    energy_MeV=1.0,
    lines=None,               # discrete energies: [(energy in MeV, relative intensity), ...]
    n=100000,
    seed=1,
    threads=1,
    fv=("cylinder", 57.0, 134.0, 0.0, 0.0, 0.0),   # shape, sizes and centre in cm
    active=("Target",),
    xsec="geant4",            # geant4 | xcom
    grid="accurate",          # accurate | python
    scattering_function=True,
    track_electrons=False,    # electrons above the threshold followed by Geant4
    electron_threshold_keV=200.0,
    window_margin_keV=0.0,
    passive_scatters=True,    # kernel also after scatters in passive materials
    passive_secondaries=True, # and for gammas made by secondaries there
    doppler=False,            # shell binding and Doppler broadening in the kernel
    kernel_rayleigh=False,    # Rayleigh scattering followed on the photon path of the kernel
    kernel_rayleigh_cut=50.0, # with kernel_rayleigh: optical depth after which no more scatters are drawn
    general_process=False,    # Geant4 general gamma process; fastmc stops if it is on
    neutron_min_energy_keV=10.0,   # no kernel call for neutrons below this energy
    neutron_secondaries=True,      # gammas etc. of forced neutron interactions followed by Geant4
    neutron_force_elastic=False,   # forced neutron interactions elastic, with weight
    follow_out="neutron",          # none | neutron | all: particle after the last site followed
    companions="auto",             # other particles of the event veto or add sites: True, False,
                                   # or "auto" (on for events with a primary neutron)
    cluster_sites=False,           # sites of kernel events clustered as plain Geant4 deposits
    companion_window_ms=1.0,       # time window for companions and followed particles
    veto_threshold_keV=0.0,        # energy outside the FV (per volume) that vetoes an event
    veto_thresholds_keV=None,      # {logical volume name: threshold in keV}
    roulette=False,           # Russian roulette on kernel calls with a small largest weight
    roulette_threshold=1e-12, # largest possible event weight below which the roulette is played
    roulette_survival=0.1,    # probability q that such a start point is kept (weight 1/q)
    window_keV=None,          # (Emin, Emax) or None
    nscatter=(1,),
    rayleigh=True,            # False: Rayleigh scattering switched off in Geant4 (plain Geant4, and
                              # the walker in passive materials). Every list has it, also "standard".
    cluster_radius_mm=3.0,
    extra=(),                 # more macro lines, before /run/initialize
    extra_idle=(),            # more macro lines, after /run/initialize
)


def macro(out, **settings):
    """The macro text of a run."""
    s = {**DEFAULTS, **settings}
    unknown = set(settings) - set(DEFAULTS)
    if unknown:
        raise ValueError(f"unknown settings: {sorted(unknown)}")
    kernel = s["mode"] == "kernel"
    lines = [f"/control/execute {s['preset']}"]
    if s["target_element"]:
        lines.append(f"/detector/targetElement {s['target_element']}")
    lines += [f"/fastmc/active/add {name}" for name in s["active"]]
    shape, *numbers = s["fv"]
    if shape == "volume":
        lines.append(f"/fastmc/fv/volume {numbers[0]}")
    else:
        lines.append(f"/fastmc/fv/{shape} " + " ".join(f"{v:g}" for v in numbers) + " cm")
    lines.append(f"/fastmc/enable {'true' if kernel else 'false'}")
    if kernel:
        lines += [f"/fastmc/gamma/xsec {s['xsec']}",
                  f"/fastmc/gamma/comptonGrid {s['grid']}",
                  f"/fastmc/gamma/scatteringFunction {'true' if s['scattering_function'] else 'false'}",
                  f"/fastmc/gamma/doppler {'true' if s['doppler'] else 'false'}",
                  f"/fastmc/gamma/rayleigh {'true' if s['kernel_rayleigh'] else 'false'}",
                  f"/fastmc/gamma/rayleighCut {s['kernel_rayleigh_cut']:g}",
                  f"/fastmc/neutron/minEnergy {s['neutron_min_energy_keV']:g} keV",
                  f"/fastmc/neutron/secondaries {'true' if s['neutron_secondaries'] else 'false'}",
                  f"/fastmc/neutron/forceElastic {'true' if s['neutron_force_elastic'] else 'false'}",
                  f"/fastmc/followOut {s['follow_out']}",
                  f"/fastmc/gamma/trackElectrons {'true' if s['track_electrons'] else 'false'}",
                  f"/fastmc/gamma/electronThreshold {s['electron_threshold_keV']:g} keV",
                  f"/fastmc/windowMargin {s['window_margin_keV']:g} keV",
                  f"/fastmc/passiveScatters {'true' if s['passive_scatters'] else 'false'}",
                  f"/fastmc/passiveSecondaries {'true' if s['passive_secondaries'] else 'false'}",
                  "/fastmc/nscatter " + " ".join(str(k) for k in s["nscatter"])]
        if s["roulette"]:
            lines += ["/fastmc/roulette/use true",
                      f"/fastmc/roulette/threshold {s['roulette_threshold']:g}",
                      f"/fastmc/roulette/survival {s['roulette_survival']:g}"]
    else:
        lines += ["/fastmc/analog/enable true",
                  "/fastmc/analog/mode " + {"analog-gamma": "gamma", "analog-neutron": "neutron"}.get(
                      s["mode"], "deposits"),
                  f"/fastmc/analog/clusterRadius {s['cluster_radius_mm']:g} mm"]
    lines += [f"/fastmc/clusterSites {'true' if s['cluster_sites'] else 'false'}",
              "/fastmc/companions " + (s["companions"] if isinstance(s["companions"], str)
                                       else ("true" if s["companions"] else "false")),
              f"/fastmc/companionWindow {s['companion_window_ms']:g} ms",
              f"/fastmc/vetoThreshold {s['veto_threshold_keV']:g} keV"]
    lines += [f"/fastmc/vetoThreshold {value:g} keV {volume}"
              for volume, value in (s["veto_thresholds_keV"] or {}).items()]
    if s["window_keV"] is not None:
        lines.append(f"/fastmc/window {s['window_keV'][0]:g} {s['window_keV'][1]:g} keV")
    lines += list(s["extra"])
    lines += [f"/run/numberOfThreads {s['threads']}",
              f"/process/em/UseGeneralProcess {'true' if s['general_process'] else 'false'}",
              "/run/initialize"]
    if not s["rayleigh"]:
        lines.append("/process/inactivate Rayl")
    if s["ion"] is not None:
        # Geant4 11.2 and later do not decay nuclides with a mean life above one year by default.
        lines.append("/process/had/rdm/thresholdForVeryLongDecayTime 1.0e+60 year")
    lines += list(s["extra_idle"])
    lines.append(f"/random/setSeeds {s['seed']} {s['seed'] + 7919}")
    # One source per energy; a single energy is one source of intensity 1.
    for index, (energy, intensity) in enumerate(s["lines"] or [(s["energy_MeV"], 1.0)]):
        lines += [f"/gps/source/{'intensity' if index == 0 else 'add'} {intensity:g}",
                  f"/control/execute {s['source']}"]
        if s["ion"] is not None:
            lines += ["/gps/particle ion", f"/gps/ion {s['ion'][0]} {s['ion'][1]} 0 0",
                      "/gps/ene/mono 0 keV"]
        elif s["spectrum"] is not None:
            lines += [f"/gps/particle {s['particle']}", "/gps/ene/type Arb", "/gps/hist/type arb",
                      f"/gps/hist/file {Path(s['spectrum']).resolve()}", "/gps/hist/inter Lin"]
        else:
            lines += [f"/gps/particle {s['particle']}", f"/gps/ene/mono {energy:g} MeV"]
    lines += [f"/run/printProgress {max(1, s['n'] // 10)}",
              f"/fastmc/output/file {out}",
              f"/run/beamOn {s['n']}"]
    return "\n".join(lines) + "\n", s["em"]


def run(exe, out, data=None, log=None, **settings):
    """Run the application; returns the wall time in seconds. out: path of the event file."""
    out = Path(out).resolve()
    out.parent.mkdir(parents=True, exist_ok=True)
    text, em = macro(out.name, **settings)
    macro_path = out.with_suffix(".mac")
    macro_path.write_text(text)
    return execute(exe, macro_path, em, data=data, log=log)


def execute(exe, macro_path, em, data=None, log=None):
    """Run the application on an existing macro, in the folder of the macro; returns the wall
    time in seconds. The log goes to <macro>.log unless a path is given."""
    macro_path = Path(macro_path).resolve()
    env = dict(os.environ)
    if data is not None:
        env["FASTMC_DATA"] = str(Path(data).resolve())
    log_path = Path(log) if log else macro_path.with_suffix(".log")
    start = time.time()
    with open(log_path, "w") as handle:
        status = subprocess.run([str(Path(exe).resolve()), str(macro_path), em], cwd=macro_path.parent,
                                stdout=handle, stderr=subprocess.STDOUT, env=env)
    if status.returncode != 0:
        tail = "".join(open(log_path, errors="replace").readlines()[-25:])
        raise RuntimeError(f"run failed with code {status.returncode}, log {log_path}:\n{tail}")
    return time.time() - start
