"""Tables and figures of the pairs plain Geant4 / kernel of the paper production on STBC.

    python results.py BLOCK        (A, B, C, D, or T for the timing runs)

Writes results-BLOCK.md and a folder figures-BLOCK next to this file. Numbers come from the
summary files through fmcstore.compare (exact errors per selection). For neutrons a second
set is made for the events with nuclear recoils only (particle neutron, no electron-recoil
site): the summary of those events is made here from the event files, job file by job file.
"""
import json
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
SOFTWARE = HERE.parent / "fastmc-geant4"
RUNS = HERE.parent / "runs"
sys.path.insert(0, str(SOFTWARE / "analysis"))
sys.path.insert(0, str(SOFTWARE / "webapp"))
import numpy as np  # noqa: E402

import fmc  # noqa: E402
import fmcfig  # noqa: E402
import fmcstore  # noqa: E402

STATE = json.loads((HERE / "state.json").read_text()) if (HERE / "state.json").exists() else {"submitted": {}}
NUMBER = dict(STATE["submitted"])
NUMBER.update({"A1": "000017", "A3": "000018", "B1": "000019", "C0": "000010", "C0 plain": "000006",
               "T plain": "000009", "T kernel": "000014"})


def number(tag):
    """Run number of a tag such as 'A2' (the names of the feeder start with the tag)."""
    if tag in NUMBER:
        return NUMBER[tag]
    found = [value for name, value in NUMBER.items() if name.split()[0] == tag]
    return found[0] if found else None


# block: list of (title, plain, kernel, options)
PAIRS = {
    "T": [("Timing runs, gammas 1.5 MeV matched physics (test of this script)", "T plain", "T kernel", {})],
    "A": [("A1 / A2: gammas 1.5 MeV, matched physics, bare xenon", "A1", "A2", {}),
          ("A3 / A4: gammas 1.0 MeV, matched physics, bare xenon", "A3", "A4", {})],
    "B": [("B1 / B2: gammas 1.5 MeV, realistic physics", "B1", "B2", {}),
          ("B1 / B3: the same, kernel with Doppler broadening", "B1", "B3", {}),
          ("B1 / B4: the same, kernel with Rayleigh scattering in the kernel", "B1", "B4", {}),
          ("B5 / B6: gammas 1.0 MeV, realistic physics", "B5", "B6", {})],
    "C": [("C0: neutrons 10 MeV, cryostat (plain stbc:000006, deposits 1 to 100 keV on both)", "C0 plain", "C0",
           dict(neutron=True, low=1.0, high=100.0)),
          ("C1 / C2: neutrons 2 MeV, cryostat", "C1", "C2", dict(neutron=True)),
          ("C3 / C4: neutrons 5 MeV, cryostat", "C3", "C4", dict(neutron=True)),
          ("C5 / C6: neutrons 2 MeV, shielded", "C5", "C6", dict(neutron=True)),
          ("C7 / C8: neutrons 2 MeV, bare xenon", "C7", "C8", dict(neutron=True))],
    "D": [("D1 / D2: gammas 1 MeV, shielded", "D1", "D2", {}),
          ("D1 / D3: the same, kernel without passive scatters (method of the first paper)", "D1", "D3", {}),
          ("D4 / D5: gammas 1 MeV, cryostat", "D4", "D5", {}),
          ("D6 / D7: Co-60 in the steel, shielded, window 0 to 500 keV", "D6", "D7", {})],
}
SELECTIONS = [(1, "1 site"), (2, "2 sites"), (3, "3 sites"), (-2, "1 or 2 sites")]


def recoil_only(folder, target):
    """Summary of the neutron events with nuclear recoils only, in a folder of its own."""
    document = json.loads((folder / "run.json").read_text())
    form = document["settings"]["form"]
    total, position = None, None
    for job in document["execution"]["jobs"]:
        if job["state"] != "done":
            continue
        run = fmc.load([folder / job["events"]])
        events = run.events
        run.events = events[(events.particle == "neutron") & (events.nsites_er == 0)].reset_index(drop=True)
        if position is None:
            position = fmcstore.position_edges(run, (float(form["fv_radius"]), float(form["fv_height"])))
        total = fmcstore.combine(total, fmcstore.partial(run, *position))
    results, arrays = fmcstore.finish(total, int(form.get("threads", 1)))
    target.mkdir(parents=True, exist_ok=True)
    document["results"] = dict(document["results"], selections=results["selections"], events=results["events"])
    (target / "run.json").write_text(json.dumps(document))
    np.savez_compressed(target / "summary.npz", **arrays)
    return target


