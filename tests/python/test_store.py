"""Helpers of the run store (analysis/fmcstore.py); the last test makes a run folder of its own."""
import json

import numpy as np
import pytest

import fmcstore


def test_deposit_range_moves_to_nearest_edge():
    edges = np.array(fmcstore.EDGES)
    first, last = fmcstore.deposit_range(0.0, 250.0)
    assert edges[first] == 0.0 and edges[last] == 250.0
    with pytest.raises(fmcstore.FmcError):
        fmcstore.deposit_range(100.0, 100.0)


def test_sites_of():
    assert fmcstore.sites_of(None) is None and fmcstore.sites_of(0) is None
    assert fmcstore.sites_of(2) == 2
    assert fmcstore.sites_of(-3) == [1, 2, 3]


def test_rebinned_sums_the_fine_histogram():
    fine = np.zeros((1, fmcstore.FINE_MAX))
    fine[0, :] = 1.0
    arrays = {"fine_w": fine, "fine_w2": 2 * fine}
    edges, sums, squares = fmcstore.rebinned(arrays, 0, 10, 0.0, 100.0)
    assert list(edges) == [float(e) for e in range(0, 101, 10)]
    assert sums == pytest.approx(np.full(10, 10.0)) and squares == pytest.approx(np.full(10, 20.0))
    with pytest.raises(fmcstore.FmcError):
        fmcstore.rebinned(arrays, 0, 7)


def test_site_folder_from_environment(monkeypatch, tmp_path):
    monkeypatch.setenv("FASTMC_SITE", str(tmp_path / "mysite"))
    assert fmcstore.site_folder() == tmp_path / "mysite"
    monkeypatch.delenv("FASTMC_SITE")
    monkeypatch.setenv("FASTMC_HOME", str(tmp_path))
    assert fmcstore.site_folder() == tmp_path / "site"
    monkeypatch.delenv("FASTMC_HOME")
    assert fmcstore.site_folder() == fmcstore.ROOT.parent / "site"


def test_condor_description_takes_lines_of_the_site(monkeypatch, tmp_path):
    site = tmp_path / "site"
    site.mkdir()
    (site / "condor.extra").write_text("# a comment\n+UseOS = \"el9\"\n\n+JobCategory = \"medium\"\n")
    monkeypatch.setenv("FASTMC_SITE", str(site))
    store = fmcstore.Store(tmp_path / "runs")
    text, _ = fmcstore.CondorRunner().description(store, "000001", ["000"])
    assert '+UseOS = "el9"' in text and '+JobCategory = "medium"' in text and "a comment" not in text
    monkeypatch.setenv("FASTMC_SITE", str(tmp_path / "none"))
    text, _ = fmcstore.CondorRunner().description(store, "000001", ["000"])
    assert "UseOS" not in text


def test_read_fills_settings_an_older_run_lacks(tmp_path):
    # A neutron run made before the form setting hp_doppler existed ran with Doppler broadening.
    folder = tmp_path / "000001"
    folder.mkdir()
    document = dict(settings=dict(form=dict(particle="neutron")), execution=dict(jobs=[]))
    (folder / "run.json").write_text(json.dumps(document))
    store = fmcstore.Store(tmp_path, exe="/bin/true")
    assert store.read("000001")["settings"]["form"]["hp_doppler"] is True
    document["settings"]["form"]["hp_doppler"] = False
    (folder / "run.json").write_text(json.dumps(document))
    assert store.read("000001")["settings"]["form"]["hp_doppler"] is False


def test_target_liquid_listed_first():
    assert fmcstore._xenon_first(["G4_TEFLON", "LXe", "G4_WATER"])[0] == "LXe"
    assert fmcstore._xenon_first(["G4_TEFLON", "G4_Ti", "LAr"])[0] == "LAr"
