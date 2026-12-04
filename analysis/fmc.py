"""Analysis of fastmc event files: rates, errors, acceleration factor.

    import fmc
    run = fmc.load(["kernel_1.csv", "kernel_2.csv"])
    result = fmc.score(run, run.select(nsites=1, edep=(0, 250)))
    print(result["rate"], result["error"], result["c2"])

Definitions (implementation plan, section 1e). For N primaries and score
x_i = summed weight of the selected events of primary i (0 if none):

    rate R = mean(x),  error^2 = (mean(x^2) - R^2) / N
    c^2 = N (error / R)^2 = mean(x^2) / R^2 - 1      (relative error = c / sqrt(N))
    plain Monte Carlo: c^2 = (1 - R) / R
    acceleration factor alpha = c^2(plain) / c^2(accelerated)
"""

import json
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd


@dataclass
class Run:
    events: pd.DataFrame  # one row per weighted event
    primaries: int
    meta: list

    def select(self, nsites=None, edep=None, extra=None):
        """Mask of events: number of sites (int or list), summed deposit window in keV."""
        mask = np.ones(len(self.events), dtype=bool)
        if nsites is not None:
            mask &= np.isin(self.events.nsites.values, np.atleast_1d(nsites))
        if edep is not None:
            mask &= (self.events.edep.values >= edep[0]) & (self.events.edep.values < edep[1])
        if extra is not None:
            mask &= np.asarray(extra)
        return mask


def read_tables(path, with_path=True):
    """The tables of one file as data frames: events, sites, path, and the run information.

    Formats: .h5 / .hdf5 (HDF5), .root (ROOT), other (CSV with <file>.meta.json).
    The CSV format has events and sites merged in one table and no path table;
    for it, events and path are returned as None and sites is that merged table.
    with_path=False: the path table is not read and returned as None (it has one row per
    step of every followed particle and can be a hundred times larger than the others).
    """
    path = Path(path)
    suffix = path.suffix.lower()
    if suffix in (".h5", ".hdf5"):
        import h5py

        def table(group):
            columns = {}
            for name, dataset in group.items():
                values = dataset[()]
                if "names" in dataset.attrs:
                    names = np.array(_text(dataset.attrs["names"]).split("\n"))
                    values = names[values] if len(values) else values.astype(str)
                columns[name] = values
            return pd.DataFrame(columns)

        with h5py.File(path, "r") as handle:
            meta = {key: (_text(value) if isinstance(value, (bytes, np.bytes_)) else float(value))
                    for key, value in handle.attrs.items()}
            meta["settings"] = {"/" + key.replace(".", "/"): _text(value)
                                for key, value in handle["settings"].attrs.items()}
            tables = [table(handle[name]) if name != "path" or with_path else None
                      for name in ("events", "sites", "path")]
        meta["primaries"] = int(meta["primaries"])
        return (*tables, meta)
    if suffix == ".root":
        import uproot

        with uproot.open(path) as handle:
            tables = []
            for name in ("events", "sites", "path"):
                if name == "path" and not with_path:
                    tables.append(None)
                    continue
                arrays = handle[name].arrays(library="np")
                tables.append(pd.DataFrame({
                    column: (values.astype(str) if values.dtype == object else values)
                    for column, values in arrays.items()}))
            meta = {"mode": handle["mode"].member("fTitle"),
                    "primaries": int(handle["primaries"].member("fVal")),
                    "kernel_calls": float(handle["kernel_calls"].member("fVal")),
                    "weighted_events": float(handle["weighted_events"].member("fVal")),
                    "wall_seconds": float(handle["wall_seconds"].member("fVal")),
                    **{name: float(handle[name].member("fVal")) for name in ("incomplete_rays", "roulette_skipped")
                       if name in handle},
                    "settings": {"/" + key.split(";")[0].replace(".", "/"): value.member("fTitle")
                                 for key, value in handle["settings"].items()}}
        return (*tables, meta)
    with open(str(path) + ".meta.json") as handle:
        meta = json.load(handle)
    return None, pd.read_csv(path), None, meta


def _text(value):
    return value.decode() if isinstance(value, (bytes, np.bytes_)) else str(value)


