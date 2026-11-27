"""Web application of fastmc: steer runs and look at the results.

Start with:   streamlit run webapp/app.py
"""

import io
import json
import time

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import streamlit as st

import backend

st.set_page_config(page_title="fastmc", layout="wide")
PAGES = ["Setup", "Runs", "Run detail", "Compare"]
page = st.sidebar.radio("Page", PAGES, key="page")
st.sidebar.caption(f"Application: {backend.executable()}")
st.sidebar.caption(f"Runs: {backend.runs_directory()}")


def show(figure, name, table=None):
    """A plot, with download of the figure as PDF and of its numbers as CSV."""
    st.pyplot(figure)
    columns = st.columns(6)
    buffer = io.BytesIO()
    figure.savefig(buffer, format="pdf")
    columns[0].download_button("PDF", buffer.getvalue(), f"{name}.pdf", key=f"pdf-{name}")
    if table is not None:
        columns[1].download_button("CSV", table.to_csv(index=False), f"{name}.csv", key=f"csv-{name}")
    plt.close(figure)


def label_of(run):
    config = run["config"]
    energy = config["spectrum"] if config["spectrum"] != "single energy" else f"{config['energy_MeV']:g} MeV"
    return f"{run['id']}  {config['name'] or ''}  {config['mode']}, {energy}"


def finished_runs():
    return [run for run in backend.list_runs() if run["status"]["state"] == "done"]


# ---------------------------------------------------------------------------
if page == "Setup":
    st.title("Set up a run")
    default = st.session_state.get("config", backend.DEFAULT_CONFIG)
    left, right = st.columns([3, 2])
    with left:
        config = dict(default)
        config["name"] = st.text_input("Name of the run (free text)", default["name"])
        a, b, c = st.columns(3)
        presets = list(backend.PRESETS)
        config["preset"] = a.selectbox(
            "Geometry", presets, index=presets.index(default.get("preset", "paper")),
            help="paper: bare LXe cylinder R = 65 cm, h = 150 cm, source on its surface. "
                 "shielded: the same with 5 mm PTFE, 2 cm steel and 50 cm water, source in the steel.")
        config["particle"] = b.selectbox("Particle", ["gamma"], help="Neutrons follow in step 7")
        modes = ["kernel", "analog-gamma", "analog-deposits"]
        config["mode"] = c.selectbox(
            "Run mode", modes, index=modes.index(default["mode"]),
            help="kernel: accelerated. analog-gamma: plain Geant4, sites from the gamma interactions. "
                 "analog-deposits: plain Geant4, real deposits clustered.")
        a, b, c = st.columns(3)
        spectra = ["single energy"] + list(backend.SPECTRA)
        config["spectrum"] = a.selectbox("Energy", spectra, index=spectra.index(default["spectrum"]))
        config["energy_MeV"] = b.number_input("Energy (MeV)", 0.05, 10.0, float(default["energy_MeV"]),
                                              disabled=config["spectrum"] != "single energy")
        physics = ["livermore", "option4", "penelope", "standard"]
        config["em"] = c.selectbox("Geant4 electromagnetic physics", physics,
                                   index=physics.index(default["em"]))
        st.subheader("Fiducial volume (cylinder, centred)")
        a, b = st.columns(2)
        config["fv_radius"] = a.number_input("Radius (cm)", 1.0, backend.PAPER["lxe_radius"],
                                             float(default["fv_radius"]))
        config["fv_height"] = b.number_input("Height (cm)", 1.0, backend.PAPER["lxe_height"],
                                             float(default["fv_height"]))
        st.subheader("Selection")
        a, b, c = st.columns(3)
        config["window"] = a.checkbox("Recoil window on the summed deposit", default["window"])
        config["window_min"] = b.number_input("E min (keV)", 0.0, 1e5, float(default["window_min"]),
                                              disabled=not config["window"])
        config["window_max"] = c.number_input("E max (keV)", 0.1, 1e5, float(default["window_max"]),
                                              disabled=not config["window"])
        config["nscatter"] = st.multiselect("Numbers of interactions in the fiducial volume (kernel)",
                                            [1, 2, 3, 4, 5, 6], default["nscatter"])
        a, b = st.columns(2)
        config["doppler"] = a.checkbox("Shell binding and Doppler broadening (kernel)", default["doppler"])
        config["scattering_function"] = b.checkbox("Scattering function S(x) (kernel)",
                                                   default["scattering_function"])
        a, b = st.columns(2)
        config["passive_scatters"] = a.checkbox(
            "Scatters in passive materials (kernel)", default.get("passive_scatters", True),
            help="Off: kernel at the emission point only.")
        config["track_electrons"] = b.checkbox(
            "Electrons above 200 keV followed by Geant4 (kernel)", default.get("track_electrons", False))
        st.subheader("Run")
        a, b, c = st.columns(3)
        config["n"] = a.number_input("Primaries", 1000, 2000000000, int(default["n"]), step=100000)
        config["threads"] = b.number_input("Threads", 1, 64, int(default["threads"]))
        config["seed"] = c.number_input("Random seed", 1, 900000000, int(default["seed"]))
        if st.button("Start run", type="primary", disabled=not config["nscatter"]):
            run_id = backend.new_run(config)
            st.session_state["config"] = config
            st.session_state["selected"] = run_id
            st.success(f"Run {run_id} started. See the page Runs.")
    with right:
        figure, axis = plt.subplots(figsize=(4, 4.6))
        backend.draw_geometry(config, axis)
        st.pyplot(figure)
        plt.close(figure)
        with st.expander("Macro of this run"):
            st.code(backend.fmcrun.macro("events.h5", **backend.settings_of(config))[0])