def table(folders, low, high):
    lines = ["| selection | plain Geant4 | kernel | kernel / plain | difference / error | acceleration factor per primary "
             "| per kernel call |", "| --- | --- | --- | --- | --- | --- | --- |"]
    calls = (json.loads((folders[1] / "run.json").read_text())["results"].get("kernel_calls_per_primary") or 0)
    for k, label in SELECTIONS:
        c = fmcstore.compare(folders, nsites=k, low=low, high=high)
        plain, kernel = c["runs"]
        if kernel["ratio"] is None:
            lines.append(f"| {label} | {plain['rate']:.4e} ± {plain['error']:.1e} | {kernel['rate']:.4e} ± "
                         f"{kernel['error']:.1e} | – | – | – | – |")
            continue
        alpha = kernel["alpha"]
        lines.append(
            f"| {label} | {plain['rate']:.4e} ± {plain['error']:.1e} | {kernel['rate']:.4e} ± {kernel['error']:.1e} "
            f"| {kernel['ratio']:.4f} ± {kernel['ratio_error']:.4f} | {kernel['pull']:+.2f} "
            f"| {alpha:,.0f} | {alpha / calls:,.0f} |" if calls else
            f"| {label} | {plain['rate']:.4e} ± {plain['error']:.1e} | {kernel['rate']:.4e} ± {kernel['error']:.1e} "
            f"| {kernel['ratio']:.4f} ± {kernel['ratio_error']:.4f} | {kernel['pull']:+.2f} | {alpha:,.0f} | – |")
    return lines, c


def figures(folders, out, stem, low, high):
    names = []
    loaded = [fmcstore.load_summary(folder) for folder in folders]
    for k in (1, 2):
        c = fmcstore.compare(folders, nsites=k, low=low, high=high, bin=5)
        made = {"deposit": lambda: fmcfig.comparison(c),
                "r2": lambda: fmcfig.compare_projection(loaded, k, "r2"),
                "z": lambda: fmcfig.compare_projection(loaded, k, "z")}
        for kind, make in made.items():
            for fmt in ("png", "csv"):
                name = f"{stem}-{k}site{'s' if k > 1 else ''}-{kind}.{fmt}"
                (out / name).write_bytes(fmcfig.render(*make(), fmt))
            names.append(f"{stem}-{k}site{'s' if k > 1 else ''}-{kind}.png")
    return names


def main():
    block = sys.argv[1]
    out = HERE / f"figures-{block}"
    out.mkdir(exist_ok=True)
    text = [f"# Results of block {block} (STBC), made {__import__('time').strftime('%Y-%m-%d %H:%M')}", "",
            "Rates are events per primary in the window of the run. The plain Geant4 run is the reference. "
            "Errors: exact per selection, from the per-primary sums of the summary files. "
            "Acceleration factor: c² of plain Monte Carlo at the plain rate over c² of the kernel run.", ""]
    for title, plain_tag, kernel_tag, options in PAIRS[block]:
        numbers = [number(plain_tag), number(kernel_tag)]
        text += [f"## {title}", ""]
        if None in numbers:
            text += ["Not submitted yet.", ""]
            continue
        folders = [RUNS / n for n in numbers]
        documents = [json.loads((folder / "run.json").read_text()) for folder in folders]
        states = [d["execution"]["state"] for d in documents]
        if any(state not in ("done", "incomplete") or not d.get("results") for state, d in zip(states, documents)):
            text += [f"Not finished: stbc:{numbers[0]} {states[0]}, stbc:{numbers[1]} {states[1]}.", ""]
            continue
        low, high = options.get("low"), options.get("high")
        text += ["| | plain Geant4 | kernel |", "| --- | --- | --- |",
                 f"| run | stbc:{numbers[0]} {documents[0]['identity']['name']} | stbc:{numbers[1]} {documents[1]['identity']['name']} |",
                 f"| state | {states[0]} | {states[1]} |",
                 "| primaries used | " + " | ".join(f"{d['results']['primaries']:,}" for d in documents) + " |",
                 "| jobs done | " + " | ".join(
                     f"{sum(j['state'] == 'done' for j in d['execution']['jobs'])} of {len(d['execution']['jobs'])}"
                     for d in documents) + " |",
                 "| git hash | " + " | ".join((d["provenance"].get("git_hash") or "")[:7] for d in documents) + " |",
                 "| CPU time per primary (s), event loop | " + " | ".join(
                     f"{d['results']['cpu_per_primary_s']:.3e}" for d in documents) + " |",
                 "| kernel calls per primary | " + " | ".join(
                     f"{d['results'].get('kernel_calls_per_primary') or 0:.2f}" for d in documents) + " |",
                 "| events in the file | " + " | ".join(f"{d['results']['events']:,}" for d in documents) + " |", ""]
        if low is not None or high is not None:
            text += [f"Summed deposit {low} to {high} keV.", ""]
        stem = f"{plain_tag.split()[0]}-{kernel_tag.split()[0]}"
        lines, _ = table(folders, low, high)
        text += ["All events:" if options.get("neutron") else "", *lines, ""]
        names = figures(folders, out, stem, low, high)
        if options.get("neutron"):
            with tempfile.TemporaryDirectory(dir=HERE) as scratch:
                recoil = [recoil_only(folder, Path(scratch) / folder.name) for folder in folders]
                lines, _ = table(recoil, low, high)
                text += ["Neutron events with nuclear recoils only (no electron-recoil site):", *lines, ""]
                names += figures(recoil, out, stem + "-NR", low, high)
        text += [f"Figures (PNG, and CSV of the points) in `figures-{block}/`: " + ", ".join(f"`{n}`" for n in names), ""]
    (HERE / f"results-{block}.md").write_text("\n".join(text) + "\n")
    print("\n".join(text))


if __name__ == "__main__":
    main()