def read_physics(path):
    """The cross-sections of Geant4 stored with a run, or None for a file without them.

    Returns {"gamma": table, "neutron": table}; a table is
    {"energy": array in MeV, "materials": {name: {"density": g/cm3, "curves": {process: array in 1/cm}}}}.
    These are the values Geant4 uses in the tracking, at the grid energies.
    """
    path = Path(path)
    suffix = path.suffix.lower()
    result = {}
    if suffix in (".h5", ".hdf5"):
        import h5py

        with h5py.File(path, "r") as handle:
            if "physics" not in handle:
                return None
            for particle, group in handle["physics"].items():
                table = {"energy": group["energy"][()], "materials": {}}
                for name, entry in group.items():
                    if name == "energy":
                        continue
                    table["materials"][name] = {
                        "density": float(entry.attrs["density"]),
                        "curves": {process: data[()] for process, data in entry.items()}}
                result[particle] = table
        return result
    if suffix == ".root":
        import uproot

        with uproot.open(path) as handle:
            if "physics" not in handle:
                return None
            rows = pd.DataFrame(handle["physics"].arrays(library="np"))
        rows = rows.rename(columns={"density": "density_g_cm3", "energy": "energy_MeV",
                                    "value": "value_per_cm"})
    else:
        physics = Path(str(path) + ".physics.csv")
        if not physics.exists():
            return None
        rows = pd.read_csv(physics)
    for particle, part in rows.groupby("particle", sort=False):
        table = {"energy": None, "materials": {}}
        for material, block in part.groupby("material", sort=False):
            curves = {process: curve.value_per_cm.values
                      for process, curve in block.groupby("process", sort=False)}
            table["energy"] = block[block.process == block.process.iloc[0]].energy_MeV.values
            table["materials"][material] = {"density": float(block.density_g_cm3.iloc[0]),
                                            "curves": curves}
        result[str(particle)] = table
    return result


def _rows(path):
    """One row per site with the event columns repeated (the layout of the CSV format)."""
    events, sites, _, meta = read_tables(path, with_path=False)
    if events is None:
        return sites, meta
    merged = sites.merge(events, on="event", how="left", sort=False)
    rows = pd.DataFrame({
        "event": merged.primary.values, "nscatter": merged.nscatter.values,
        "site": merged.site.values, "weight": merged.weight.values,
        "p1": merged.p1.values, "p2": merged.p2.values, "p3": merged.p3.values,
        "p4": merged.p4.values, "pm": merged.pm.values if "pm" in merged.columns else 1.0,
        "p_roulette": merged.p_roulette.values if "p_roulette" in merged.columns else 1.0,
        "e0_keV": merged.e0.values, "x0_mm": merged.x0.values,
        "y0_mm": merged.y0.values, "z0_mm": merged.z0.values, "x_mm": merged.x.values,
        "y_mm": merged.y.values, "z_mm": merged.z.values, "edep_keV": merged.edep.values,
        "process": merged.process.values, "npassive": merged.npassive.values,
        "tracked": merged.tracked.values, "edep_kernel_keV": merged.edep_kernel.values,
        "index": merged.event.values,
        "nrayleigh": merged.nrayleigh.values if "nrayleigh" in merged.columns else 0,
        "edep_nr_keV": merged.edep_nr.values if "edep_nr" in merged.columns else 0.0,
        "particle": merged.particle.values if "particle" in merged.columns else "gamma"})
    return rows, meta


def load(paths, columns=None):
    """Read one or more event files of the same settings (HDF5, ROOT or CSV)."""
    if isinstance(paths, (str, Path)):
        paths = [paths]
    frames, metas, primaries = [], [], 0
    for index, path in enumerate(paths):
        path = Path(path)
        rows, meta = _rows(path)
        # Files written before these columns existed.
        for column, default in (("npassive", 0), ("tracked", 0), ("edep_kernel_keV", np.nan), ("pm", 1.0),
                                ("nrayleigh", 0), ("edep_nr_keV", 0.0), ("particle", "gamma"),
                                ("p_roulette", 1.0)):
            if column not in rows.columns:
                rows[column] = default
        # One weighted event = one value of index. Files without this column
        # have at most one event per primary and number of interactions.
        if "index" not in rows.columns:
            rows["index"] = rows.groupby(["nscatter", "event"], sort=False).ngroup()
        rows["r2"] = (rows.x_mm**2 + rows.y_mm**2) / 100.0  # cm2
        rows["z"] = rows.z_mm / 10.0  # cm
        group = rows.groupby("index", sort=False)
        events = group.agg(nscatter=("nscatter", "first"), event=("event", "first"),
                           weight=("weight", "first"), p1=("p1", "first"), p2=("p2", "first"),
                           p3=("p3", "first"), p4=("p4", "first"), pm=("pm", "first"),
                           p_roulette=("p_roulette", "first"), edep=("edep_keV", "sum"),
                           nsites=("site", "size"), r2=("r2", "first"), z=("z", "first"),
                           r2_last=("r2", "last"), z_last=("z", "last"),
                           last=("process", "last"),
                           npassive=("npassive", "first"), tracked=("tracked", "first"),
                           edep_kernel=("edep_kernel_keV", "first"),
                           nrayleigh=("nrayleigh", "first"),
                           edep_nr=("edep_nr_keV", "sum"),
                           particle=("particle", "first")).reset_index()
        # Sites with a nuclear recoil, and sites with other (electronic) energy above 1 eV.
        rows["_z_abs"] = rows.z.abs()
        rows["_nr"] = rows.edep_nr_keV > 0
        rows["_er"] = (rows.edep_keV - rows.edep_nr_keV) > 1e-3
        counts = rows.groupby("index", sort=False).agg(nsites_nr=("_nr", "sum"),
                                                       nsites_er=("_er", "sum"),
                                                       r2_max=("r2", "max"),
                                                       z_abs_max=("_z_abs", "max")).reset_index()
        events = events.merge(counts, on="index", how="left", sort=False)
        # Unique primary index over all files.
        events["primary"] = events.event.astype(np.int64) + index * (1 << 40)
        frames.append(events)
        metas.append(meta)
        primaries += meta["primaries"]
    return Run(pd.concat(frames, ignore_index=True), primaries, metas)


