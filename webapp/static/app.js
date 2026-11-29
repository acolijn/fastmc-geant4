// Dashboard of fastmc. Plain JavaScript: filter and sort of the runs table, state of
// running runs, macro of the form of a new run. All data come from the JSON interface.
"use strict";
const UNFINISHED = ["queued", "starting", "running", "merging"];

// ---- Runs: filter, sort, state of unfinished runs
(function () {
  const table = document.getElementById("runs");
  if (!table) return;
  const body = table.tBodies[0];
  const filter = document.getElementById("filter");
  filter.addEventListener("input", function () {
    const words = filter.value.toLowerCase().split(/\s+/).filter(Boolean);
    for (const row of body.rows) {
      const text = row.textContent.toLowerCase();
      row.hidden = !words.every((word) => text.includes(word));
    }
  });
  table.tHead.querySelectorAll("th[data-sort]").forEach(function (head) {
    head.addEventListener("click", function () {
      const column = head.cellIndex;
      const down = !head.classList.contains("down");
      table.tHead.querySelectorAll("th").forEach((other) => other.classList.remove("up", "down"));
      head.classList.add(down ? "down" : "up");
      const numeric = head.dataset.sort === "number";
      const value = function (row) {
        const cell = row.cells[column];
        if (!cell) return numeric ? -Infinity : "";
        if (!numeric) return cell.textContent.trim().toLowerCase();
        return cell.dataset.value === "" || cell.dataset.value === undefined ? -Infinity : Number(cell.dataset.value);
      };
      const rows = Array.from(body.rows);
      rows.sort((a, b) => (value(a) < value(b) ? -1 : value(a) > value(b) ? 1 : 0) * (down ? -1 : 1));
      rows.forEach((row) => body.appendChild(row));
    });
  });
  const unfinished = () => Array.from(body.rows).filter((row) => UNFINISHED.includes(row.dataset.state));
  async function poll() {
    if (!unfinished().length) return;
    try {
      const data = await (await fetch("/api/runs")).json();
      const byId = Object.fromEntries(data.runs.map((run) => [run.id, run]));
      for (const row of unfinished()) {
        const run = byId[row.dataset.id];
        if (!run) continue;
        if (!UNFINISHED.includes(run.state)) { window.location.reload(); return; }
        row.dataset.state = run.state;
        const cell = row.querySelector("td.state");
        cell.className = "state state-" + run.state;
        cell.textContent = run.state + (run.state === "running" ? " " + Math.round(100 * (run.progress || 0)) + " %" : "");
      }
    } catch (error) { /* the server may be restarting: try again */ }
    window.setTimeout(poll, 3000);
  }
  window.setTimeout(poll, 3000);
})();

// ---- Run: progress of an unfinished run
(function () {
  const state = document.getElementById("run-state");
  if (!state || !UNFINISHED.includes(state.dataset.state)) return;
  async function poll() {
    try {
      const data = await (await fetch("/api/run/" + encodeURIComponent(state.dataset.id))).json();
      const execution = data.run.execution;
      if (!UNFINISHED.includes(execution.state)) { window.location.reload(); return; }
      state.textContent = execution.state;
      state.className = "state state-" + execution.state;
      document.getElementById("run-progress").value = execution.progress || 0;
      document.getElementById("run-percent").textContent = Math.round(100 * (execution.progress || 0)) + " %";
    } catch (error) { /* try again */ }
    window.setTimeout(poll, 2000);
  }
  window.setTimeout(poll, 2000);
})();

// ---- New run: the macro and the geometry drawing follow the form
(function () {
  const form = document.getElementById("new-run");
  if (!form) return;
  const macro = document.getElementById("macro");
  const problem = document.getElementById("macro-error");
  const geometry = document.getElementById("geometry");
  let timer = null;
  async function refresh() {
    try {
      const response = await fetch("/api/macro", { method: "POST", body: new FormData(form) });
      const data = await response.json();
      problem.hidden = response.ok;
      if (response.ok) {
        macro.textContent = data.macro;
        const query = new URLSearchParams({ preset: data.form.preset, fv_radius: data.form.fv_radius,
                                            fv_height: data.form.fv_height });
        const source = "/figure/geometry.png?" + query.toString();
        if (!geometry.src.endsWith(source)) geometry.src = source;
      } else {
        problem.textContent = data.error;
      }
    } catch (error) { /* keep the last macro */ }
  }
  form.addEventListener("input", function () {
    window.clearTimeout(timer);
    timer = window.setTimeout(refresh, 400);
  });
  // Fields that do not apply are hidden or shown grey, but always sent.
  const row = (name) => form.elements[name].closest("label");
  const adapt = function () {
    const energy = form.elements.spectrum.value;
    const isotope = energy.startsWith("isotope"), file = energy.startsWith("spectrum from");
    form.elements.energy_MeV.readOnly = energy !== "single energy";
    row("energy_MeV").classList.toggle("off", energy !== "single energy");
    row("ion_z").hidden = row("ion_a").hidden = !isotope;
    row("spectrum_file").hidden = !file;
    row("particle").classList.toggle("off", isotope);
    for (const name of ["window_min", "window_max"]) {
      form.elements[name].readOnly = !form.elements.window.checked;
      row(name).classList.toggle("off", !form.elements.window.checked);
    }
    document.getElementById("neutrons").hidden = form.elements.particle.value !== "neutron" && !isotope;
    // Settings that do not act in the chosen run mode: grey, value kept and sent.
    const mode = form.elements.mode.value, kernel = mode === "kernel";
    const acts = {
      scattering_function: kernel, doppler: kernel, kernel_rayleigh: kernel, passive_scatters: kernel,
      track_electrons: kernel, electron_threshold_keV: kernel, window_margin_keV: kernel,
      neutron_min_energy_keV: kernel, neutron_secondaries: kernel,
      neutron_force_elastic: kernel, follow_out: kernel, companions: kernel, companion_window_ms: kernel,
      cluster_sites: kernel, rayleigh: mode !== "analog-neutron",
      veto_threshold_keV: kernel || mode === "analog-deposits",
      veto_thresholds: kernel || mode === "analog-deposits",
    };
    for (const [name, on] of Object.entries(acts)) row(name).classList.toggle("off", !on);
    document.getElementById("nscatter").classList.toggle("off", !kernel);
    document.getElementById("mode-note").textContent = kernel ? "" :
      "Grey settings do not act in the run mode " + mode + ".";
  };
  form.addEventListener("input", adapt);
  // Another geometry: the fiducial volume that belongs to it is filled in (it can be changed after).
  form.elements.preset.addEventListener("change", function () {
    const fiducial = JSON.parse(form.elements.preset.dataset.fiducial || "{}")[form.elements.preset.value];
    if (fiducial) { form.elements.fv_radius.value = fiducial[0]; form.elements.fv_height.value = fiducial[1]; }
  });
  adapt();
})();

