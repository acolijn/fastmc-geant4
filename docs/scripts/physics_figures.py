#!/usr/bin/env python3
"""Figures and numbers of the physics chapter of the manual (docs/physics_*.md).

Inputs
  - Geant4 cross-section tables (group ``physics``) of two short plain runs,
    made with the macros next to this script:
        cd examples/detector
        ../../build/examples/detector/detector ../../docs/scripts/physics_tables_cryostat.mac
        ../../build/examples/detector/detector ../../docs/scripts/physics_tables_shielded.mac
    They give LXe, PTFE, Ti, water (cryostat) and stainless steel (shielded).
  - NIST XCOM table and the Hubbell coherent form factor F(x) of xenon from the
    Python FastMC repository (``--xcom-dir``), for comparison.
  - Incoherent scattering function S(x) of xenon from the Geant4 data set
    G4EMLOW (``$G4LEDATA/comp/ce-sf-54.dat``, or ``--g4ledata``), the file the
    kernel reads. Used for the Compton figures and numbers.
  - Optional: sampled Geant4 neutron final states (``--samples-dir``), CSV
    files of ``/fastmc/physics/sample`` made with physics_samples.mac, for the
    recoil figure. Without it that figure is skipped.

Output: PNG files in docs/img (``physics_*.png``) and a table of numbers on
standard output that the text of the pages quotes.

Usage
  python docs/scripts/physics_figures.py --cryostat C.h5 --shielded S.h5 \
      --xcom-dir ../FastMC/data/xenon_cross_section [--g4ledata DIR] [--samples-dir DIR] \
      [--out docs/img]
"""

import argparse
import os

import h5py
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

ME = 510.99895  # electron mass, keV
RE = 2.8179403262e-13  # classical electron radius, cm
NA = 6.02214076e23
A_XE = 131.293  # g/mol, natural xenon
Z_XE = 54
HC = 12.398419843  # keV Angstrom

MATERIAL_LABEL = {
    "LXe": "liquid xenon (3.0 g/cm³)",
    "G4_TEFLON": "PTFE (2.2 g/cm³)",
    "G4_Ti": "titanium (4.54 g/cm³)",
    "G4_STAINLESS-STEEL": "stainless steel (8.0 g/cm³)",
    "G4_WATER": "water (1.0 g/cm³)",
}
GAMMA_PROC = [("phot", "photoabsorption"), ("compt", "Compton"), ("Rayl", "Rayleigh"), ("conv", "pair production")]
NEUTRON_PROC = [("hadElastic", "elastic"), ("neutronInelastic", "inelastic"), ("nCapture", "capture")]
GAMMA_LINES = [  # keV, label
    (238.6, "Pb-212"), (583.2, "Tl-208"), (609.3, "Bi-214"), (1173.2, "Co-60"), (1332.5, "Co-60"),
    (1460.8, "K-40"), (1764.5, "Bi-214"), (2614.5, "Tl-208"),
]

plt.rcParams.update({"figure.dpi": 110, "savefig.dpi": 140, "font.size": 10, "axes.grid": True,
                     "grid.alpha": 0.3, "legend.frameon": False})


# ---------------------------------------------------------------- reading
def read_tables(path):
    """{particle: {"energy": MeV array, material: {"density": g/cm3, process: 1/cm array}}}"""
    out = {}
    with h5py.File(path, "r") as f:
        g = f["physics"]
        for part in ("gamma", "neutron"):
            d = {"energy": g[part]["energy"][:]}
            for m in g[part]:
                if m == "energy":
                    continue
                d[m] = {p: g[part][m][p][:] for p in g[part][m]}
                d[m]["density"] = float(g[part][m].attrs.get("density", 0.0))
            out[part] = d
    return out


def merge(a, b):
    for part in a:
        for m, v in b[part].items():
            if m not in a[part]:
                a[part][m] = v
    return a


def read_xcom(xdir):
    rows = []
    for line in open(os.path.join(xdir, "gamma_sigma.txt")):
        s = line.split()
        if len(s) == 8:
            try:
                rows.append([float(v) for v in s])
            except ValueError:
                pass
    a = np.array(rows)
    return {"E": a[:, 0], "Rayl": a[:, 1], "compt": a[:, 2], "phot": a[:, 3], "conv": a[:, 4] + a[:, 5], "total": a[:, 6]}


