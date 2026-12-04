"""Independent numpy reference for the gamma physics of fastmc.

Two calculations of the Compton cumulative distribution (Klein-Nishina times
the scattering function S(x) of the Geant4 data set G4EMLOW, EPDL97 = Hubbell 1975):

* ``Reference``: fine logarithmic grid in 1 - cos(theta), trapezoidal integral.
* ``PythonFastMC``: the numerical procedure of the Python FastMC code
  (physics.py, do_compton): 10001 points uniform in cos(theta), cumulative sum.

Energies in MeV.
"""

import os
from pathlib import Path

import numpy as np

M_ELECTRON = 0.5109989461  # MeV
RE2 = 0.07940775  # barn
X_FACTOR = 20.60774
AVOGADRO = 0.6022140857  # 1e24 / mol


def load_scattering_function(z=54):
    """S(x) of G4EMLOW comp/ce-sf-<z>.dat; x converted from 1/cm to 1/Angstrom."""
    table = np.loadtxt(Path(os.environ["G4LEDATA"]) / "comp" / f"ce-sf-{z}.dat")
    table = table[table[:, 0] >= 0.]  # end markers -1 and -2
    return table[:, 0] * 1e-8, table[:, 1]


def load_xcom(data_dir, z=54):
    """Columns: E, coherent, incoherent, photo, pair nuclear, pair electron, total, total no coherent."""
    rows = []
    with open(Path(data_dir) / f"xcom_Z{z}.txt") as handle:
        for number, line in enumerate(handle):
            if number < 6 or len(line) < 8:
                continue
            values = line[7:].split()
            if len(values) == 8:
                rows.append([float(v) for v in values])
    return np.array(rows)


def one_minus_cos_of_deposit(energy, deposit):
    deposit = np.asarray(deposit, dtype=float)
    with np.errstate(divide="ignore", invalid="ignore"):
        t = M_ELECTRON * (1.0 / (energy - deposit) - 1.0 / energy)
    t = np.where(deposit >= energy, 2.0, t)
    t = np.where(deposit <= 0.0, 0.0, t)
    return np.clip(t, 0.0, 2.0)


def dsigma(energy, t, x_table, s_table):
    """Differential cross-section in barn/sr as a function of t = 1 - cos(theta)."""
    k = energy / M_ELECTRON
    ff = 1.0 + k * t
    cos_theta = 1.0 - t
    klein_nishina = RE2 * (1.0 + cos_theta**2 + k**2 * t**2 / ff) / ff**2 / 2.0
    x = 2.0 * k * np.sqrt(t / 2.0) * X_FACTOR
    return klein_nishina * np.interp(x, x_table, s_table)


class Reference:
    """Fine-grid cumulative distribution G(t) = P(1 - cos < t)."""

    def __init__(self, energy, x_table, s_table, points=400000):
        self.energy = energy
        self.t = np.concatenate([[0.0], np.logspace(-14, np.log10(2.0), points)])
        self.t[-1] = 2.0
        f = dsigma(energy, self.t, x_table, s_table)
        integral = np.concatenate([[0.0], np.cumsum(0.5 * (f[1:] + f[:-1]) * np.diff(self.t))])
        self.total_barn = 2.0 * np.pi * integral[-1]
        self.cdf = integral / integral[-1]

    def below(self, deposit):
        """Probability of a deposit below the given value."""
        return np.interp(one_minus_cos_of_deposit(self.energy, deposit), self.t, self.cdf)

    def window(self, low, high):
        return self.below(high) - self.below(low)


class PythonFastMC:
    """The procedure of the Python FastMC code: C(cos) on 10001 uniform points."""

    def __init__(self, energy, x_table, s_table):
        self.energy = energy
        self.cos = np.linspace(-1.0, 1.0, 10001, endpoint=True)
        f = dsigma(energy, 1.0 - self.cos, x_table, s_table)
        self.cdf = f.cumsum() / f.sum()

    def below(self, deposit):
        cos_min = 1.0 - one_minus_cos_of_deposit(self.energy, deposit)
        return 1.0 - np.interp(cos_min, self.cos, self.cdf)

    def window(self, low, high):
        return self.below(high) - self.below(low)