# ---------------------------------------------------------------------------
elif page == "Runs":
    st.title("Runs")
    runs = backend.list_runs()
    if not runs:
        st.info("No runs yet. Start one on the page Setup.")
    rows = []
    for run in runs:
        config, status = run["config"], run["status"]
        row = dict(run=run["id"], name=config["name"], mode=config["mode"],
                   energy=config["spectrum"] if config["spectrum"] != "single energy" else f"{config['energy_MeV']:g} MeV",
                   primaries=config["n"], state=status["state"])
        if status["state"] == "running":
            row["state"] = f"running {100 * status.get('progress', 0):.0f} %"
        if status["state"] == "done":
            numbers = backend.summary(run["id"])
            row.update({"rate per primary": f"{numbers['rate']:.4e}", "error": f"{numbers['error']:.1e}",
                        "acceleration factor": f"{numbers['alpha']:.0f}",
                        "time (s)": f"{status.get('seconds', 0):.0f}"})
        rows.append(row)
    if rows:
        st.dataframe(pd.DataFrame(rows), width="stretch", hide_index=True)
        a, b, c, d = st.columns(4)
        chosen = a.selectbox("Run", [run["id"] for run in runs])
        if b.button("Open"):
            st.session_state["selected"] = chosen
            st.info("Selected. Go to the page Run detail.")
        if c.button("Use its settings for a new run"):
            st.session_state["config"] = next(r["config"] for r in runs if r["id"] == chosen)
            st.info("Settings copied. Go to the page Setup.")
        if d.button("Delete"):
            backend.delete_run(chosen)
            st.rerun()
        if any(run["status"]["state"] in ("queued", "running") for run in runs):
            time.sleep(2)
            st.rerun()

