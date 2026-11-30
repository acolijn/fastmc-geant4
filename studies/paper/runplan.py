#!/usr/bin/env python
"""The runs of the paper (run plan of 29 November 2026) as forms for `fmc submit`.

    python runplan.py            table of the runs
    python runplan.py LABEL      the form of one run as JSON, for `fmc submit --config -`
    python runplan.py --submit LABEL [LABEL ...]
                                 the `fmc submit` call per run, executed on the store given by
                                 --store (default: the default store), so that every run is in
                                 the run list with name, tags and comment

Nothing is simulated by this script itself: it only calls `fmc submit`.
Label, purpose and paper item of every run are in its name, tags and comment.
"""

import argparse
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TAG = "paper-v1"

G4_IN, G4_OUT = "size-xenonnt-innervessel", "size-xenonnt-outervessel"
SIZE = {"size-xenonnt": (65.0, 150.0, 57.17, 134.34), "size-lz": (75.0, 150.0, 67.08, 134.16),
        "size-xlzd60": (149.0, 297.0, 138.28, 275.55), "size-xlzd80": (149.0, 396.0, 137.31, 372.61)}


def fiducial(preset):
    radius, height = SIZE[preset.rsplit("-", 1)[0]][2:]
    return dict(fv_radius=radius, fv_height=height)


def plain(preset, **more):
    form = dict(preset=preset, mode="analog-deposits", em="livermore", rayleigh=True, window=True,
                window_min=0.0, window_max=250.0, **fiducial(preset))
    form.update(more)
    return form


def gamma_kernel(preset, **more):
    """"Full" kernel for gammas.

    follow_out="all": the gamma after its last forced interaction is followed by Geant4 once it
    leaves the active volumes. Without it (follow_out "neutron"), gammas that leave the xenon,
    scatter back from the vessels or the water and deposit energy in the skin are not vetoed:
    kernel/plain = 1.36 in the XENONnT-size cryostat at 2.615 MeV (X2/X1, stbc:000027/000034),
    1.055 +- 0.021 with follow_out "all" (debug runs D3/D5, stbc:000042/000047).
    """
    form = dict(preset=preset, mode="kernel", em="livermore", rayleigh=True, window=True,
                window_min=0.0, window_max=250.0, nscatter=[1, 2, 3, 4], scattering_function=True,
                doppler=True, kernel_rayleigh=True, track_electrons=True, electron_threshold_keV=10.0,
                window_margin_keV=30.0, passive_scatters=True, companions="on", cluster_sites=True,
                follow_out="all", **fiducial(preset))
    form.update(more)
    return form


def neutron_kernel(preset, **more):
    form = dict(preset=preset, mode="kernel", em="livermore", particle="neutron", window=True,
                window_min=1.0, window_max=100.0, nscatter=[1, 2, 3], follow_out="neutron",
                neutron_secondaries=True, neutron_force_elastic=False, passive_scatters=True,
                companions="on", cluster_sites=True, **fiducial(preset))
    form.update(more)
    return form


def neutron_plain(preset, **more):
    return plain(preset, particle="neutron", window_min=1.0, window_max=100.0, **more)


CO60 = dict(spectrum="isotope (radioactive ion at rest)", ion_z=27, ion_a=60)
RUNS = {}


def add(label, what, block, paper, form, n, jobs, partner=""):
    kind = "kernel" if form["mode"] == "kernel" else "plain"
    form = dict(form, n=int(n), seed=1000 * (len(RUNS) + 1) + 1, threads=1)
    comment = f"Run plan {label}: {paper}."
    if partner:
        comment += f" Partner: {partner}."
    RUNS[label] = dict(name=f"{label} | {kind} | {what}", tags=[TAG, block] + ([f"pair-{label}-{partner}"]
                       if partner and label < partner else [f"pair-{partner}-{label}"] if partner else []),
                       comment=comment, jobs=jobs, form=form)


# R4: bare cylinder, physics options
add("R4", "gamma 1.5 MeV, full kernel, bare cylinder", "physics-options",
    "table physics options, row electron transport; reference plain run stbc:000019",
    dict(gamma_kernel("size-xenonnt-innervessel"), preset="paper", energy_MeV=1.5, fv_radius=57.0, fv_height=134.0,
         kernel_rayleigh=False, passive_scatters=True, companions="off", follow_out="neutron"), 2e7, 40)