def inside_cylinder(run, radius, height, z0=0.0):
    """Mask of the events with all sites inside a cylinder around the z axis (cm).

    For an analysis volume smaller than the volume the kernel sampled in
    (/fastmc/fv/...). Events with a site outside are dropped; this is unbiased.
    For a centred cylinder (z0 = 0); other shapes: select on the sites table.
    """
    if z0 != 0.0:
        raise ValueError("inside_cylinder is for a centred cylinder; select on the sites table")
    return ((run.events.r2_max.values <= radius**2)
            & (run.events.z_abs_max.values <= 0.5 * height))


def score(run, mask=None):
    """Rate per primary of the selected events, with error and diagnostics."""
    events = run.events if mask is None else run.events[mask]
    n = run.primaries
    x = events.groupby("primary", sort=False).weight.sum().values  # scores of primaries with events
    result = {"primaries": n, "events": len(events), "primaries_with_event": len(x)}
    if len(x) == 0:
        result.update(rate=0.0, error=0.0, c2=np.inf, c2_error=np.inf, vov=np.inf,
                      weight_efficiency=0.0, largest_share=0.0)
        return result
    s1, s2 = x.sum(), (x**2).sum()
    rate = s1 / n
    variance = (s2 / n - rate**2) / n
    c2 = n * variance / rate**2
    # Variance of the variance, zeros included.
    d = x - rate
    m2 = (d**2).sum() + (n - len(x)) * rate**2
    m4 = (d**4).sum() + (n - len(x)) * rate**4
    vov = m4 / m2**2 - 1.0 / n
    w = events.weight.values
    result.update(rate=rate, error=np.sqrt(variance), c2=c2, c2_error=c2 * np.sqrt(max(vov, 0.0)),
                  vov=vov, fraction=len(x) / n,
                  weight_efficiency=w.sum() ** 2 / (len(w) * (w**2).sum()),
                  largest_share=x.max() / s1)
    return result


def c2_plain(rate):
    """c^2 of plain Monte Carlo for a rate per primary."""
    return (1.0 - rate) / rate


def alpha(accelerated, plain_rate=None):
    """Acceleration factor and its error. plain_rate: rate of the same selection in plain
    Monte Carlo; default: the rate of the accelerated run itself."""
    rate = accelerated["rate"] if plain_rate is None else plain_rate
    value = c2_plain(rate) / accelerated["c2"]
    return value, value * np.sqrt(max(accelerated["vov"], 0.0))


def cumulative_c2(run, mask=None, points=10):
    """c^2 from the first k primaries, for k up to all: must be flat."""
    events = run.events if mask is None else run.events[mask]
    scores = events.groupby("primary", sort=True).weight.sum()
    order = np.argsort(scores.index.values)
    ids, x = scores.index.values[order], scores.values[order]
    # Primaries are numbered per file; take equal shares of every file.
    file_index, number = ids >> 40, ids & ((1 << 40) - 1)
    counts = [m["primaries"] for m in run.meta]
    result = []
    for k in range(1, points + 1):
        keep = np.zeros(len(x), dtype=bool)
        n = 0
        for f, count in enumerate(counts):
            limit = count * k // points
            keep |= (file_index == f) & (number < limit)
            n += limit
        s1, s2 = x[keep].sum(), (x[keep] ** 2).sum()
        result.append((n, n * s2 / s1**2 - 1.0 if s1 > 0 else np.inf))
    return result


def histogram(run, column, edges, mask=None):
    """Weighted histogram per primary: values and errors."""
    events = run.events if mask is None else run.events[mask]
    sums, _ = np.histogram(events[column], bins=edges, weights=events.weight)
    squares, _ = np.histogram(events[column], bins=edges, weights=events.weight**2)
    return sums / run.primaries, np.sqrt(squares) / run.primaries


def compare(a, b):
    """Difference of two rates in units of the combined error."""
    error = np.hypot(a["error"], b["error"])
    return (a["rate"] - b["rate"]) / error if error > 0 else 0.0
