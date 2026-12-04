#!/usr/bin/env python
"""Test of the form setting hp_doppler (Doppler broadening of the Geant4 neutron cross-sections).

 1. Default for neutrons (off since release 1.1.0): the macro has
    /process/had/particle_hp/neglect_Doppler_broadening true before /run/initialize.
 2. On, a gamma run, and the form of a neutron run made before the setting existed (it ran with
    Doppler broadening): no ParticleHP command.
 3. Geant4 accepts the command: a short plain neutron run with it finishes and its log says that
    Doppler broadening is neglected.
"""

import argparse
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "webapp"), str(ROOT / "analysis")]
import backend  # noqa: E402
import fmcrun  # noqa: E402

LINE = "/process/had/particle_hp/neglect_Doppler_broadening true"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--exe", required=True)
    args = parser.parse_args()
    results = {}

    form = dict(preset="cryostat-innervessel", particle="neutron", energy_MeV=2.0, mode="analog-deposits",
                window=True, window_min=1.0, window_max=100.0, n=200, seed=3)
    def lines(config):
        return fmcrun.macro("x.h5", **backend.settings_of(config))[0].splitlines()

    off = lines(backend.validate(form))
    results["neutron default: command before /run/initialize"] = (
        LINE in off and off.index(LINE) < off.index("/run/initialize"))
    without = {"on": lines(backend.validate(dict(form, hp_doppler=True))),
               "gamma": lines(backend.validate(dict(form, particle="gamma", energy_MeV=1.0))),
               "older run": lines(backend.validate(backend.form_of_run(
                   {key: value for key, value in form.items() if key != "hp_doppler"})))}
    for name, text in without.items():
        results[f"{name}: no ParticleHP command"] = not any("particle_hp" in line for line in text)

    with tempfile.TemporaryDirectory() as directory:
        out = Path(directory) / "off.h5"
        log = Path(directory) / "off.log"
        fmcrun.run(args.exe, out, log=log, **backend.settings_of(backend.validate(form)))
        text = log.read_text(errors="replace")
        results["Geant4 accepts it and neglects Doppler broadening"] = (
            out.exists() and "Doppler broadening will be neglected" in text)

    for name, ok in results.items():
        print(f"{'PASS' if ok else 'FAIL'}  {name}")
    return 0 if all(results.values()) else 1


if __name__ == "__main__":
    sys.exit(main())