# X: 2.615 MeV from the cryostat
for a, b, preset, where in (("X1", "X2", G4_IN, "inner vessel"), ("X3", "X4", G4_OUT, "outer vessel")):
    add(a, f"gamma 2.615 MeV, {where}, G4", "gamma-2615", "figures 2 and 3, table passive materials",
        plain(preset, energy_MeV=2.615), 4e9, 200, b)
    add(b, f"gamma 2.615 MeV, {where}, G4, full", "gamma-2615",
        "figures 2 and 3, table passive materials, acceleration factors", gamma_kernel(preset, energy_MeV=2.615),
        2e7, 100, a)
for label, preset, where in (("X5", G4_IN, "inner vessel"), ("X6", G4_OUT, "outer vessel")):
    add(label, f"gamma 2.615 MeV, {where}, G4, passive scatters off", "gamma-2615",
        "table passive materials: rate without scatters in passive materials",
        gamma_kernel(preset, energy_MeV=2.615, passive_scatters=False), 1e7, 50)

# S: Co-60
for a, b, preset, where in (("S1", "S2", G4_IN, "inner vessel"), ("S3", "S4", G4_OUT, "outer vessel")):
    add(a, f"Co-60, {where}, G4", "co60", "figure and table Co-60 (companion veto)", plain(preset, **CO60),
        2e9, 200, b)
    add(b, f"Co-60, {where}, G4, full", "co60", "figure and table Co-60 (companion veto)",
        gamma_kernel(preset, nscatter=[1, 2, 3, 4, 5], **CO60), 2e7, 100, a)
add("S5", "Co-60, inner vessel, G4, companions off", "co60", "table Co-60: rate without the companion veto",
    gamma_kernel(G4_IN, nscatter=[1, 2, 3, 4, 5], companions="off", **CO60), 5e6, 50)

# N: neutrons
for index, energy in enumerate((2.0, 5.0, 10.0)):
    a, b = f"N{2 * index + 1}", f"N{2 * index + 2}"
    add(a, f"neutron {energy:g} MeV, inner vessel, G4", "neutron", "figure and table neutrons",
        neutron_plain(G4_IN, energy_MeV=energy), 2e7, 40, b)
    add(b, f"neutron {energy:g} MeV, inner vessel, G4", "neutron",
        "figure and table neutrons, acceleration factors, figure factor against energy",
        neutron_kernel(G4_IN, energy_MeV=energy), 2e6, 100, a)
add("N7", "neutron 10 MeV, inner vessel, G4, companions off", "neutron",
    "table neutrons: rate without the veto by gammas of inelastic scatters",
    neutron_kernel(G4_IN, energy_MeV=10.0, companions="off"), 5e5, 50)

# P: factor against energy
for index, energy in enumerate((0.3, 0.5, 0.662, 1.0, 1.461, 2.0)):
    add(f"P{index + 1}", f"gamma {energy:g} MeV, inner vessel, G4, full", "scan-energy",
        "figure acceleration factor against energy (2.615 MeV: X2)", gamma_kernel(G4_IN, energy_MeV=energy),
        4e6, 20)
for index, energy in enumerate((0.5, 1.0)):
    add(f"P{index + 7}", f"neutron {energy:g} MeV, inner vessel, G4", "scan-energy",
        "figure acceleration factor against energy (2, 5, 10 MeV: N2, N4, N6)",
        neutron_kernel(G4_IN, energy_MeV=energy), 1e6, 50)

# Z: factor against size
for index, name in enumerate(("size-lz", "size-xlzd60", "size-xlzd80")):
    add(f"Z{index + 1}", f"gamma 2.615 MeV, inner vessel, {name}, full", "scan-size",
        "figure and table detector size (XENONnT size: X2)",
        gamma_kernel(name + "-innervessel", energy_MeV=2.615), 4e6, 40)
for index, name in enumerate(("size-lz", "size-xlzd60", "size-xlzd80")):
    add(f"Z{index + 4}", f"neutron 2 MeV, inner vessel, {name}", "scan-size",
        "figure and table detector size (XENONnT size: N2)",
        neutron_kernel(name + "-innervessel", energy_MeV=2.0), 5e5, 50)

# F: factor against the fiducial volume, XLZD 60 t size
RADIUS, HEIGHT = SIZE["size-xlzd60"][:2]
for index, distance in enumerate((2, 4, 6, 8, 10, 15, 20, 30)):
    add(f"F{index + 1}", f"gamma 2.615 MeV, size-xlzd60, FV {distance} cm from the target surface, full",
        "scan-fiducial", "figure acceleration factor against fiducial volume",
        gamma_kernel("size-xlzd60-innervessel", energy_MeV=2.615, fv_radius=RADIUS - distance,
                     fv_height=HEIGHT - 2 * distance), 4e6, 40)
