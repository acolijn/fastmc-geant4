"""Rates, errors and acceleration factor of analysis/fmc.py on events made up by hand."""
import numpy as np
import pandas as pd
import pytest

import fmc


def make_run(primaries, rows):
    """rows: (primary, weight, nsites, edep)."""
    events = pd.DataFrame(rows, columns=["primary", "weight", "nsites", "edep"])
    return fmc.Run(events, primaries, [{"primaries": primaries}])


def test_score_by_hand():
    # Primary 0 has two events (summed before squaring), primary 1 one, primaries 2 and 3 none.
    run = make_run(4, [(0, 0.5, 1, 10.0), (0, 0.25, 1, 20.0), (1, 1.0, 1, 30.0)])
    result = fmc.score(run)
    x = np.array([0.75, 1.0, 0.0, 0.0])
    rate = x.mean()
    error = np.sqrt((np.mean(x**2) - rate**2) / 4)
    assert result["rate"] == pytest.approx(rate)
    assert result["error"] == pytest.approx(error)
    assert result["c2"] == pytest.approx(np.mean(x**2) / rate**2 - 1)
    assert result["primaries_with_event"] == 2
    assert result["largest_share"] == pytest.approx(1.0 / 1.75)


def test_plain_monte_carlo_gives_binomial_c2():
    # Weight 1, one event for 10 of 1000 primaries: c^2 = (1 - R) / R and alpha = 1.
    run = make_run(1000, [(i, 1.0, 1, 5.0) for i in range(10)])
    result = fmc.score(run)
    assert result["rate"] == pytest.approx(0.01)
    assert result["c2"] == pytest.approx(fmc.c2_plain(0.01))
    assert fmc.alpha(result)[0] == pytest.approx(1.0)


def test_empty_selection():
    run = make_run(10, [(0, 1.0, 2, 5.0)])
    result = fmc.score(run, run.select(nsites=1))
    assert result["rate"] == 0.0 and result["events"] == 0 and np.isinf(result["c2"])


def test_select_window_is_half_open():
    run = make_run(3, [(0, 1.0, 1, 0.0), (1, 1.0, 1, 250.0), (2, 1.0, 2, 100.0)])
    assert list(run.select(nsites=1, edep=(0.0, 250.0))) == [True, False, False]
    assert list(run.select(nsites=[1, 2])) == [True, True, True]


def test_histogram_per_primary():
    run = make_run(2, [(0, 0.5, 1, 1.0), (1, 2.0, 1, 1.5), (1, 1.0, 1, 3.0)])
    values, errors = fmc.histogram(run, "edep", np.array([0.0, 2.0, 4.0]))
    assert values == pytest.approx([1.25, 0.5])
    assert errors == pytest.approx([np.sqrt(0.25 + 4.0) / 2, 0.5])


def test_compare_in_units_of_error():
    assert fmc.compare({"rate": 1.1, "error": 0.03}, {"rate": 1.0, "error": 0.04}) == pytest.approx(2.0)