def read_formfactors(xdir):
    """Hubbell coherent form factor of xenon: x (1/Angstrom), F."""
    a = np.loadtxt(os.path.join(xdir, "formfactors.txt"), skiprows=2)
    return a[:, 0], a[:, 1]


def read_scattering_function(g4ledata, Z=Z_XE):
    """S(x) of G4EMLOW, as read by the kernel (FmcScatteringFunction): x (1/Angstrom), S."""
    rows = []
    for line in open(os.path.join(g4ledata, "comp", f"ce-sf-{Z}.dat")):
        v = line.split()
        if len(v) != 2:
            continue
        if float(v[0]) < 0:  # end markers "-1 -1", "-2 -2"
            break
        rows.append([float(v[0]) * 1e-8, float(v[1])])  # x in 1/cm in the file
    a = np.array(rows)
    return a[:, 0], a[:, 1]


def total(d, procs):
    return sum(d[p] for p, _ in procs if p in d)


# ---------------------------------------------------------------- Compton
def compton(E, cos, xS, S):
    """Per-atom dsigma/dOmega (cm2/sr) for free KN (x Z) and KN x S(x); E in keV."""
    k = E / ME
    P = 1.0 / (1.0 + k * (1.0 - cos))
    kn = 0.5 * RE**2 * P**2 * (P + 1.0 / P - (1.0 - cos**2))
    x = E / HC * np.sqrt((1.0 - cos) / 2.0)
    s = np.interp(x, xS, S, right=S[-1])
    return Z_XE * kn, kn * s, P


def compton_dT(E, T, xS, S):
    """Per-atom dsigma/dT (cm2/keV) for deposit T at gamma energy E (keV), free and bound."""
    Ep = E - T
    cos = 1.0 - ME * (1.0 / Ep - 1.0 / E)
    ok = cos >= -1.0
    free, bound, _ = compton(E, np.where(ok, cos, -1.0), xS, S)
    jac = 2.0 * np.pi * ME / Ep**2
    return np.where(ok, free * jac, 0.0), np.where(ok, bound * jac, 0.0)


# ---------------------------------------------------------------- figures, gammas
def fig_gamma_mass_attenuation(t, xc, out):
    E = t["gamma"]["energy"]
    lx = t["gamma"]["LXe"]
    rho = lx["density"]
    fig, ax = plt.subplots(figsize=(6.4, 4.6))
    for (p, lab), c in zip(GAMMA_PROC, ["C0", "C1", "C2", "C3"]):
        y = lx[p] / rho
        m = y > 0
        ax.loglog(E[m], y[m], color=c, label=lab)
        ax.loglog(xc["E"], xc[p], "o", ms=2.5, color=c, alpha=0.6)
    ax.loglog(E, total(lx, GAMMA_PROC) / rho, "k", lw=1.6, label="total")
    ax.loglog(xc["E"], xc["total"], "ko", ms=2.5, alpha=0.6, label="NIST XCOM (points)")
    ax.axvline(0.03456, color="grey", ls=":", lw=0.8)
    ax.text(0.036, 2e3, "K edge\n34.6 keV", fontsize=8, color="grey")
    ax.set_xlim(1e-3, 20)
    ax.set_ylim(1e-4, 1e4)
    ax.set_xlabel("gamma energy (MeV)")
    ax.set_ylabel("mass attenuation coefficient μ/ρ (cm²/g)")
    ax.set_title("Xenon: Geant4 (lines, physics list of the example) and XCOM")
    ax.legend(fontsize=8, loc="upper right")
    fig.tight_layout()
    fig.savefig(os.path.join(out, "physics_gamma_attenuation_xe.png"))
    plt.close(fig)


