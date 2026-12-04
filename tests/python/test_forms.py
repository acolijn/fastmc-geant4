"""The run form of the dashboard: defaults, checks, and the macro it gives."""
import pytest

import backend
import fmcrun


def macro_lines(**form):
    return fmcrun.macro("out.h5", **backend.settings_of(backend.validate(form)))[0].splitlines()


def test_defaults_are_valid():
    form = backend.validate({})
    assert form["mode"] == "kernel" and form["hp_doppler"] is False


def test_unknown_setting_is_refused():
    with pytest.raises(ValueError):
        backend.validate({"no_such_setting": 1})


@pytest.mark.parametrize("form", [{"mode": "fast"}, {"energy_MeV": 50.0}, {"companion_window_ms": 0},
                                  {"particle": "neutron", "mode": "analog-gamma"}])
def test_bad_values_are_refused(form):
    with pytest.raises(ValueError):
        backend.validate(form)


def test_veto_thresholds():
    assert backend.veto_thresholds("Skin=100, Water=200") == {"Skin": 100.0, "Water": 200.0}
    # old volume name of a form made before release 1.1.0
    assert backend.veto_thresholds("LXeSkin=100") == {"Skin": 100.0}
    with pytest.raises(ValueError):
        backend.veto_thresholds("Skin")


def test_kernel_macro():
    lines = macro_lines(nscatter=[1, 2], window_min=0.0, window_max=250.0)
    assert "/fastmc/enable true" in lines
    assert "/fastmc/nscatter 1 2" in lines
    assert "/fastmc/window 0 250 keV" in lines
    assert lines.index("/process/em/UseGeneralProcess false") < lines.index("/run/initialize")


def test_plain_macro():
    lines = macro_lines(mode="analog-deposits")
    assert "/fastmc/enable false" in lines and "/fastmc/analog/mode deposits" in lines
    assert not any(line.startswith("/fastmc/nscatter") for line in lines)


def test_hp_doppler_off_by_default_for_neutrons():
    line = "/process/had/particle_hp/neglect_Doppler_broadening true"
    lines = macro_lines(particle="neutron", energy_MeV=2.0)
    assert lines.index(line) < lines.index("/run/initialize")
    assert not any("particle_hp" in item for item in macro_lines(particle="neutron", energy_MeV=2.0, hp_doppler=True))
    assert not any("particle_hp" in item for item in macro_lines(particle="gamma"))


def test_older_neutron_run_keeps_doppler_broadening():
    # A neutron run made before hp_doppler existed ran with Doppler broadening.
    old = backend.form_of_run(dict(particle="neutron", energy_MeV=2.0))
    assert old["hp_doppler"] is True
    lines = macro_lines(**old)
    assert not any("particle_hp" in item for item in lines)


def test_form_of_an_older_run_still_works():
    # A run made before hp_doppler and the neutron settings existed: the defaults fill them in.
    old = {key: value for key, value in backend.validate({}).items()
           if key not in ("hp_doppler", "neutron_min_energy_keV", "companion_window_ms")}
    settings = backend.settings_of(old)
    assert settings["neutron_min_energy_keV"] == 10.0 and "extra" not in settings
    neutron = {key: value for key, value in backend.validate(dict(particle="neutron", energy_MeV=2.0)).items()
               if key != "hp_doppler"}
    assert "extra" not in backend.settings_of(neutron)


def test_form_with_removed_roulette_settings_still_works():
    # Runs made while the Russian roulette existed (removed before release 1.1.0) store its settings,
    # always off: the form drops them and gives the same macro.
    old = {**backend.validate({}), "roulette": False, "roulette_threshold": 1e-12, "roulette_survival": 0.1}
    form = backend.validate(backend.form_of_run(old))
    assert "roulette" not in form
    assert macro_lines(**form) == macro_lines()
    assert not any("roulette" in line for line in macro_lines())


def test_macro_refuses_unknown_settings():
    with pytest.raises(ValueError):
        fmcrun.macro("out.h5", no_such_setting=1)
