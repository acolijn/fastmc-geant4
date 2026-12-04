"""Dashboard of fastmc: pages Runs, New run, Run, Compare, Setup.

Start with webapp/start_dashboard.sh (port and token). The pages hold no logic about runs:
every number, figure and file comes from the command-line program `fmc`, called through
the store clients of stores.py. What a page shows is what `fmc` gives.

Every request needs the token: once as ?token=... (then kept in a cookie), or in the header
X-Token. The server listens on 127.0.0.1 only.
"""

import hmac
import os
from pathlib import Path

from flask import (Flask, Response, abort, jsonify, make_response, redirect, render_template,
                   request, send_from_directory, url_for)

import stores
from stores import StoreError

COOKIE = "fastmc_token"
UNFINISHED = ("queued", "starting", "running", "merging")
BIN_WIDTHS = (1, 2, 5, 10, 20, 50, 100)   # keV, bins of drawn spectra (as fmcstore.BIN_WIDTHS)
DEFAULT_BIN = 10
MIME = {"png": "image/png", "pdf": "application/pdf", "csv": "text/csv"}
# Tabs of the Run page with the cross-sections of Geant4 stored with the run:
# key of results.physics, figure kind of fmc, title of the tab.
# Selections on the number of sites offered on the Compare page (0: all; -k: 1 to k sites together).
SITES = [0, 1, 2, -2, 3, -3, 4]
PHYSICS_TABS = [("gamma", "attenuation", "Gamma attenuation"),
                ("neutron", "cross_sections", "Neutron cross-sections")]
RUN_FIGURES = [("geometry", "Geometry, fiducial volume and source"),
               ("spectrum", "Spectrum of the summed deposit"),
               ("c2", "c² against the number of primaries (must be flat)"),
               ("r2", "r² of the first site"), ("z", "z of the first site"),
               ("positions", "Position of the first site: r² against z"),
               ("weights", "Weights: event weight and the factors p1 to p4")]
SETTING_GROUPS = [
    ("Geometry and source", ["preset", "target", "source", "particle", "spectrum", "energy_MeV", "ion_z", "ion_a",
                             "spectrum_file"]),
    ("Physics", ["mode", "em", "rayleigh", "hp_doppler"]),
    ("Fiducial volume", ["fv_radius", "fv_height"]),
    ("Selection", ["window", "window_min", "window_max", "nscatter"]),
    ("Kernel", ["scattering_function", "doppler", "kernel_rayleigh", "kernel_rayleigh_cut", "passive_scatters", "track_electrons",
                "electron_threshold_keV", "window_margin_keV", "roulette", "roulette_threshold",
                "roulette_survival"]),
    ("Neutrons", ["neutron_min_energy_keV", "neutron_secondaries", "neutron_force_elastic"]),
    ("Event as a whole", ["follow_out", "companions", "companion_window_ms", "veto_threshold_keV",
                          "veto_thresholds", "cluster_sites"]),
    ("Run", ["n", "threads", "seed"]),
]
LABELS = dict(
    preset="Geometry", target="Target liquid", source="Source position", particle="Particle", spectrum="Energy",
    energy_MeV="Energy (MeV)", mode="Run mode", em="Geant4 electromagnetic physics",
    rayleigh="Rayleigh scattering in Geant4",
    hp_doppler="Doppler broadening of the Geant4 neutron cross-sections (ParticleHP)",
    fv_radius="Radius (cm)", fv_height="Height (cm)",
    window="Recoil window on the summed deposit", window_min="E min (keV)", window_max="E max (keV)",
    nscatter="Numbers of interactions in the fiducial volume",
    scattering_function="Scattering function S(x)", doppler="Shell binding and Doppler broadening",
    kernel_rayleigh="Rayleigh scattering on the photon path of the kernel",
    kernel_rayleigh_cut="Rayleigh: optical depth after which no more scatters are drawn (0 = no cut)",
    passive_scatters="Include particles scattered in passive materials (edge effects)",
    track_electrons="Electrons above the threshold followed by Geant4",
    electron_threshold_keV="Electron threshold (keV)",
    window_margin_keV="Margin above E max accepted by the kernel (keV)",
    roulette="Russian roulette on kernel calls that can only give small weights",
    roulette_threshold="Roulette: largest possible event weight below which it is played",
    roulette_survival="Roulette: probability q to keep such a call (weight 1/q)",
    ion_z="Isotope: Z", ion_a="Isotope: A", spectrum_file="Spectrum file (energy in MeV, intensity)",
    neutron_min_energy_keV="No kernel call for neutrons below (keV)",
    neutron_secondaries="Gammas and other particles of forced neutron interactions followed by Geant4",
    neutron_force_elastic="Forced neutron interactions elastic, with weight",
    follow_out="Particle after the last site followed by Geant4",
    companions="Other particles of the event veto the event or add sites (auto: on for neutron sources)",
    companion_window_ms="Time window for companions and followed particles (ms)",
    veto_threshold_keV="Veto threshold outside the fiducial volume (keV)",
    veto_thresholds="Veto threshold per volume (volume=keV, ...)",
    cluster_sites="Kernel sites clustered like plain Geant4 deposits",
    n="Primaries", threads="Threads", seed="Random seed")