// ---- Forms that ask before they act
document.querySelectorAll("form[data-confirm]").forEach(function (form) {
  form.addEventListener("submit", function (event) {
    if (!window.confirm(form.dataset.confirm)) event.preventDefault();
  });
});
document.querySelectorAll("button[data-confirm]").forEach(function (button) {
  button.addEventListener("click", function (event) {
    if (!window.confirm(button.dataset.confirm)) event.preventDefault();
  });
});
// New run: another store has its own software and choices.
(function () {
  const store = document.getElementById("store");
  if (store) store.addEventListener("change", function () {
    // The form is sent as it is, marked as "no run": what was filled in stays.
    const form = document.getElementById("new-run");
    const mark = document.createElement("input");
    mark.type = "hidden"; mark.name = "reload"; mark.value = "1";
    form.appendChild(mark);
    form.noValidate = true;
    form.submit();
  });
})();

// ---- Run: tabs of the figures (results, cross-sections of Geant4) and materials shown
(function () {
  const tabs = document.getElementById("tabs");
  if (!tabs) return;
  const sections = document.querySelectorAll("section[data-tab]");
  const show = function (name) {
    tabs.querySelectorAll("button").forEach((button) => button.classList.toggle("on", button.dataset.tab === name));
    sections.forEach((section) => { section.hidden = section.dataset.tab !== name; });
  };
  tabs.querySelectorAll("button").forEach(function (button) {
    button.addEventListener("click", function () {
      show(button.dataset.tab);
      history.replaceState(null, "", "#" + button.dataset.tab);
    });
  });
  const named = window.location.hash.slice(1);
  if (Array.from(sections).some((section) => section.dataset.tab === named)) {
    show(named);
    window.addEventListener("load", () => tabs.scrollIntoView());
  }
  document.querySelectorAll("input[data-material]").forEach(function (box) {
    const figure = document.querySelector('figure[data-material="' + box.dataset.material + '"]');
    const adapt = () => { figure.hidden = !box.checked; };
    box.addEventListener("change", adapt);
    adapt();
  });
})();

// ---- Compare: chooser of the runs (filter, chosen runs only, a click on a row ticks it)
(function () {
  const table = document.getElementById("chooser");
  if (!table) return;
  const filter = document.getElementById("chooser-filter");
  const only = document.getElementById("chooser-chosen");
  const count = document.getElementById("chooser-count");
  const rows = Array.from(table.tBodies[0].rows);
  const chosen = (row) => row.querySelector("input[type=radio]").checked || row.querySelector("input[type=checkbox]").checked;
  const adapt = function () {
    const words = filter.value.toLowerCase().split(/\s+/).filter(Boolean);
    let picked = 0;
    for (const row of rows) {
      const text = row.textContent.toLowerCase();
      const radio = row.querySelector("input[type=radio]"), box = row.querySelector("input[type=checkbox]");
      box.disabled = radio.checked;          // the reference is not compared with itself
      if (radio.checked) box.checked = false;
      row.classList.toggle("chosen", chosen(row));
      picked += chosen(row) ? 1 : 0;
      row.hidden = !(chosen(row) || (!only.checked && words.every((word) => text.includes(word))));
    }
    count.textContent = picked + " of " + rows.length + " runs chosen";
  };
  filter.addEventListener("input", adapt);
  only.addEventListener("change", adapt);
  table.addEventListener("change", adapt);
  table.addEventListener("click", function (event) {
    if (event.target.tagName === "INPUT") return;
    const row = event.target.closest("tbody tr");
    if (!row) return;
    const box = row.querySelector("input[type=checkbox]");
    if (!box.disabled) { box.checked = !box.checked; adapt(); }
  });
  adapt();
})();
