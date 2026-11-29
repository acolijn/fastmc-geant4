"""Figures of `fmc figure`: made with matplotlib from the summary file of a run.

Each figure function returns (figure, table); the table (a pandas DataFrame) holds the
numbers of the figure and is what the CSV download gives. render() turns the pair into
PNG, PDF or CSV bytes. The same input gives the same bytes (no dates in the files).
"""

import io

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

RUN_KINDS = ("spectrum", "r2", "z", "positions", "c2", "weights")
SIZE = (7.0, 4.2)        # all figures of a run, in inches; the weights are one row of five
WIDE = (15.0, 3.2)
KINDS = RUN_KINDS + ("geometry", "comparison")
FORMATS = {"png": "image/png", "pdf": "application/pdf", "csv": "text/csv"}
COLOURS = ["#1f1f1f", "#2b6ca3", "#c97a12", "#2e8b57", "#b3261e", "#6b4fa0", "#8c6d31", "#3a9aa8",
           "#c2478f"]


def render(figure, table, fmt):
    """Bytes of a figure in a format of FORMATS."""
    try:
        if fmt == "csv":
            return table.to_csv(index=False).encode()
        buffer = io.BytesIO()
        if fmt == "png":
            figure.savefig(buffer, format="png", dpi=130, metadata={"Software": None})
        elif fmt == "pdf":
            figure.savefig(buffer, format="pdf", metadata={"CreationDate": None, "Producer": None,
                                                           "Creator": None})
        else:
            raise ValueError(f"unknown format {fmt!r} (known: {sorted(FORMATS)})")
        return buffer.getvalue()
    finally:
        plt.close(figure)


def _label(k):
    return "all" if k == 0 else f"{k} site{'s' if k > 1 else ''}"


def _shown_bins(*spectra):
    """Number of deposit bins to draw: up to the last filled one, without the open last bin."""
    filled = np.zeros(spectra[0].shape[-1], dtype=bool)
    for spectrum in spectra:
        filled |= np.atleast_2d(spectrum).any(axis=0)
    last = int(np.nonzero(filled)[0].max()) + 1 if filled.any() else len(filled)
    return last


def _step(axis, edges, values, errors, **style):
    """A histogram as a step line with error bars at the bin centres."""
    centres = 0.5 * (edges[1:] + edges[:-1])
    line = axis.stairs(values, edges, lw=1.1, **style)
    axis.errorbar(centres, values, yerr=errors, fmt="none", ecolor=line.get_edgecolor(), elinewidth=0.8)


def spectrum(document, arrays):
    """Weighted spectrum of the summed deposit, all events and per number of sites."""
    edges, n = arrays["edges"], float(arrays["primaries"])
    shown = _shown_bins(arrays["spectrum_w"])
    shown = min(shown, len(edges) - 2)   # the open last bin has no width
    edges = edges[:shown + 1]
    width = np.diff(edges)
    figure, axis = plt.subplots(figsize=SIZE)
    table = pd.DataFrame({"edep_low_keV": edges[:-1], "edep_high_keV": edges[1:]})
    for c, k in enumerate(arrays["classes"]):
        values = arrays["spectrum_w"][c, :shown] / n / width
        errors = np.sqrt(arrays["spectrum_w2"][c, :shown]) / n / width
        _step(axis, edges, values, errors, color=COLOURS[c % len(COLOURS)], label=_label(int(k)))
        table[_label(int(k))], table[_label(int(k)) + " error"] = values, errors
    axis.set_yscale("log")
    axis.set_xlim(edges[0], edges[-1])
    axis.set_xlabel("summed deposit in the fiducial volume (keV)")
    axis.set_ylabel("events per primary per keV")
    axis.set_title(_title(document), fontsize=9)
    axis.legend(fontsize=8)
    figure.tight_layout()
    return figure, table


def positions(document, arrays):
    """r^2-z map of the first site."""
    r2, z = arrays["r2_edges"], arrays["z_edges"]
    values = arrays["positions"] / float(arrays["primaries"])
    figure, axis = plt.subplots(figsize=SIZE)
    positive = values[values > 0]
    if len(positive):
        norm = matplotlib.colors.LogNorm(vmin=positive.min(), vmax=positive.max())
        image = axis.pcolormesh(r2, z, np.where(values > 0, values, np.nan).T, norm=norm, cmap="viridis")
        figure.colorbar(image, ax=axis, label="events per primary per bin")
    axis.set_xlabel("r$^2$ of the first site (cm$^2$)")
    axis.set_ylabel("z of the first site (cm)")
    axis.set_title(_title(document), fontsize=9)
    figure.tight_layout()
    i, j = np.meshgrid(np.arange(len(r2) - 1), np.arange(len(z) - 1), indexing="ij")
    table = pd.DataFrame({"r2_low_cm2": r2[:-1][i.ravel()], "r2_high_cm2": r2[1:][i.ravel()],
                          "z_low_cm": z[:-1][j.ravel()], "z_high_cm": z[1:][j.ravel()],
                          "events_per_primary": values.ravel()})
    return figure, table