def fig_gamma_fractions(t, out):
    E = t["gamma"]["energy"]
    lx = t["gamma"]["LXe"]
    tot = total(lx, GAMMA_PROC)
    fig, ax = plt.subplots(figsize=(6.4, 3.8))
    for (p, lab), c in zip(GAMMA_PROC, ["C0", "C1", "C2", "C3"]):
        ax.semilogx(E, lx[p] / tot, color=c, label=lab)
    for e, lab in GAMMA_LINES[::2]:
        ax.axvline(e / 1e3, color="grey", lw=0.6, ls=":")
    ax.set_xlim(1e-2, 20)
    ax.set_ylim(0, 1)
    ax.set_xlabel("gamma energy (MeV)")
    ax.set_ylabel("fraction of interactions")
    ax.set_title("Liquid xenon: which process happens (dotted: 239, 609, 1333, 1765 keV)")
    ax.legend(fontsize=8, loc="center right")
    fig.tight_layout()
    fig.savefig(os.path.join(out, "physics_gamma_fractions_xe.png"))
    plt.close(fig)


def fig_gamma_lengths(t, out):
    E = t["gamma"]["energy"]
    fig, ax = plt.subplots(figsize=(6.4, 4.4))
    for m, lab in MATERIAL_LABEL.items():
        if m in t["gamma"]:
            ax.loglog(E, 1.0 / total(t["gamma"][m], GAMMA_PROC), label=lab)
    for e, lab in GAMMA_LINES:
        ax.axvline(e / 1e3, color="grey", lw=0.5, ls=":")
    ax.set_xlim(1e-2, 20)
    ax.set_ylim(1e-3, 100)
    ax.set_xlabel("gamma energy (MeV)")
    ax.set_ylabel("mean free path 1/μ (cm)")
    ax.set_title("Mean free path of gammas (all processes); dotted: common lines")
    ax.legend(fontsize=8, loc="upper left")
    fig.tight_layout()
    fig.savefig(os.path.join(out, "physics_gamma_mfp.png"))
    plt.close(fig)


def fig_compton_angle(xF, F, xS, S, out):
    cos = np.linspace(-1, 1, 4001)
    fig, axs = plt.subplots(1, 2, figsize=(9.6, 3.9))
    for E, c in zip([100, 500, 1000, 2614.5], ["C0", "C1", "C2", "C3"]):
        free, bound, _ = compton(E, cos, xS, S)
        axs[0].plot(np.degrees(np.arccos(cos)), free / Z_XE / RE**2, color=c, lw=0.9, ls="--")
        axs[0].plot(np.degrees(np.arccos(cos)), bound / Z_XE / RE**2, color=c, label=f"{E:g} keV")
    axs[0].set_xlabel("scattering angle θ (degrees)")
    axs[0].set_ylabel("dσ/dΩ per electron (r$_e^2$/sr)")
    axs[0].set_title("Klein–Nishina (dashed) and × S(x)/Z (solid)")
    axs[0].legend(fontsize=8)
    axs[0].set_xlim(0, 180)
    axs[1].semilogx(xS[1:], S[1:] / Z_XE, label="S(x)/Z, incoherent (G4EMLOW)")
    axs[1].semilogx(xF[1:], (F[1:] / Z_XE) ** 2, label="[F(x)/Z]², coherent (Hubbell 1975)")
    axs[1].set_xlabel("momentum transfer x = sin(θ/2)/λ (1/Å)")
    axs[1].set_ylabel("fraction of free-electron value")
    axs[1].set_title("Xenon")
    axs[1].set_xlim(1e-2, 1e2)
    axs[1].legend(fontsize=8)
    fig.tight_layout()
    fig.savefig(os.path.join(out, "physics_gamma_compton_angle.png"))
    plt.close(fig)


def fig_compton_spectrum(xS, S, out):
    fig, axs = plt.subplots(1, 2, figsize=(9.6, 3.9))
    for E, c in zip([238.6, 609.3, 1332.5, 2614.5], ["C0", "C1", "C2", "C3"]):
        Tmax = E * 2 * E / ME / (1 + 2 * E / ME)
        T = np.linspace(1e-3, Tmax * 0.99999, 3000)
        free, bound = compton_dT(E, T, xS, S)
        axs[0].plot(T, bound * 1e24, color=c, label=f"{E:g} keV, edge {Tmax:.0f} keV")
        Tl = np.logspace(-2, np.log10(min(100, Tmax)), 600)
        fl, bl = compton_dT(E, Tl, xS, S)
        axs[1].loglog(Tl, fl * 1e24, color=c, ls="--", lw=0.9)
        axs[1].loglog(Tl, bl * 1e24, color=c)
    axs[0].set_xlabel("energy deposit T (keV)")
    axs[0].set_ylabel("dσ/dT per atom (b/keV)")
    axs[0].set_title("Compton deposit spectrum in xenon (KN × S)")
    axs[0].legend(fontsize=7.5, loc="lower right")
    axs[0].set_yscale("log")
    axs[0].set_ylim(5e-4, 1)
    axs[1].set_xlabel("energy deposit T (keV)")
    axs[1].set_ylabel("dσ/dT per atom (b/keV)")
    axs[1].set_title("Low deposits: free KN (dashed), bound (solid)")
    fig.tight_layout()
    fig.savefig(os.path.join(out, "physics_gamma_compton_spectrum.png"))
    plt.close(fig)