def fmcstore_label(k):
    """Text of a selection on the number of sites; the classes are those of the summary of fmc:
    k sites, or 1 to -k sites together."""
    if k < 0:
        return "1 or 2 sites" if k == -2 else f"1 to {-k} sites"
    return f"{k} site{'s' if k > 1 else ''}"


def create_app(token=None):
    app = Flask(__name__)
    app.config["TOKEN"] = token if token is not None else os.environ.get("FASTMC_TOKEN", "")
    # A number that is not there (None, or a key that an older run document does not have): a dash.
    def number(text):
        return lambda value, digits=3: text(value, digits) if isinstance(value, (int, float)) else "–"
    app.jinja_env.filters["sci"] = number(lambda value, digits: f"{value:.{digits}e}")
    app.jinja_env.filters["fix"] = lambda value, digits=1: number(lambda v, d: f"{v:,.{d}f}")(value, digits)
    app.jinja_env.filters["sites"] = lambda key: ("all events" if key in ("all", 0, None) else
                                                 fmcstore_label(int(key)))
    app.jinja_env.filters["size"] = lambda value: (f"{value / 1e6:.2f} MB" if value >= 1e5
                                                   else f"{value / 1e3:.1f} kB")

    def token_ok(value):
        return bool(value) and hmac.compare_digest(str(value), app.config["TOKEN"])

    @app.before_request
    def check_token():
        if not app.config["TOKEN"]:
            abort(make_response("no token set: start the dashboard with webapp/start_dashboard.sh", 403))
        if token_ok(request.args.get("token")) and request.method == "GET" and request.endpoint:
            # Keep the token in a cookie and take it out of the address.
            arguments = {key: value for key, value in request.args.items() if key != "token"}
            response = redirect(url_for(request.endpoint, **request.view_args, **arguments))
            response.set_cookie(COOKIE, app.config["TOKEN"], httponly=True, samesite="Strict")
            return response
        if not (token_ok(request.cookies.get(COOKIE)) or token_ok(request.headers.get("X-Token"))
                or token_ok(request.args.get("token"))):
            abort(make_response("token missing or wrong: open the address that start_dashboard.sh printed", 403))
        return None

    @app.errorhandler(StoreError)
    def store_error(error):
        if request.path.startswith(("/api/", "/figure/", "/file/")):
            return jsonify(error=str(error)), 400
        return render_template("error.html", message=str(error)), 400

    # ------------------------------------------------------------------ helpers
    def client_of(run_id):
        store, number = stores.split(run_id)
        clients, _ = stores.clients()
        if store not in clients:
            raise StoreError(f"unknown store {store!r}")
        return clients[store], number

    def all_runs():
        """Rows of all stores, newest first, and the stores that gave an error."""
        clients, _ = stores.clients()
        rows, errors = [], {}
        for name, client in clients.items():
            try:
                rows += client.list()
            except StoreError as error:
                # A store that does not answer: its runs as last seen, marked.
                errors[name] = str(error)
                rows += client.last_known()
        rows.sort(key=lambda row: (row.get("date") or "", row["id"]), reverse=True)
        return rows, errors

    def run_data(run_id):
        """Run document and, for a finished run, its summary: the content of the Run page."""
        client, number = client_of(run_id)
        document = client.status(number)
        summary = client.summary(number) if document["results"] else None
        return dict(run=document, summary=summary)

    def selection():
        """Selection of a comparison from the request: number of sites, deposit range."""
        def number(name, kind):
            text = request.args.get(name, "").strip()
            try:
                return kind(text) if text else None
            except ValueError:
                raise StoreError(f"{name}: {text!r} is not a number") from None
        return dict(nsites=number("nsites", int) or None, low=number("low", float),
                    high=number("high", float), bin=bin_width())

    def most_sites():
        """Largest number of sites in the spectrum of a run, from the request: '<=K' for fmc;
        None (all events, every number of sites) unless chosen."""
        text = request.args.get("most", "").strip()
        if not text:
            return None
        if not text.isdigit() or int(text) < 1:
            raise StoreError(f"most: {text!r} is not a number of sites")
        return f"<={int(text)}"

    def bin_width():
        """Bin width in keV of drawn spectra, from the request; 10 keV unless chosen."""
        text = request.args.get("bin", "").strip()
        if not text:
            return DEFAULT_BIN
        if text == "0":
            return None   # the standard deposit bins of the summary file
        if not text.isdigit() or int(text) not in BIN_WIDTHS:
            raise StoreError(f"bin width {text!r}: one of {', '.join(map(str, BIN_WIDTHS))} keV")
        return int(text)

    def compared_runs():
        runs = request.args.getlist("run") or [r for r in request.args.get("runs", "").split(",") if r]
        # The chooser of the Compare page sends the reference on its own; it comes first.
        reference = [request.args["reference"]] if request.args.get("reference") else []
        return list(dict.fromkeys(reference + runs))

    def summary_folders(runs):
        """The client of the first run, and a folder with the summary of every run."""
        first, _ = client_of(runs[0])
        folders = []
        for run_id in runs:
            client, number = client_of(run_id)
            folders.append(client.summary_folder(number))
        return first, folders

    def comparison(runs, chosen):
        """Output of `fmc compare` for runs of any stores, from their summary files."""
        first, folders = summary_folders(runs)
        return first.compare(folders, **chosen)

    def form_of(data, defaults):
        """Settings of the form of a new run from a submitted form."""
        form = {}
        for key, default in defaults.items():
            if key == "source":
                continue
            if isinstance(default, bool):
                form[key] = key in data
            elif isinstance(default, list):
                form[key] = data.getlist(key)
            else:
                form[key] = data.get(key, default)
        return form

    # ------------------------------------------------------------------ pages
    @app.route("/")
    def runs_page():
        rows, errors = all_runs()
        return render_template("runs.html", rows=rows, errors=errors, page="runs")

    @app.route("/new", methods=["GET", "POST"])
    def new_page():
        clients, default = stores.clients()
        store = request.values.get("store", default)
        if store not in clients:
            raise StoreError(f"unknown store {store!r}")
        choices = clients[store].choices()
        form, error, copied = dict(choices["defaults"]), None, request.args.get("copy")
        identity, jobs = dict(name="", comment="", tags=""), 1
        if copied:
            client, number = client_of(copied)
            document = client.status(number)
            form.update({key: value for key, value in document["settings"]["form"].items() if key in form})
            identity = dict(name=document["identity"]["name"], comment="",
                            tags=", ".join(document["identity"].get("tags", [])))
            jobs = len(document["execution"]["jobs"])
        if request.method == "POST":
            form = form_of(request.form, choices["defaults"])
            identity = {key: request.form.get(key, "").strip() for key in identity}
            try:
                jobs = int(request.form.get("jobs", "1") or 1)
                # Another store chosen: the same form again with the choices of that store; no run.
                if not request.form.get("reload"):
                    document = clients[store].submit(form, jobs=jobs, **identity)
                    return redirect(url_for("run_page", run_id=document["identity"]["id"]))
            except ValueError:
                error = "the number of jobs must be a whole number"
            except StoreError as problem:
                error = str(problem)
        try:
            software = clients[store].version_problem()
        except StoreError as problem:
            software = dict(warning=None, refuse=str(problem))
        try:
            macro = clients[store].macro(form)["macro"]
        except StoreError as problem:
            macro, error = "", error or str(problem)
        return render_template("new.html", page="new", choices=choices, form=form, identity=identity,
                               macro=macro, error=error, copied=copied, store=store, labels=LABELS,
                               jobs=jobs, software=software, where=clients[store].where,
                               stores={name: client.spec for name, client in clients.items()}), (400 if error else 200)

    def unit():
        """Unit of the cross-section figures: cm (1/cm) or g (cm2/g)."""
        return "g" if request.args.get("unit") == "g" else "cm"

    @app.route("/run/<run_id>")
    def run_page(run_id):
        data = run_data(run_id)
        client, _ = client_of(run_id)
        return render_template("run.html", page="runs", run=data["run"], summary=data["summary"],
                               figures=RUN_FIGURES, groups=SETTING_GROUPS, labels=LABELS,
                               unfinished=UNFINISHED, remote=client.spec["kind"] == "ssh",
                               fetched=request.args.get("fetched"), problem=request.args.get("problem"),
                               widths=BIN_WIDTHS, bin=bin_width(), physics=PHYSICS_TABS, unit=unit(),
                               most=request.args.get("most", "").strip())

    @app.route("/run/<run_id>/delete", methods=["POST"])
    def delete_run(run_id):
        client, number = client_of(run_id)
        client.delete(number)
        return redirect(url_for("runs_page"))

    @app.route("/runs/delete", methods=["POST"])
    def delete_runs():
        """Delete the selected runs of the Runs page; per store all or none."""
        chosen = {}
        for run_id in request.form.getlist("run"):
            client, number = client_of(run_id)
            chosen.setdefault(client.name, (client, []))[1].append(number)
        for client, numbers in chosen.values():
            client.delete(*numbers)
        return redirect(url_for("runs_page"))

    @app.route("/run/<run_id>/<action>", methods=["POST"])
    def run_action(run_id, action):
        """Stop, resubmit, edit (name, comment, tags) or fetch a run."""
        client, number = client_of(run_id)
        extra = {}
        if action == "stop":
            client.stop(number)
        elif action == "resubmit":
            client.resubmit(number)
        elif action == "edit":
            client.edit(number, request.form.get("name", "").strip(), request.form.get("comment", "").strip(),
                        request.form.get("tags", "").strip())
        elif action == "fetch":
            result = client.fetch(number)
            if result["ok"]:
                extra["fetched"] = f"{result['files']} files, {result['bytes'] / 1e6:.1f} MB in {result['folder']}; checksums equal"
            else:
                extra["problem"] = f"files that differ after the copy: {', '.join(result['different'])}"
        else:
            abort(404)
        return redirect(url_for("run_page", run_id=run_id, **extra))

    @app.route("/compare")
    def compare_page():
        rows, errors = all_runs()
        finished = [row for row in rows if row["state"] in ("done", "incomplete") and row.get("rate") is not None]
        runs, chosen, result = compared_runs(), selection(), None
        if len(runs) >= 2:
            result = comparison(runs, chosen)
        return render_template("compare.html", page="compare", finished=finished, runs=runs,
                               chosen=chosen, result=result, errors=errors, widths=BIN_WIDTHS,
                               sites=SITES)

    @app.route("/setup", methods=["GET", "POST"])
    def setup_page():
        message = None
        if request.method == "POST":
            entries = {}
            for index in range(int(request.form.get("count", 0))):
                name = request.form.get(f"name_{index}", "").strip()
                if not name:
                    continue   # an empty name removes the store
                spec = dict(kind=request.form.get(f"kind_{index}", "local"),
                            runs=request.form.get(f"runs_{index}", "").strip(),
                            software=request.form.get(f"software_{index}", "").strip(),
                            env=request.form.get(f"env_{index}", "").strip())
                if spec["kind"] == "ssh":
                    spec["host"] = request.form.get(f"host_{index}", "").strip()
                if request.form.get(f"run_{index}"):
                    spec["run"] = request.form[f"run_{index}"]
                entries[name] = spec
            try:
                stores.save_settings(dict(default=request.form.get("default", ""), stores=entries))
                return redirect(url_for("setup_page", check=1))
            except StoreError as problem:
                message = str(problem)
        settings, from_file = stores.load_settings()
        checks, updates = {}, {}
        if request.args.get("check"):
            try:
                local = stores.here().version()
            except StoreError:
                local = {}
            for name, client in stores.clients()[0].items():
                try:
                    checks[name] = client.check()
                    checks[name]["same_version"] = checks[name]["version"].get("git_hash") == local.get("git_hash")
                    if client.spec["kind"] == "ssh":
                        updates[name] = client.update()
                except StoreError as problem:
                    checks[name] = dict(ok=False, problems=[str(problem)])
        return render_template("setup.html", page="setup", settings=settings, from_file=from_file,
                               path=stores.settings_path(), checks=checks, message=message,
                               updates=updates, kinds=stores.KINDS), (400 if message else 200)

    @app.route("/setup/update/<store>", methods=["POST"])
    def update_store(store):
        """Start the update of the software of a store on another machine (git pull, build)."""
        clients, _ = stores.clients()
        if store not in clients or clients[store].spec["kind"] != "ssh":
            raise StoreError(f"store {store!r}: only the software of a store on another machine is updated here")
        clients[store].update(start=True, tests=bool(request.form.get("tests")))
        return redirect(url_for("setup_page", check=1))

    # ------------------------------------------------------------------ documentation
    @app.route("/docs/", defaults=dict(name=""))
    @app.route("/docs/<path:name>")
    def documentation(name):
        """The documentation of fastmc: the web site built by MkDocs from docs/ (folder site/).
        start_dashboard.sh builds it when a page of docs/ is newer."""
        site = Path(__file__).resolve().parents[1] / "site"
        if not (site / "index.html").exists():
            raise StoreError("the documentation is not built: run `mkdocs build` in the folder of fastmc "
                             "(start_dashboard.sh does it at the start)")
        if name == "" or name.endswith("/") or (site / name).is_dir():
            if name and not name.endswith("/"):
                return redirect(url_for("documentation", name=name + "/"))
            name += "index.html"
        return send_from_directory(site, name)

    # ------------------------------------------------------------------ JSON
    @app.route("/api/runs")
    def api_runs():
        rows, errors = all_runs()
        return jsonify(runs=rows, errors=errors)

    @app.route("/api/run/<run_id>")
    def api_run(run_id):
        return jsonify(run_data(run_id))

    @app.route("/api/compare")
    def api_compare():
        runs = compared_runs()
        if len(runs) < 2:
            raise StoreError("a comparison needs at least two runs")
        return jsonify(comparison(runs, selection()))

    @app.route("/api/macro", methods=["POST"])
    def api_macro():
        clients, default = stores.clients()
        client = clients.get(request.form.get("store", default))
        if client is None:
            raise StoreError("unknown store")
        return jsonify(client.macro(form_of(request.form, client.choices()["defaults"])))

    # ------------------------------------------------------------------ figures and files
    def send(data, fmt, name):
        response = Response(data, mimetype=MIME[fmt])
        if fmt != "png":
            response.headers["Content-Disposition"] = f'attachment; filename="{name}.{fmt}"'
        return response

    @app.route("/figure/<run_id>/<kind>.<fmt>")
    def run_figure(run_id, kind, fmt):
        if fmt not in MIME:
            abort(404)
        client, number = client_of(run_id)
        options = dict(bin=bin_width(), nsites=most_sites()) if kind == "spectrum" else {}
        if kind in ("attenuation", "cross_sections"):
            options = dict(material=request.args.get("material"), unit=unit())
        return send(client.figure(kind, [number], fmt, **options), fmt, f"{kind}-{run_id.replace(':', '-')}")

    @app.route("/figure/comparison.<fmt>", defaults=dict(kind="comparison"))
    @app.route("/figure/<any(comparison_r2, comparison_z, comparison_map):kind>.<fmt>")
    def comparison_figure(kind, fmt):
        if fmt not in MIME:
            abort(404)
        runs = compared_runs()
        if len(runs) < 2:
            raise StoreError("a comparison needs at least two runs")
        first, folders = summary_folders(runs)
        chosen = selection()
        if kind != "comparison":   # positions: the number of sites is the only selection
            chosen = dict(nsites=chosen["nsites"])
        return send(first.figure(kind, folders, fmt, **chosen), fmt, kind)

    @app.route("/figure/geometry.png")
    def geometry_figure():
        clients, default = stores.clients()
        form = {key: request.args[key] for key in ("preset", "fv_radius", "fv_height") if key in request.args}
        return send(stores.here().figure("geometry", form=form), "png", "geometry")

    @app.route("/file/<run_id>/<path:name>")
    def run_file(run_id, name):
        client, number = client_of(run_id)
        response = Response(client.cat(number, name), mimetype="application/octet-stream")
        response.headers["Content-Disposition"] = f'attachment; filename="{Path(name).name}"'
        return response

    return app


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--port", type=int, default=8050)
    arguments = parser.parse_args()
    create_app().run(host="127.0.0.1", port=arguments.port, threaded=True)
