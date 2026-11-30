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
COMPARISONS = ("comparison", "comparison_r2", "comparison_z", "comparison_map")
PHYSICS = {"attenuation": "gamma", "cross_sections": "neutron"}   # figure kind -> particle
UNITS = {"cm": "1/cm", "g": "cm2/g"}
KINDS = RUN_KINDS + tuple(PHYSICS) + ("geometry",) + COMPARISONS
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


def _log_scale(positive):
    """Colour scale of a map: six decades below the largest bin. A few kernel events with a
    very small weight would otherwise take the whole scale; bins below it get the lowest colour."""
    top = float(positive.max())
    return matplotlib.colors.LogNorm(vmin=max(float(positive.min()), top * 1e-6), vmax=top, clip=True)


def _label(k):
    import fmcstore

    return fmcstore.sites_label(k)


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


def spectrum(document, arrays, width=None, nsites=None):
    """Weighted spectrum of the summed deposit, all events and per number of sites.
    width: bin width in keV, from the 1 keV histogram of the summary file; without it, or for
    a summary file without that histogram, the standard deposit bins.
    nsites: -k (or k) for at most k sites: the events with 1 to k sites together (the sum of
    the classes 1..k; every event has one number of sites) and the classes 1..k on their own."""
    import fmcstore

    n = float(arrays["primaries"])
    classes = [int(k) for k in arrays["classes"]]
    most = abs(int(nsites)) if nsites else None
    if most is not None:
        stored = [k for k in classes if k > 0]
        if most < 1 or not stored or most > max(stored):
            raise fmcstore.FmcError(f"at most {most} sites: the summary holds the numbers of sites "
                                    f"{', '.join(map(str, stored)) or 'none'}")
    fine = [fmcstore.rebinned(arrays, c, width) for c in range(len(arrays["classes"]))] if width else [None]
    if fine[0] is not None:
        edges = fine[0][0]
        sums, squares = np.array([f[1] for f in fine]), np.array([f[2] for f in fine])
        shown = _shown_bins(sums)
    else:
        edges, sums, squares = arrays["edges"], arrays["spectrum_w"], arrays["spectrum_w2"]
        shown = min(_shown_bins(sums), len(edges) - 2)   # the open last bin has no width
    edges = edges[:shown + 1]
    width = np.diff(edges)
    figure, axis = plt.subplots(figsize=SIZE)
    table = pd.DataFrame({"edep_low_keV": edges[:-1], "edep_high_keV": edges[1:]})
    if most is None:   # curves: (colour index, label, sums, squares)
        drawn = [(c, _label(k), sums[c], squares[c]) for c, k in enumerate(classes) if k >= 0]
    else:
        chosen = [c for c, k in enumerate(classes) if 0 < k <= most]
        drawn = [(0, _label(-most) if most > 1 else _label(1), sums[chosen].sum(axis=0), squares[chosen].sum(axis=0))]
        if most > 1:
            drawn += [(c, _label(classes[c]), sums[c], squares[c]) for c in chosen]
    for colour, label, total, square in drawn:   # combined classes of the summary are not drawn
        values = total[:shown] / n / width
        errors = np.sqrt(square[:shown]) / n / width
        _step(axis, edges, values, errors, color=COLOURS[colour % len(COLOURS)], label=label)
        table[label], table[label + " error"] = values, errors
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
        image = axis.pcolormesh(r2, z, np.where(values > 0, values, np.nan).T, norm=_log_scale(positive),
                                cmap="viridis")
        figure.colorbar(image, ax=axis, label="events per primary per bin", extend="min")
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
        if int(k) < 0:   # combined selections: not drawn
            continue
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


def geometry(form, backend, size=(4.4, 5.0)):
    """Cross-section of the geometry, the fiducial volume and the source."""
    figure, axis = plt.subplots(figsize=size)
    backend.draw_geometry(form, axis)
    figure.tight_layout()
    table = pd.DataFrame({"setting": list(form), "value": [str(value) for value in form.values()]})
    return figure, table


REFERENCE = "#1f1f1f"   # the reference run of a comparison: points with error bars
GREY = "#9aa3ad"


def _points(axis, edges, values, errors, label=None):
    """The reference run: a point with error bar per bin."""
    centres = 0.5 * (edges[1:] + edges[:-1])
    filled = values > 0
    axis.errorbar(centres[filled], values[filled], yerr=errors[filled], fmt="o", ms=3.2, color=REFERENCE,
                  elinewidth=0.9, capsize=0, label=label, zorder=5)