# ---------------------------------------------------------------- figures, neutrons
def fig_neutron_xs_xe(t, out):
    E = t["neutron"]["energy"]
    lx = t["neutron"]["LXe"]
    n = lx["density"] * NA / A_XE  # atoms/cm3
    fig, axs = plt.subplots(2, 1, figsize=(6.4, 7.0))
    for ax, lo in zip(axs, (1e-9, 1e-2)):
        m = E >= lo
        for (p, lab), c in zip(NEUTRON_PROC, ["C0", "C1", "C2"]):
            y = lx[p] / n * 1e24
            k = m & (y > 0)
            ax.loglog(E[k], y[k], color=c, label=lab, lw=0.9)
        ax.loglog(E[m], total(lx, NEUTRON_PROC)[m] / n * 1e24, "k", lw=1.2, label="total")
        ax.set_xlim(lo, 20)
        ax.set_xlabel("neutron energy (MeV)")
        ax.set_ylabel("cross-section per atom (b)")
    axs[0].loglog(E, 24.9 * np.sqrt(2.53e-8 / E), color="C2", ls=":", lw=0.9, label="1/v, 24.9 b at 0.0253 eV")
    axs[0].set_ylim(1e-3, 1e4)
    axs[0].set_title("Natural xenon, Geant4 (G4NDL), 1 meV to 20 MeV")
    axs[0].legend(fontsize=8, loc="lower left")
    axs[1].set_ylim(1e-3, 30)
    axs[1].set_title("10 keV to 20 MeV (range of the recoils of interest)")
    fig.tight_layout()
    fig.savefig(os.path.join(out, "physics_neutron_xs_xe.png"))
    plt.close(fig)


def fig_neutron_lengths(t, out):
    E = t["neutron"]["energy"]
    fig, ax = plt.subplots(figsize=(6.4, 4.4))
    for m, lab in MATERIAL_LABEL.items():
        if m in t["neutron"]:
            ax.loglog(E, 1.0 / total(t["neutron"][m], NEUTRON_PROC), label=lab, lw=0.9)
    ax.set_xlim(1e-3, 20)
    ax.set_ylim(0.1, 100)
    ax.set_xlabel("neutron energy (MeV)")
    ax.set_ylabel("mean free path 1/Σ (cm)")
    ax.set_title("Mean free path of neutrons (all processes)")
    ax.legend(fontsize=8, loc="upper left")
    fig.tight_layout()
    fig.savefig(os.path.join(out, "physics_neutron_mfp.png"))
    plt.close(fig)


def fig_compare_lengths(t, out):
    fig, ax = plt.subplots(figsize=(6.4, 4.0))
    Eg = t["gamma"]["energy"]
    En = t["neutron"]["energy"]
    ax.loglog(Eg, 1.0 / total(t["gamma"]["LXe"], GAMMA_PROC), label="gammas")
    ax.loglog(En, 1.0 / total(t["neutron"]["LXe"], NEUTRON_PROC), label="neutrons")
    ax.set_xlim(1e-2, 20)
    ax.set_ylim(0.01, 100)
    ax.set_xlabel("energy (MeV)")
    ax.set_ylabel("mean free path in liquid xenon (cm)")
    ax.set_title("Gammas and neutrons in liquid xenon (3.0 g/cm³)")
    ax.legend()
    fig.tight_layout()
    fig.savefig(os.path.join(out, "physics_mfp_gamma_neutron.png"))
    plt.close(fig)