for index, distance in enumerate((2, 8, 15, 30)):
    add(f"F{index + 9}", f"neutron 2 MeV, size-xlzd60, FV {distance} cm from the target surface",
        "scan-fiducial", "figure acceleration factor against fiducial volume",
        neutron_kernel("size-xlzd60-innervessel", energy_MeV=2.0, fv_radius=RADIUS - distance,
                       fv_height=HEIGHT - 2 * distance), 5e5, 50)

# W: full spectrum without energy window, whole xenon target and fiducial volume, all 1e7 primaries
# (figure as figure 2 of draft 1; the windowed accelerated curve is X2). Added after the
# production, at the end so that the seeds of the runs above do not change.
TARGET = dict(fv_radius=SIZE["size-xenonnt"][0], fv_height=SIZE["size-xenonnt"][1])
for a, b, where, volume in (("W1", "W2", "whole target", TARGET), ("W3", "W4", "fiducial volume", {})):
    add(a, f"gamma 2.615 MeV, inner vessel, G4, {where}, no window", "spectrum-full",
        "figure full spectrum, standard against accelerated", plain(G4_IN, energy_MeV=2.615, window=False, **volume),
        1e7, 10, b)
    add(b, f"gamma 2.615 MeV, inner vessel, G4, full, {where}, no window", "spectrum-full",
        "figure full spectrum, standard against accelerated",
        gamma_kernel(G4_IN, energy_MeV=2.615, window=False, **volume), 1e7, 50, a)

# W5-W8: as W1-W4 with 1 MeV gammas, below the threshold of pair creation (no 511 keV line), as the
# 1 MeV figure of draft 1.
for a, b, where, volume in (("W5", "W6", "whole target", TARGET), ("W7", "W8", "fiducial volume", {})):
    add(a, f"gamma 1 MeV, inner vessel, G4, {where}, no window", "spectrum-full",
        "figure full spectrum, standard against accelerated", plain(G4_IN, energy_MeV=1.0, window=False, **volume),
        1e7, 10, b)
    add(b, f"gamma 1 MeV, inner vessel, G4, full, {where}, no window", "spectrum-full",
        "figure full spectrum, standard against accelerated",
        gamma_kernel(G4_IN, energy_MeV=1.0, window=False, **volume), 1e7, 50, a)

# D1-D4: as N1/N2 (2 MeV) and N5/N6 (10 MeV) with the Doppler broadening of the Geant4 neutron
# cross-sections switched off (hp_doppler), on both sides: does it change the rates, and how much
# faster is it (local profile: 3 to 5 times)?
for (a, b), energy in ((("D1", "D2"), 2.0), (("D3", "D4"), 10.0)):
    add(a, f"neutron {energy:g} MeV, inner vessel, G4, no Doppler broadening", "speed",
        "rate and time without Doppler broadening, against N1/N2 and N5/N6",
        neutron_plain(G4_IN, energy_MeV=energy, hp_doppler=False), 2e7, 40, b)
    add(b, f"neutron {energy:g} MeV, inner vessel, G4, no Doppler broadening", "speed",
        "rate and time without Doppler broadening, against N1/N2 and N5/N6",
        neutron_kernel(G4_IN, energy_MeV=energy, hp_doppler=False), 2e6, 100, a)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("labels", nargs="*")
    parser.add_argument("--submit", action="store_true")
    parser.add_argument("--fmc", default=str(ROOT / "bin" / "fmc"), help="the fmc program (with its options)")
    parser.add_argument("--scale", type=float, default=1.0, help="primaries times this (timing runs)")
    parser.add_argument("--jobs", type=int, help="number of jobs instead of that of the plan")
    args = parser.parse_args()
    if not args.labels:
        for label, run in RUNS.items():
            print(f"{label:4s} {run['form']['n']:.0e} {run['jobs']:4d} jobs  {run['name']}")
        return 0
    for label in args.labels:
        run = RUNS[label]
        form = dict(run["form"], n=max(1, int(run["form"]["n"] * args.scale)))
        if not args.submit:
            print(json.dumps(form, indent=1))
            continue
        timing = args.scale != 1.0
        name = run["name"] + (" (timing)" if timing else "")
        tags = ["timing"] if timing else run["tags"]
        command = [*args.fmc.split(), "submit", "--config", "-", "--name", name, "--comment", run["comment"],
                   "--tags", ",".join(tags), "--jobs", str(args.jobs or run["jobs"]), "--where", "condor"]
        done = subprocess.run(command, input=json.dumps(form), text=True, capture_output=True)
        if done.returncode:
            print(label, "NOT submitted:", done.stderr.strip() or done.stdout.strip())
            return 1
        print(label, "submitted as", json.loads(done.stdout)["identity"]["id"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