def _band(axis, edges, values, low, high, colour, label=None):
    """Another run: the histogram as a step line, its uncertainty as a light band."""
    axis.stairs(values, edges, lw=1.4, color=colour, label=label, zorder=3, baseline=None)
    axis.fill_between(edges, np.append(low, low[-1]), np.append(high, high[-1]), step="post",
                      color=colour, alpha=0.22, linewidth=0, zorder=2)


def _ratio_panel(axis, edges, base, others):
    """Ratio to the reference: per run a step line with the band of its own error; the
    error of the reference is the grey band around 1. others: (values, errors, colour)."""
    with np.errstate(divide="ignore", invalid="ignore"):
        relative = np.where(base[0] > 0, base[1] / base[0], np.nan)
        axis.fill_between(edges, np.append(1 - relative, (1 - relative)[-1]),
                          np.append(1 + relative, (1 + relative)[-1]), step="post", color=GREY, alpha=0.35,
                          linewidth=0, zorder=1, label="error of the reference")
        spread = [0.1]
        for values, errors, colour in others:
            ratio = np.where(base[0] > 0, values / base[0], np.nan)
            error = np.where(base[0] > 0, errors / base[0], np.nan)
            _band(axis, edges, ratio, ratio - error, ratio + error, colour)
            good = np.isfinite(ratio) & (ratio > 0)
            if good.any():
                spread.append(float(np.percentile(np.abs(ratio[good] - 1) + error[good], 85)))
    axis.axhline(1.0, color=REFERENCE, lw=0.9, zorder=4)
    limit = float(np.clip(1.25 * max(spread), 0.15, 1.0))
    axis.set_ylim(1 - limit, 1 + limit)
    axis.set_ylabel("ratio to reference")
    axis.legend(fontsize=7, frameon=False, loc="upper right")


def _legend(axis):
    """Legend with the reference first."""
    handles, labels = axis.get_legend_handles_labels()
    order = sorted(range(len(labels)), key=lambda i: not labels[i].endswith(", reference"))
    axis.legend([handles[i] for i in order], [labels[i] for i in order], fontsize=7.5, frameon=False)


def _tidy(*axes):
    for axis in axes:
        axis.grid(True, which="major", color="#e3e7ec", lw=0.6, zorder=0)
        axis.set_axisbelow(True)
        for side in ("top", "right"):
            axis.spines[side].set_visible(False)
        axis.tick_params(labelsize=8.5)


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
    base, others = None, []
    for index, run in enumerate(runs):
        values = np.array(run["values"], dtype=float)[:shown] / width
        errors = np.array(run["errors"], dtype=float)[:shown] / width
        colour = COLOURS[index % len(COLOURS)]
        name = f"{run['id']} {run['name'] or ''} ({run['mode']})"
        table[run["id"]], table[run["id"] + " error"] = values, errors
        if base is None:
            base = (values, errors)
            _points(top, edges, values, errors, label=name + ", reference")
            continue
        # On the logarithmic axis the band ends at a tenth of the value where the error is larger.
        _band(top, edges, values, np.maximum(values - errors, 0.1 * values), values + errors, colour, label=name)
        others.append((values, errors, colour))
        with np.errstate(divide="ignore", invalid="ignore"):
            ratio = values / base[0]
            error = ratio * np.hypot(errors / values, base[1] / base[0])
        table[run["id"] + " ratio"], table[run["id"] + " ratio error"] = ratio, error
    top.set_yscale("log")
    top.set_ylabel("events per primary per keV")
    sites = "all numbers of sites" if not result["nsites"] else _label(result["nsites"])
    top.set_title(f"Summed deposit, {sites}", fontsize=9.5, loc="left")
    _legend(top)
    _ratio_panel(bottom, edges, base, others)
    bottom.set_xlim(edges[0], edges[-1])
    bottom.set_xlabel("summed deposit in the fiducial volume (keV)")
    _tidy(top, bottom)
    figure.align_ylabels((top, bottom))
    figure.tight_layout()
    return figure, table


def _positions(arrays, nsites):
    """r^2-z map of one selection per primary, and its squared-weight sums (None: not in
    the summary file). A run without events of that selection gives zeros."""
    n = float(arrays["primaries"])
    classes = [int(k) for k in arrays["classes"]]
    if "positions_c" not in arrays:
        if nsites:
            return None, None
        return arrays["positions"] / n, None
    if (nsites or 0) not in classes:
        return np.zeros(arrays["positions"].shape), np.zeros(arrays["positions"].shape)
    c = classes.index(nsites or 0)
    return arrays["positions_c"][c] / n, arrays["positions_c2"][c] / n**2