def fig_kinematics(out):
    En = np.logspace(-2, np.log10(20), 300)
    fig, axs = plt.subplots(1, 2, figsize=(9.6, 3.9))
    for A, lab in [(1, "H"), (12, "C"), (16, "O"), (19, "F"), (48, "Ti"), (56, "Fe"), (131.3, "Xe")]:
        axs[0].loglog(En, 4 * A / (1 + A) ** 2 * En * 1e3, label=lab)
    axs[0].axhspan(1, 100, color="grey", alpha=0.12)
    axs[0].text(0.012, 30, "search range", fontsize=8, color="grey")
    axs[0].set_xlabel("neutron energy (MeV)")
    axs[0].set_ylabel("largest recoil energy (keV)")
    axs[0].set_title("E$_R^{max}$ = 4A/(1+A)² E$_n$")
    axs[0].legend(fontsize=8, ncol=2)
    # Watt spectrum of U-238 spontaneous fission
    E = np.linspace(0.01, 12, 1200)
    a, b = 0.6483, 6.811
    w = np.exp(-E / a) * np.sinh(np.sqrt(b * E))
    w /= np.trapezoid(w, E)
    axs[1].plot(E, w, label="U-238 spontaneous fission (Watt, a = 0.648 MeV, b = 6.81 /MeV)")
    axs[1].set_xlabel("neutron energy (MeV)")
    axs[1].set_ylabel("dN/dE (1/MeV)")
    axs[1].set_title("Source spectrum: fission neutrons")
    axs[1].legend(fontsize=7.5, loc="upper right")
    axs[1].set_ylim(0, 0.55)
    fig.tight_layout()
    fig.savefig(os.path.join(out, "physics_neutron_kinematics.png"))
    plt.close(fig)
    return float(np.trapezoid(E * w, E))


def read_samples(path):
    """CSV of /fastmc/physics/sample: dict of columns (gamma_MeV as list of arrays)."""
    import csv
    cols = {k: [] for k in ("Z", "A", "recoil_keV", "cos_theta", "neutron_MeV", "n_gamma", "gamma_sum_MeV", "others_MeV")}
    with open(path) as fh:
        rows = csv.DictReader(line for line in fh if not line.startswith("#"))
        for r in rows:
            for k in cols:
                cols[k].append(float(r[k]) if r[k] not in ("", "nan") else np.nan)
    return {k: np.array(v) for k, v in cols.items()}