# ---------------------------------------------------------------------------
elif page == "Run detail":
    st.title("Run detail")
    runs = backend.list_runs()
    if not runs:
        st.info("No runs yet.")
        st.stop()
    ids = [run["id"] for run in runs]
    selected = st.session_state.get("selected", ids[0])
    run_id = st.selectbox("Run", ids, index=ids.index(selected) if selected in ids else 0)
    entry = next(run for run in runs if run["id"] == run_id)
    state = entry["status"]["state"]
    folder = backend.runs_directory() / run_id
    if state != "done":
        st.warning(f"State: {state}")
        if state == "running":
            st.progress(entry["status"].get("progress", 0.0))
            time.sleep(2)
            st.rerun()
        if state == "failed":
            st.code(entry["status"].get("error", ""))
        st.stop()

    run = backend.load(run_id)
    tabs = st.tabs(["Summary", "Spectra", "Positions", "Weights", "Files"])
    with tabs[0]:
        numbers = backend.summary(run_id)
        a, b, c, d = st.columns(4)
        a.metric("Events per primary", f"{numbers['rate']:.4e}", f"± {numbers['error']:.1e}",
                 delta_color="off")
        b.metric("Acceleration factor", f"{numbers['alpha']:.0f}", f"± {numbers['alpha_error']:.0f}",
                 delta_color="off")
        c.metric("Primaries", f"{numbers['primaries']:,}")
        d.metric("Weighted events", f"{numbers['events']:,}")
        rows = []
        for k in numbers["classes"]:
            part = backend.summary(run_id, nsites=k)
            rows.append({"sites": k, "events per primary": f"{part['rate']:.4e}", "error": f"{part['error']:.1e}",
                         "c^2": f"{part['c2']:.1f}", "acceleration factor": f"{part['alpha']:.0f}",
                         "variance of the variance": f"{part['vov']:.1e}",
                         "weight efficiency": f"{part['weight_efficiency']:.3f}",
                         "largest share": f"{part['largest_share']:.1e}"})
        st.subheader("Per number of sites")
        st.dataframe(pd.DataFrame(rows), width="stretch", hide_index=True)
        if numbers["vov"] > 0.1:
            st.warning("Variance of the variance above 0.1: the error is not reliable.")
        st.subheader("Settings")
        st.json(entry["config"], expanded=False)
    with tabs[1]:
        bins = st.slider("Bins", 10, 200, 50)
        edges = backend.default_edges(run, bins)
        centres = 0.5 * (edges[1:] + edges[:-1])
        figure, axis = plt.subplots(figsize=(8, 4))
        table = pd.DataFrame({"edep_keV": centres})
        for k in [None] + numbers["classes"]:
            values, errors = backend.spectrum(run, edges, k)
            name = "all" if k is None else f"{k} site{'s' if k > 1 else ''}"
            axis.errorbar(centres, values, yerr=errors, fmt=".-", ms=3, lw=0.8, label=name)
            table[name], table[name + " error"] = values, errors
        axis.set_yscale("log")
        axis.set_xlabel("summed deposit in the fiducial volume (keV)")
        axis.set_ylabel("events per primary per bin")
        axis.legend()
        show(figure, f"spectrum-{run_id}", table)
    with tabs[2]:
        events = run.events
        figure, axis = plt.subplots(figsize=(7, 4.5))
        image = axis.hist2d(events.r2, events.z, bins=40, weights=events.weight / run.primaries,
                            norm=matplotlib.colors.LogNorm())
        figure.colorbar(image[3], ax=axis, label="events per primary per bin")
        axis.set_xlabel("r$^2$ of the first site (cm$^2$)")
        axis.set_ylabel("z of the first site (cm)")
        show(figure, f"positions-{run_id}", events[["r2", "z", "weight"]])
    with tabs[3]:
        events = run.events
        figure, axes = plt.subplots(1, 5, figsize=(15, 3))
        for axis, column in zip(axes, ["weight", "p1", "p2", "p3", "p4"]):
            values = events[column].values
            values = values[values > 0]
            axis.hist(np.log10(values), bins=60, color="#2b6ca3")
            axis.set_xlabel(f"log10({column})")
            axis.set_yscale("log")
        show(figure, f"weights-{run_id}")
        ordered = np.sort(events.weight.values)[::-1]
        share = np.cumsum(ordered) / ordered.sum()
        st.write(f"Share of the summed weight in the largest 1 % of the events: "
                 f"{share[max(0, len(share) // 100 - 1)]:.3f}; in the largest event: {share[0]:.2e}")
    with tabs[4]:
        for name in ("config.json", "events.mac", "events.log", "events.h5"):
            path = folder / name
            if path.exists():
                st.download_button(f"{name} ({path.stat().st_size / 1e6:.2f} MB)", path.read_bytes(),
                                   name, key=f"file-{name}")
        st.code((folder / "events.mac").read_text())