def _run_name(document):
    mode = (document.get("results") or {}).get("mode") or document["settings"]["form"].get("mode")
    return f"{document['identity']['id']} {document['identity']['name'] or ''} ({mode})"


def compare_projection(runs, nsites, along):
    """r^2 or z of the first site, runs overlaid, and the ratio to the first run where the
    bins are the same. runs: list of (document, arrays) of summary files."""
    axis_index, name, unit = (0, "r$^2$", "cm$^2$") if along == "r2" else (1, "z", "cm")
    figure, (top, bottom) = plt.subplots(2, 1, figsize=(SIZE[0], 6), sharex=True,
                                         gridspec_kw={"height_ratios": [3, 2]})
    columns, base, others, skipped = {}, None, [], []
    for index, (document, arrays) in enumerate(runs):
        values, squares = _positions(arrays, nsites)
        if values is None:
            skipped.append(document["identity"]["id"])
            continue
        edges = arrays["r2_edges" if along == "r2" else "z_edges"]
        width = np.diff(edges)
        density = values.sum(axis=1 - axis_index) / width
        errors = np.sqrt(squares.sum(axis=1 - axis_index)) / width if squares is not None else np.zeros(len(width))
        colour = COLOURS[index % len(COLOURS)]
        key = document["identity"]["id"]
        columns[f"{key} low"], columns[f"{key} high"] = edges[:-1], edges[1:]
        columns[key], columns[f"{key} error"] = density, errors
        if base is None:
            base = (edges, density, errors)
            _points(top, edges, density, errors, label=_run_name(document) + ", reference")
            continue
        _band(top, edges, density, density - errors, density + errors, colour, label=_run_name(document))
        if len(edges) == len(base[0]) and np.allclose(edges, base[0]):
            others.append((density, errors, colour))
            with np.errstate(divide="ignore", invalid="ignore"):
                ratio = density / base[1]
                error = ratio * np.hypot(errors / density, base[2] / base[1])
            columns[f"{key} ratio"], columns[f"{key} ratio error"] = ratio, error
    top.set_ylim(bottom=0)
    top.set_ylabel(f"events per primary per {unit}")
    sites = "all numbers of sites" if not nsites else _label(nsites)
    note = f"; not in the summary of {', '.join(skipped)}" if skipped else ""
    top.set_title(f"{name} of the first site, {sites}{note}", fontsize=9.5, loc="left")
    _legend(top)
    if base is not None:
        _ratio_panel(bottom, base[0], base[1:], others)
        bottom.set_xlim(base[0][0], base[0][-1])
    bottom.set_xlabel(f"{name} of the first site ({unit})")
    _tidy(top, bottom)
    figure.align_ylabels((top, bottom))
    figure.tight_layout()
    return figure, pd.DataFrame({key: pd.Series(value) for key, value in columns.items()})