def fig_recoils(sdir, out):
    """Recoil spectra, angles, moderation and inelastic gammas from sampled Geant4 final states."""
    el = [0.1, 0.5, 1, 2, 5, 10]
    fig, axs = plt.subplots(2, 2, figsize=(9.6, 7.6))
    print("== Elastic on xenon, Geant4 samples: mean recoil, <cos theta_lab>, fraction E_R < 1 keV ==")
    for E, c in zip(el, ["C0", "C1", "C2", "C3", "C4", "C5"]):
        d = read_samples(os.path.join(sdir, f"el_LXe_{E:g}MeV.csv"))
        er = d["recoil_keV"]
        emax = 4 * A_XE / (1 + A_XE) ** 2 * E * 1e3
        h, edges = np.histogram(er / emax, bins=50, range=(0, 1), density=True)
        axs[0, 0].step(edges[1:], h, color=c, where="pre", label=f"{E:g} MeV (max {emax:.1f} keV)")
        h, edges = np.histogram(d["cos_theta"], bins=50, range=(-1, 1), density=True)
        axs[0, 1].step(edges[1:], h, color=c, where="pre", label=f"{E:g} MeV")
        print(f"{E:5g} MeV  max {emax:7.2f} keV  mean {er.mean():7.3f} keV  mean/max {er.mean()/emax:.3f}  "
              f"<cos> {np.nanmean(d['cos_theta']):.3f}  f(E_R<1 keV) {np.mean(er < 1):.3f}  f(E_R<10 keV) {np.mean(er < 10):.3f}")
    axs[0, 0].axhline(1.0, color="grey", ls=":", lw=0.8)
    axs[0, 0].set_yscale("log")
    axs[0, 0].set_xlabel("E$_R$ / E$_R^{max}$")
    axs[0, 0].set_ylabel("probability density")
    axs[0, 0].set_title("Xenon recoils, elastic (dotted: isotropic in CM)")
    axs[0, 0].legend(fontsize=7.5)
    axs[0, 1].axhline(0.5, color="grey", ls=":", lw=0.8)
    axs[0, 1].set_yscale("log")
    axs[0, 1].set_xlabel("cos θ of the neutron (lab)")
    axs[0, 1].set_ylabel("probability density")
    axs[0, 1].set_title("Elastic on xenon: angular distribution")
    axs[0, 1].legend(fontsize=7.5)
    print("== Elastic at 1 MeV in other materials: neutron energy after one scatter ==")
    for m, lab, c in [("LXe", "xenon", "C0"), ("G4_Ti", "titanium", "C2"), ("G4_TEFLON", "PTFE", "C1"), ("G4_WATER", "water", "C4")]:
        d = read_samples(os.path.join(sdir, f"el_{m}_1MeV.csv"))
        h, edges = np.histogram(d["neutron_MeV"], bins=100, range=(0, 1), density=True)
        axs[1, 0].step(edges[1:], h, color=c, where="pre", label=lab)
        print(f"{m:10s} mean E' {np.nanmean(d['neutron_MeV']):.3f} MeV  mean ln(E/E') {np.nanmean(np.log(1.0/d['neutron_MeV'])):.4f}")
    axs[1, 0].set_yscale("log")
    axs[1, 0].set_xlabel("neutron energy after one elastic scatter (MeV)")
    axs[1, 0].set_ylabel("probability density (1/MeV)")
    axs[1, 0].set_title("Moderation: 1 MeV neutrons, one scatter")
    axs[1, 0].legend(fontsize=7.5, loc="upper left")
    print("== Inelastic on xenon: gamma sum, neutron energy, recoil ==")
    for E, c in zip([1, 2, 5, 10], ["C2", "C3", "C4", "C5"]):
        d = read_samples(os.path.join(sdir, f"in_LXe_{E:g}MeV.csv"))
        g = d["gamma_sum_MeV"]
        h, edges = np.histogram(g, bins=120, range=(0, 6), density=True)
        axs[1, 1].step(edges[1:], h, color=c, where="pre", label=f"{E:g} MeV")
        print(f"{E:5g} MeV  mean gamma sum {np.mean(g):.3f} MeV  mean n_gamma {np.mean(d['n_gamma']):.2f}  "
              f"f(sum<100 keV) {np.mean(g < 0.1):.3f}  mean recoil {np.mean(d['recoil_keV']):.2f} keV  mean E' {np.nanmean(d['neutron_MeV']):.3f} MeV")
    axs[1, 1].set_yscale("log")
    axs[1, 1].set_xlabel("summed gamma energy (MeV)")
    axs[1, 1].set_ylabel("probability density (1/MeV)")
    axs[1, 1].set_title("Inelastic on xenon: gammas emitted")
    axs[1, 1].legend(fontsize=7.5)
    fig.tight_layout()
    fig.savefig(os.path.join(out, "physics_neutron_recoils.png"))
    plt.close(fig)