def _projection(document, arrays, along):
    """Distribution of r^2 or z of the first site: the r^2-z map summed over the other axis."""
    r2, z = arrays["r2_edges"], arrays["z_edges"]
    values = arrays["positions"] / float(arrays["primaries"])
    if along == "r2":
        edges, values, name, unit = r2, values.sum(axis=1), "r$^2$", "cm$^2$"
        columns = ("r2_low_cm2", "r2_high_cm2")
    else:
        edges, values, name, unit = z, values.sum(axis=0), "z", "cm"
        columns = ("z_low_cm", "z_high_cm")
    density = values / np.diff(edges)
    figure, axis = plt.subplots(figsize=SIZE)
    axis.stairs(density, edges, lw=1.1, color=COLOURS[0])
    axis.set_xlim(edges[0], edges[-1])
    axis.set_ylim(bottom=0)
    axis.set_xlabel(f"{name} of the first site ({unit})")
    axis.set_ylabel(f"events per primary per {unit}")
    axis.set_title(_title(document), fontsize=9)
    figure.tight_layout()
    table = pd.DataFrame({columns[0]: edges[:-1], columns[1]: edges[1:], "events_per_primary": values})
    return figure, table


def r2(document, arrays):
    """Distribution of r^2 of the first site, all events."""
    return _projection(document, arrays, "r2")


def z(document, arrays):
    """Distribution of z of the first site, all events."""
    return _projection(document, arrays, "z")


def weights(document, arrays):
    """Distributions of the event weight and of the factors p1 to p4."""
    names = [str(name) for name in arrays["weight_names"]]
    figure, axes = plt.subplots(1, len(names), figsize=WIDE)
    columns = {}
    for index, (axis, name) in enumerate(zip(axes, names)):
        edges, counts = arrays["weight_edges"][index], arrays["weight_counts"][index]
        axis.stairs(counts, edges, fill=True, color="#2b6ca3")
        axis.set_xlabel(f"log10({name})")
        axis.set_yscale("log")
        columns[f"log10_{name}_low"], columns[f"log10_{name}_high"] = edges[:-1], edges[1:]
        columns[f"{name}_events"] = counts
    axes[0].set_ylabel("events")
    figure.suptitle(_title(document), fontsize=9)
    figure.tight_layout()
    return figure, pd.DataFrame(columns)


def c2(document, arrays):
    """c^2 from the first primaries of the run: must be flat."""
    figure, axis = plt.subplots(figsize=SIZE)
    table = pd.DataFrame({"primaries": arrays["c2_primaries"]})
    for c, k in enumerate(arrays["classes"]):
        axis.plot(arrays["c2_primaries"], arrays["c2"][c], ".-", color=COLOURS[c % len(COLOURS)],
                  label=_label(int(k)))
        table[_label(int(k))] = arrays["c2"][c]
    axis.set_yscale("log")
    axis.set_xlabel("primaries used")
    axis.set_ylabel("c$^2$ = N ($\\sigma$/R)$^2$")
    axis.set_title(_title(document), fontsize=9)
    axis.legend(fontsize=8)
    figure.tight_layout()
    return figure, table


def geometry(form, backend):
    """Cross-section of the geometry, the fiducial volume and the source."""
    figure, axis = plt.subplots(figsize=(4.4, 5.0))
    backend.draw_geometry(form, axis)
    figure.tight_layout()
    table = pd.DataFrame({"setting": list(form), "value": [str(value) for value in form.values()]})
    return figure, table


def comparison(result):
    """Overlaid spectra of runs and their ratio to the first one (output of fmcstore.compare)."""
    edges = np.array([np.inf if e is None else e for e in result["edges"]])
    runs = result["runs"]
    spectra = [np.array(run["values"], dtype=float) for run in runs]
    shown = min(_shown_bins(*spectra), len(edges) - 1 - (0 if np.isfinite(edges[-1]) else 1))
    edges = edges[:shown + 1]
    width = np.diff(edges)
    figure, (top, bottom) = plt.subplots(2, 1, figsize=(8, 6), sharex=True,
                                         gridspec_kw={"height_ratios": [3, 2]})
    table = pd.DataFrame({"edep_low_keV": edges[:-1], "edep_high_keV": edges[1:]})
    base = None
    for index, run in enumerate(runs):
        values = np.array(run["values"], dtype=float)[:shown] / width
        errors = np.array(run["errors"], dtype=float)[:shown] / width
        colour = COLOURS[index % len(COLOURS)]
        name = f"{run['id']} {run['name'] or ''} ({run['mode']})"
        _step(top, edges, values, errors, color=colour, label=name)
        table[run["id"]], table[run["id"] + " error"] = values, errors
        if base is None:
            base = (values, errors)
            continue
        with np.errstate(divide="ignore", invalid="ignore"):
            ratio = values / base[0]
            error = ratio * np.hypot(errors / values, base[1] / base[0])
        centres = 0.5 * (edges[1:] + edges[:-1])
        bottom.errorbar(centres, ratio, yerr=error, fmt=".", ms=4, color=colour, elinewidth=0.8)
        table[run["id"] + " ratio"], table[run["id"] + " ratio error"] = ratio, error
    top.set_yscale("log")
    top.set_ylabel("events per primary per keV")
    sites = "all numbers of sites" if not result["nsites"] else _label(result["nsites"])
    top.set_title(f"{sites}; reference {runs[0]['id']}", fontsize=9)
    top.legend(fontsize=7)
    bottom.axhline(1.0, color="black", lw=1)
    bottom.set_ylim(0.0, 2.0)
    bottom.set_xlim(edges[0], edges[-1])
    bottom.set_ylabel("ratio to reference")
    bottom.set_xlabel("summed deposit in the fiducial volume (keV)")
    figure.tight_layout()
    return figure, table


def _title(document):
    identity = document["identity"]
    return f"{identity['id']}  {identity['name']}".strip()


RUN_FIGURES = {"spectrum": spectrum, "r2": r2, "z": z, "positions": positions, "c2": c2,
               "weights": weights}