def compare_map(runs, nsites):
    """r^2-z map of the first site, one panel per run, one colour scale. Every event counts
    with its weight: the weight of the kernel event, 1 for an event of plain Geant4."""
    maps = [(document, arrays, _positions(arrays, nsites)[0]) for document, arrays in runs]
    count = len(maps)
    columns = min(count, 3)
    rows = -(-count // columns)
    figure, axes = plt.subplots(rows, columns, figsize=(SIZE[0] * columns * 0.62 + 0.9, 3.9 * rows),
                                squeeze=False, constrained_layout=True)
    positive = np.concatenate([values[values > 0] for _, _, values in maps if values is not None] or [np.array([])])
    norm = _log_scale(positive) if len(positive) else None
    image, frames = None, []
    for axis, (document, arrays, values) in zip(axes.ravel(), maps):
        axis.set_title(_run_name(document), fontsize=8)
        axis.set_xlabel("r$^2$ of the first site (cm$^2$)")
        axis.set_ylabel("z of the first site (cm)")
        r2, z = arrays["r2_edges"], arrays["z_edges"]
        axis.set_xlim(r2[0], r2[-1])
        axis.set_ylim(z[0], z[-1])
        if values is None:
            axis.text(0.5, 0.5, "not in the summary file\n(fmc summarise)", ha="center", va="center",
                      transform=axis.transAxes, fontsize=8)
            continue
        if norm is not None:
            image = axis.pcolormesh(r2, z, np.where(values > 0, values, np.nan).T, norm=norm, cmap="viridis")
        i, j = np.meshgrid(np.arange(len(r2) - 1), np.arange(len(z) - 1), indexing="ij")
        frames.append(pd.DataFrame({"run": document["identity"]["id"], "r2_low_cm2": r2[:-1][i.ravel()],
                                    "r2_high_cm2": r2[1:][i.ravel()], "z_low_cm": z[:-1][j.ravel()],
                                    "z_high_cm": z[1:][j.ravel()], "events_per_primary": values.ravel()}))
    for axis in axes.ravel()[count:]:
        axis.set_visible(False)
    if image is not None:
        figure.colorbar(image, ax=axes, label="events per primary per bin", shrink=0.9, extend="min")
    sites = "all numbers of sites" if not nsites else _label(nsites)
    figure.suptitle(f"first site, {sites}; weight of the kernel event, 1 for plain Geant4", fontsize=9)
    return figure, pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()


PROCESS_NAMES = {"phot": "photoelectric (phot)", "compt": "Compton (compt)", "conv": "pair production (conv)",
                 "Rayl": "Rayleigh (Rayl)", "hadElastic": "elastic (hadElastic)",
                 "neutronInelastic": "inelastic (neutronInelastic)", "nCapture": "capture (nCapture)",
                 "nFission": "fission (nFission)"}


def physics(document, arrays, particle, material=None, unit="cm"):
    """Cross-sections of Geant4 for one material of the run: one curve per process and their
    sum, against energy. The values are those stored with the run (group physics of the event
    file), at the grid energies; nothing is computed here but the sum and, for unit "g",
    the division by the density."""
    import fmcstore

    if unit not in UNITS:
        raise fmcstore.FmcError(f"unknown unit {unit!r} (known: {', '.join(UNITS)})")
    table = fmcstore.physics_table(arrays, particle)
    if table is None:
        raise fmcstore.FmcError(f"run {document['identity']['id']}: cross-sections of Geant4 are not stored "
                                f"for this run")
    material = material or next(iter(table["materials"]))
    if material not in table["materials"]:
        raise fmcstore.FmcError(f"run {document['identity']['id']} has no material {material!r} "
                                f"(known: {', '.join(table['materials'])})")
    entry = table["materials"][material]
    scale = 1.0 / entry["density"] if unit == "g" else 1.0
    energy = table["energy"]
    frame = pd.DataFrame({"energy_MeV": energy})
    total = np.zeros(len(energy))
    figure, axis = plt.subplots(figsize=SIZE)
    for index, (process, values) in enumerate(entry["curves"].items()):
        values = values * scale
        total += values
        frame[process] = values
        axis.plot(energy, np.where(values > 0, values, np.nan), lw=1.1,
                  color=COLOURS[(index + 1) % len(COLOURS)], label=PROCESS_NAMES.get(process, process))
    frame["total"] = total
    axis.plot(energy, np.where(total > 0, total, np.nan), lw=1.6, color=COLOURS[0], label="total (sum)")
    form = document["settings"]["form"]
    if form.get("particle") == particle and form.get("spectrum", "single energy") == "single energy":
        source = float(form["energy_MeV"])
        axis.axvline(source, color="#888888", lw=0.9, ls="--", label=f"source, {source:g} MeV")
    axis.set_xscale("log")
    axis.set_yscale("log")
    axis.set_xlim(energy[0], energy[-1])
    top = float(total.max())
    axis.set_ylim(top * 1e-7, top * 3)
    axis.set_xlabel(f"{particle} energy (MeV)")
    quantity = "attenuation coefficient" if particle == "gamma" else "macroscopic cross-section"
    axis.set_ylabel(f"{quantity} ({'cm$^2$/g' if unit == 'g' else '1/cm'})")
    # The electromagnetic physics is a setting of the run; the hadron physics is fixed in the application.
    physics_list = f", electromagnetic physics {form['em']}" if particle == "gamma" and form.get("em") else ""
    axis.set_title(f"{_title(document)}:  {material}, {entry['density']:.4g} g/cm$^3${physics_list}", fontsize=9)
    axis.grid(True, which="major", color="#dddddd", lw=0.5)
    axis.legend(fontsize=8)
    figure.tight_layout()
    return figure, frame


def _title(document):
    identity = document["identity"]
    return f"{identity['id']}  {identity['name']}".strip()


RUN_FIGURES = {"spectrum": spectrum, "r2": r2, "z": z, "positions": positions, "c2": c2,
               "weights": weights}