# ---------------------------------------------------------------------------
elif page == "Compare":
    st.title("Compare runs")
    runs = finished_runs()
    if len(runs) < 2:
        st.info("Two finished runs are needed.")
        st.stop()
    labels = {label_of(run): run["id"] for run in runs}
    chosen = st.multiselect("Runs (the first is the reference)", list(labels), list(labels)[:2])
    if len(chosen) < 2:
        st.stop()
    loaded = {name: backend.load(labels[name]) for name in chosen}
    classes = sorted(set.intersection(*[set(int(k) for k in r.events.nsites.unique()) for r in loaded.values()]))
    choice = st.selectbox("Number of sites", ["all"] + classes)
    nsites = None if choice == "all" else int(choice)
    high = max(float(r.events.edep.max()) for r in loaded.values())
    a, b, c = st.columns(3)
    low_edge = a.number_input("From (keV)", 0.0, 1e5, 0.0)
    high_edge = b.number_input("To (keV)", 0.1, 1e5, round(high + 0.5, 1))
    bins = c.slider("Bins", 5, 100, 25)

    reference = None
    rows = []
    for name, run in loaded.items():
        result = backend.fmc.score(run, run.select(nsites=nsites, edep=(low_edge, high_edge)))
        row = {"run": name, "events per primary": f"{result['rate']:.4e}", "error": f"{result['error']:.1e}",
               "primaries": run.primaries}
        if reference is None:
            reference = result
            row.update({"ratio to reference": "1", "difference / error": ""})
        else:
            ratio = result["rate"] / reference["rate"] if reference["rate"] > 0 else float("nan")
            error = ratio * np.hypot(result["error"] / max(result["rate"], 1e-300),
                                     reference["error"] / max(reference["rate"], 1e-300))
            row.update({"ratio to reference": f"{ratio:.3f} ± {error:.3f}",
                        "difference / error": f"{backend.fmc.compare(result, reference):+.2f}"})
        rows.append(row)
    st.dataframe(pd.DataFrame(rows), width="stretch", hide_index=True)

    edges = np.linspace(low_edge, high_edge, bins + 1)
    centres = 0.5 * (edges[1:] + edges[:-1])
    figure, (top, bottom) = plt.subplots(2, 1, figsize=(8, 6), sharex=True,
                                         gridspec_kw={"height_ratios": [3, 2]})
    table = pd.DataFrame({"edep_keV": centres})
    base = None
    for name, run in loaded.items():
        values, errors = backend.spectrum(run, edges, nsites)
        top.errorbar(centres, values, yerr=errors, fmt=".", ms=4, label=name)
        table[name], table[name + " error"] = values, errors
        if base is None:
            base = (values, errors)
        else:
            with np.errstate(divide="ignore", invalid="ignore"):
                ratio = values / base[0]
                error = ratio * np.hypot(errors / values, base[1] / base[0])
            bottom.errorbar(centres, ratio, yerr=error, fmt=".", ms=4, label=name)
    top.set_yscale("log")
    top.set_ylabel("events per primary per bin")
    top.legend(fontsize=7)
    bottom.axhline(1.0, color="black", lw=1)
    bottom.set_ylim(0.0, 2.0)
    bottom.set_ylabel("ratio to reference")
    bottom.set_xlabel("summed deposit in the fiducial volume (keV)")
    show(figure, "comparison", table)