# ---------------------------------------------------------------- numbers for the text
def numbers(t, xc, xS, S, mean_watt):
    print("== Gammas: mean free path (cm), all processes, Geant4 ==")
    Eg = t["gamma"]["energy"]
    mats = [m for m in MATERIAL_LABEL if m in t["gamma"]]
    print("E keV  " + "  ".join(f"{m:>18s}" for m in mats))
    for e, lab in GAMMA_LINES:
        row = [np.interp(e / 1e3, Eg, 1.0 / total(t["gamma"][m], GAMMA_PROC)) for m in mats]
        print(f"{e:7.1f} {lab:7s}" + "  ".join(f"{v:18.3f}" for v in row))
    lx = t["gamma"]["LXe"]
    tot = total(lx, GAMMA_PROC)
    print("== Gammas: process fractions in LXe ==")
    for e in (50, 100, 238.6, 500, 1000, 2614.5, 5000, 10000):
        print(f"{e:7.1f} keV " + "  ".join(f"{p} {np.interp(e/1e3, Eg, lx[p]/tot):.3f}" for p, _ in GAMMA_PROC))
    print("== Gammas: Geant4 / XCOM total (incl. Rayleigh) at XCOM energies, LXe ==")
    for e in (0.05, 0.1, 0.2, 0.5, 1.0, 2.0, 5.0, 10.0):
        i = np.argmin(abs(xc["E"] - e))
        g4 = np.interp(xc["E"][i], Eg, tot) / lx["density"]
        print(f"{xc['E'][i]:6.3f} MeV  G4 {g4:.4e}  XCOM {xc['total'][i]:.4e}  ratio {g4/xc['total'][i]:.4f}")
    print("== Compton: fraction of scatters with deposit below T, bound / free ==")
    for E in (238.6, 609.3, 1332.5, 2614.5):
        Tmax = E * 2 * E / ME / (1 + 2 * E / ME)
        T = np.concatenate([np.logspace(-4, 0, 400), np.linspace(1, Tmax * 0.999999, 20000)[1:]])
        f, b = compton_dT(E, T, xS, S)
        cf = np.concatenate([[0], np.cumsum(0.5 * (f[1:] + f[:-1]) * np.diff(T))])
        cb = np.concatenate([[0], np.cumsum(0.5 * (b[1:] + b[:-1]) * np.diff(T))])
        line = []
        for lim in (1, 10, 100):
            line.append(f"T<{lim} keV: bound {np.interp(lim, T, cb)/cb[-1]:.2e} free {np.interp(lim, T, cf)/cf[-1]:.2e}")
        print(f"{E:7.1f} keV  sigma bound/free {cb[-1]/cf[-1]:.3f}  " + "; ".join(line))
    print("== Neutrons: mean free path (cm) and LXe per-atom cross-sections (b) ==")
    En = t["neutron"]["energy"]
    mats = [m for m in MATERIAL_LABEL if m in t["neutron"]]
    nlx = t["neutron"]["LXe"]
    n = nlx["density"] * NA / A_XE
    for e in (2.53e-8, 1e-6, 1e-3, 0.01, 0.1, 0.5, 1.0, 2.0, 5.0, 10.0, 14.0):
        lam = [np.interp(e, En, 1.0 / total(t["neutron"][m], NEUTRON_PROC)) for m in mats]
        xs = {p: np.interp(e, En, nlx[p]) / n * 1e24 for p, _ in NEUTRON_PROC}
        print(f"{e:9.3g} MeV  " + "  ".join(f"{m} {v:.2f}" for m, v in zip(mats, lam))
              + "  |  Xe " + " ".join(f"{p} {v:.3g}" for p, v in xs.items()))
    print(f"== Watt U-238 SF mean energy: {mean_watt:.3f} MeV ==")


def main():
    here = os.path.dirname(os.path.abspath(__file__))
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--cryostat", required=True, help="output file of physics_tables_cryostat.mac")
    ap.add_argument("--shielded", required=True, help="output file of physics_tables_shielded.mac")
    ap.add_argument("--xcom-dir", required=True, help="FastMC/data/xenon_cross_section")
    ap.add_argument("--g4ledata", default=os.environ.get("G4LEDATA"),
                    help="G4EMLOW directory (default: $G4LEDATA)")
    ap.add_argument("--samples-dir", help="directory with the CSV files of physics_samples.mac (optional)")
    ap.add_argument("--out", default=os.path.join(here, "..", "img"))
    a = ap.parse_args()
    t = merge(read_tables(a.cryostat), read_tables(a.shielded))
    xc = read_xcom(a.xcom_dir)
    if not a.g4ledata:
        ap.error("G4EMLOW not found: set G4LEDATA or give --g4ledata")
    xF, F = read_formfactors(a.xcom_dir)
    xS, S = read_scattering_function(a.g4ledata)
    os.makedirs(a.out, exist_ok=True)
    fig_gamma_mass_attenuation(t, xc, a.out)
    fig_gamma_fractions(t, a.out)
    fig_gamma_lengths(t, a.out)
    fig_compton_angle(xF, F, xS, S, a.out)
    fig_compton_spectrum(xS, S, a.out)
    fig_neutron_xs_xe(t, a.out)
    fig_neutron_lengths(t, a.out)
    fig_compare_lengths(t, a.out)
    mean_watt = fig_kinematics(a.out)
    numbers(t, xc, xS, S, mean_watt)
    if a.samples_dir:
        fig_recoils(a.samples_dir, a.out)


if __name__ == "__main__":
    main()
