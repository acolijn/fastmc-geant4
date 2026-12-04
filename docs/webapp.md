# Dashboard and the program `fmc`

A dashboard to start runs of the example application and to look at the
results, on your own computer and on a batch cluster reached over ssh.

- All logic sits in one command-line program, `bin/fmc`. It runs where the
  data are and prints JSON; figures are PNG, PDF or CSV files.
- The dashboard (Flask, HTML templates, a little plain JavaScript) calls
  `fmc` and shows what it gives, nothing else.
- Everything the dashboard does can be done by hand with `fmc`, and a run can
  be repeated by hand with the macro stored in its run document.

## Setup

What the computer of the dashboard needs:

| Needed for | What |
| --- | --- |
| always | a checkout of `fastmc-geant4` and the conda environment `fastmc` (`environment.yml`: Flask, matplotlib and the Python packages of `fmc`) |
| runs on this computer | the example application built with Geant4 ([Installation](installation.md)) |
| a store on a cluster | the installation there, and an ssh login to its login node with a key, without a password (the dashboard never types one) |

Looking at runs and starting runs on a cluster need no local Geant4 build. The
dashboard runs on macOS and Linux; on Windows only inside WSL.

### A. Runs on this computer only

1. Install and build ([Installation](installation.md)).

2. Start the dashboard from the checkout:

    ```bash
    webapp/start_dashboard.sh
    ```

    and open the address it prints (with `?token=...`).

3. Page **New run**: fill in the form and press Run. Without a settings file
    there is one store, `local`, with its run folder in `webapp/runs/`; another
    folder can be set on the page **Setup**.

### B. Add a store on an HTCondor cluster

1. Install on the cluster, in a folder `<base>` of your own
    ([Installation](installation.md#on-an-htcondor-cluster)): a checkout, a conda
    environment and `runs/`. The script ends by printing the settings for step 4.

2. Make sure ssh needs no password. If you have no key yet:

    ```bash
    ssh-keygen -t ed25519
    ssh-copy-id <login node>
    ```

    Then `ssh <login node> true` must return without asking anything. A name from
    `~/.ssh/config` can be used as the login node. If the login needs a second
    factor, open the connection once by hand with `ssh <login node>`; the
    dashboard says so when a call fails.

3. Start the dashboard on your computer (A, step 2).

4. Page **Setup**: add a store of kind `ssh` with the login node, runs
    `<base>/runs` and software `<base>/fastmc-geant4`, and save. Press **Check**:
    the store should show "ok", with the number of runs, the free space, the
    software version there (git hash), no uncommitted changes, and the Geant4
    version.

5. Page **New run**: choose the store and start the run. Its jobs go to HTCondor;
    the run appears in the list of **Runs** with its progress.

All of this is done on the page Setup; there is no file to edit by hand. The page
saves the stores in `~/.config/fastmc/stores.json` on your computer
([Stores and the page Setup](#stores-and-the-page-setup)). To update the software
on the cluster: button on the page Setup, or `install/update.sh` there. Do not
update while jobs of that store are queued or running: they use the build there.

## Start and stop

```bash
conda activate fastmc
webapp/start_dashboard.sh          # port 8050; other port: webapp/start_dashboard.sh 8060
webapp/stop_dashboard.sh           # stops the dashboard on port 8050, so the port is free
```

The link "Documentation" in the dashboard opens these pages. They are the web
site that MkDocs builds from `docs/` (folder `site/`); `start_dashboard.sh`
builds it again when a page of `docs/` is newer.

`stop_dashboard.sh` stops only a process that runs the dashboard; runs that
were started go on. `bin/fmc summarise RUN` makes the summary file of a run again
from its event files.

The script prints the address to open, for example
`http://127.0.0.1:8050/?token=...`. The server listens on this machine only
(127.0.0.1) and every request needs the token; after the first request the
token is kept in a cookie. The token is new at every start, unless the
environment variable `FASTMC_TOKEN` is set.

## Stores and the page Setup

Stores are added, changed and removed on the page **Setup**: kind (`local` or
`ssh`), folder of the runs, folder of the software, conda environment, ssh host
and how jobs run; an empty name removes a store (its runs are not touched). The
page has a **Check** per store: folder exists and is writable, number of runs,
free space, software version, uncommitted changes, `fmc` interface, Geant4.

The page writes the settings file `~/.config/fastmc/stores.json` on the
computer of the dashboard (not in the repository; another file: environment
variable `FASTMC_STORES`). Editing it by hand is not needed; for reference it
looks like this:

```json
{"default": "local",
 "stores": {
   "local": {"kind": "local", "runs": "~/fastmc/runs",
             "software": "~/fastmc-geant4", "env": "fastmc"}}}
```

Without the file there is one store `local` with the run folder `webapp/runs/`
of the repository (environment variable `FASTMC_RUNS` to change it). The
dashboard passes the run folder to `fmc` on every call (`fmc --runs <folder>`).
A second local store (another disk) can be added on the page Setup in the
same way.

### A store on another machine

Added on the page Setup with kind `ssh` (see [Setup](#setup), B); in the
settings file it reads:

```json
"cluster": {"kind": "ssh", "host": "<login node>",
            "runs": "<base>/runs",
            "software": "<base>/fastmc-geant4", "run": "condor"}
```

Installation there: [Installation](installation.md#on-an-htcondor-cluster).

- Every call is `ssh <host> bash -c 'source <software>/setup_fastmc.sh; python <software>/bin/fmc --runs <runs> ...'`.
  The connection is kept open for ten minutes (ssh ControlMaster), so a call
  costs the start of Python there, not a new login.
- **No password is ever typed by the dashboard** (ssh `BatchMode`). If the
  login needs a password or a second factor, the call fails with the message
  to open the connection by hand (`ssh <host>`).
- Event files stay on the other machine. Run document and summary file of a
  finished run are copied once into `~/.cache/fastmc/<store>/<number>/`; the
  figures of the Run page and comparisons are made from these locally.
- "Fetch to this machine" copies the whole run folder with rsync to
  `~/fastmc/fetched/<store>/<number>/` (key `fetch` of the store) and compares
  the SHA-256 of every file with `fmc checksum` on the other side.
- Version check before a run is started: another git hash than here
  gives a warning in the form; uncommitted changes there, another version of
  the `fmc` interface, or no built application there refuse the run.
- "Update the software there" (page Setup) runs `install/update.sh` in the
  checkout there and shows its log.
- If the machine cannot be reached, the dashboard works for the other stores;
  the runs of this store are shown as last seen, in grey.
- Limits (in `<base>/site/site.sh` there): 200 jobs per run by default,
  400 jobs of the user in the queue, 2 GB memory request. `<base>/site/condor.extra`: lines added to every
  job description.

## On another computer

Nothing in the code is tied to one machine: everything that is (folders, ssh
host, how jobs run) sits in `~/.config/fastmc/stores.json`, which is not in the
repository. On a second computer, add the same stores on its page Setup, or
copy that file:

```bash
git clone https://github.com/acolijn/fastmc-geant4.git
cd fastmc-geant4
conda env create -f environment.yml
webapp/start_dashboard.sh
```

- The server listens on 127.0.0.1 only and needs the token: it serves the
  computer it runs on. From another computer, use an ssh tunnel
  (`ssh -L 8050:127.0.0.1:8050 <host>`) and open the printed address.
- Two computers (or two people) that point to the same run folder on a cluster
  share one run list and one numbering. Without `stores.json` a computer has
  only its own store in `webapp/runs/`.

## Pages

| Page | Content |
| --- | --- |
| **Runs** | table of all runs: number, name, date, mode, source, primaries, state or progress, events per primary with error, acceleration factor, CPU time per primary. Filter, sort by a click on a column title, select runs for a comparison. A click on a run opens its page |
| **New run** | one form: name, comment, tags, store; geometry and source; physics; fiducial volume; selection; kernel switches; neutrons; event as a whole; primaries, threads, seed. The macro that will be executed and a drawing of the geometry are shown beside the form and follow the form. "New run with these settings" on a run page fills the form from that run |
| **Run** | summary (events per primary with error, acceleration factor per primary and per kernel call, CPU time per primary, and per number of sites: c², f, weight efficiency, largest-weight share, variance of the variance); figures, all of one size (geometry with fiducial volume and source, spectrum with a choice of bin width and of the largest number of sites (all, or ≤ K: the events with 1 to K sites together and each of 1..K), c² against the number of primaries, r² and z of the first site, r²–z map) and the weight factors (weight, p1 to p4, pm) as one row, each with PDF and CSV; two more tabs with the cross-sections of Geant4 stored with the run (see below); all settings in groups; software version; macro; jobs; files with download. Actions: stop a running run, run failed jobs again, change name, comment and tags, fetch to this machine (runs of a store on another machine), delete |
| **Compare** | a reference run and others, in one selection (number of sites, range of the summed deposit): events per primary, ratio to the reference, difference / error, c², acceleration factor, CPU time per primary; overlaid spectra and their ratio, in bins of one width (1 to 100 keV, chosen on the page); r² and z of the first site overlaid, with ratio; r²–z map of the first site per run, one colour scale. Above the table of the selection: one row per number of sites with the rate of every run, ratio and difference / error to the reference. A warning says when the runs do not hold the same numbers of sites (a kernel run has only the classes asked for, plain Geant4 has all): then the rates of all events together cannot be compared. The selection on the number of sites is a choice: all, 1, 2, 3, 4, or the combined selections "1 or 2 sites" and "1 to 3 sites"; it applies to the table of the selection and to all figures (spectra, r², z, maps), so that a kernel run of classes 1 and 2 and a plain Geant4 run show the same events. The runs are chosen in a table with a filter (reference by a radio button, the others by a tick). In the figures the reference run is drawn as points with error bars, the other runs as histograms with their uncertainty as a light band; in the ratio panel the band of a run is its own error and the grey band around 1 is the error of the reference |
| **Setup** | the stores, with Save and a Check per store; for a store on another machine the software version there against the one here, and a button that updates the software there |

JSON interface: `/api/runs`, `/api/run/<store>:<number>`, `/api/compare?run=...&run=...`.

### Form of a new run: sources, neutrons, event as a whole

Meaning of the settings: [Neutrons](neutrons.md), [Sources](sources.md),
[Companions](companions.md).

| Part of the form | Settings |
| --- | --- |
| Geometry | presets `paper` (source on the surface of the target cylinder), `shielded`, and `cryostat-innervessel`, `cryostat-outervessel`, `cryostat-ptfe`: the preset `cryostat` (active volumes Target and Skin) with the source uniform in that volume; `size-xenonnt`, `size-lz`, `size-xlzd60`, `size-xlzd80`, each with `-innervessel` and `-outervessel`: targets of four sizes with the same layers around them, source uniform in that vessel |
| Target liquid | xenon (default) or argon: `/detector/targetElement`, see [Geometries](geometries.md) |
| Particle | gamma or neutron |
| Physics | mode, electromagnetic physics, Rayleigh scattering, Doppler broadening of the Geant4 neutron cross-sections (neutron runs; off by default since release 1.1.0, see [Neutron physics](physics_neutron.md)) |
| Energy | single energy; built-in gamma lines; isotope (radioactive ion at rest, Z and A; rates are then per decay); spectrum from a file (two columns, energy in MeV and intensity; the path is that on the machine where the run is made) |
| Run mode | also `analog-neutron`: plain Geant4, sites = interactions of the primary neutron |
| Kernel switches | Klein-Nishina × S(x) (on); Doppler broadening of Compton scatters (off); scatters in passive materials (on); electrons followed by Geant4 (off), above a threshold (200 keV), with a window margin (0 keV); Rayleigh scatters in the kernel (off) with an optical-depth cut (50) |
| Neutrons (shown for neutrons and isotopes) | no kernel call below an energy (10 keV); particles of forced interactions followed by Geant4 (on); forced interactions elastic (off) |
| Event as a whole | particle after the last site followed by Geant4: none, neutron (default), all; companions (`auto`: on for neutron primaries; `on`, `off`) and their time window (1 ms); veto threshold outside the fiducial volume, one value and per volume (`Skin=100, Water=200`); kernel sites clustered like plain Geant4 deposits (off) |

Settings that do not act in the chosen run mode are shown grey in the form
(their values are kept): in the plain Geant4 modes all kernel switches, the
neutron settings, follow-out, companions and clustered sites; the veto
thresholds act in `kernel` and `analog-deposits`; Rayleigh scattering in
Geant4 in all modes but `analog-neutron`.

Settings that do not go together are refused with a message: gamma lines for
neutrons, `analog-neutron` without neutrons, `analog-gamma` with neutrons, a
spectrum file that does not exist. A run document of an earlier version has
none of these settings; it gets the default values and gives the same macro.

The numbers of the Run and Compare pages are the same for all runs: events per
primary by number of sites and summed deposit. Selections on the nuclear
recoil (`edep_nr`, single nuclear recoil) are made with `analysis/fmc.py` on
the event file; they are not yet in the summary file.

### Tabs with the cross-sections of Geant4

The figures of the Run page are in three tabs: **Results of the run**, **Gamma
attenuation** and **Neutron cross-sections**. The last two show, per material
of the geometry, the values Geant4 uses in the tracking of that run: one curve
per process (gammas: photoelectric, Compton, pair production, Rayleigh;
neutrons: elastic, inelastic, capture and what else the physics list has) and
their sum, on logarithmic axes. The target liquid (xenon or argon) is always shown first; the
other materials are shown by a tick. The unit is 1/cm or cm²/g (value divided by the density). For
a run with a source of one energy of that particle the source energy is marked.
Each figure has PDF and CSV; the CSV holds the stored values.

The values come from the event file of the run (first job; they are the same
in every job) through the summary file. Nothing is computed by the dashboard
or by the kernel: no XCOM table, no model of fastmc. Lines join the stored
grid energies (862 for gammas from 1 keV to 20 MeV, 1032 for neutrons from
1 meV to 20 MeV), so absorption edges and narrow neutron resonances between
two grid energies are not resolved, and neutron values at low energy carry
small statistical noise from the thermal averaging of Geant4. A run made
before the tables were stored shows "not stored for this run".

The array `pair` makes the error of a rate in any deposit range exact. For a
range of bins B the rate is R = Σ_B w / N and the sum of the squared
per-primary scores is the sum of `pair` over the block B × B, so
σ² = (Σ_B×B pair / N − R²) / N, as in `analysis/fmc.py` (a primary can have
several events in the range; the sum of squared weights alone would miss
that). This is why Compare needs no event files, and runs of different stores
can be compared without copying events. Limits of a deposit range move to the
nearest bin edge.

## The program `fmc`

```
bin/fmc [--runs FOLDER] [--store NAME] [--exe PATH] COMMAND ...
```

| Command | Gives |
| --- | --- |
| `version` | git hash, uncommitted changes yes or no, version of the `fmc` interface, Geant4 version, host, application |
| `check` | state of the store: folder exists and is writable, number of runs, free space, version |
| `choices` | what the form offers, and its default values |
| `macro --config FILE` | the macro of a form, without starting a run |
| `submit --config FILE [--name ..] [--comment ..] [--tags a,b] [--jobs M] [--where local\|condor] [--wait]` | new run; prints its run document. `--wait`: run here and return when finished |
| `status RUN` | the run document with the present state and progress |
| `list` | one row per run |
| `summary RUN [--from-events]` | the numbers of the Run page; `--from-events`: computed again from the event file |
| `compare RUN RUN ... [--nsites K\|<=K] [--low KEV] [--high KEV] [--from-events]` | the numbers of the Compare page, the first run as reference |
| `figure KIND [RUN ...] [--format png\|pdf\|csv] [--bin KEV] [--out FILE \| --stdout]` | a figure: `spectrum`, `r2`, `z`, `positions`, `weights`, `c2`, `geometry`, `comparison`, `comparison_r2`, `comparison_z`, `comparison_map`; `spectrum` with `--nsites <=K` draws the events with 1 to K sites together (the sum of the classes 1..K) and each of 1..K; `attenuation` (gammas) and `cross_sections` (neutrons) with `--material NAME` (default: the target liquid, xenon or argon) and `--unit cm\|g` (1/cm or cm²/g) |
| `cat RUN FILE` | a file of the run folder, to standard output |
| `delete RUN [RUN ...]` | removes finished runs with their folders; nothing is removed if one of them is not finished |
| `stop RUN` | ends the unfinished jobs (local: the process; HTCondor: `condor_rm`); jobs that are done are kept and merged |
| `resubmit RUN` | starts the failed and stopped jobs again |
| `edit RUN [--name ..] [--comment ..] [--tags a,b]` | changes name, comment, tags; nothing else of a run document can be changed |
| `merge RUN` | makes summary and results again from the finished jobs |
| `checksum RUN` | SHA-256 of every file of the run folder |
| `update [--start] [--tests]` | state and log of the software update of this checkout; `--start`: `install/update.sh` (git pull, build, a short check run; `--tests`: the whole test suite) |
| `execute RUN [--job K]` | runs jobs of a run here; used by `submit` and by the batch jobs |
| `summarise RUN` | makes the summary file again from the event file |
| `convert [--from FOLDER]` | run folders of the first web application → run number and run document |

`--config -` reads the settings from standard input. `RUN` is a run number
(`3` or `000003`); for `compare` and the figure `comparison` it may also be a
folder with `run.json` and `summary.npz`. Output is JSON; an error is
`{"error": "..."}` with exit code 1. `fmc` does not need the dashboard; for a
store on another machine the same commands are sent through ssh. The version
of this interface is 2 (`fmc version`).

Example, by hand:

```bash
echo '{"n": 200000, "seed": 3, "nscatter": [1, 2]}' | bin/fmc submit --config - --name test --wait
bin/fmc summary 1
bin/fmc figure spectrum 1 --format pdf
bin/fmc compare 1 2 --nsites 1 --high 250
```

## Figure of merit

As defined in the first paper and in [Plain Geant4 reference and analysis](analysis.md):
c² = N (σ/R)², c²(plain) = (1 − R)/R, acceleration factor α = c²(plain) / c²(run).

- Run page: α per primary, with the rate of the run itself as the plain rate,
  and α per kernel call = α / (kernel calls per primary).
- Compare: α in the chosen selection; the plain rate is the rate of the
  reference run if that is a plain Geant4 run, else the rate of each run.
- Beside it: CPU time per primary = time of the event loop as the application
  measured it (initialisation excluded) × threads / primaries.

## Internals

How runs are stored and run, how the dashboard is built and tested. Not needed to use it.

### Runs, stores and run folders

A **store** is a folder with run folders, and the software that goes with it.
The identity of a run is store and number, for example `local:000003`.
Numbers have six digits and are sequential per store; a run also has a free
name. Two runs started at the same moment never get the same number (the
number is taken by creating the run folder).

| File in `<runs>/<number>/` | Content |
| --- | --- |
| `run.json` | the run document, see below |
| `summary.npz` | standard histograms and per-primary sums |
| `events.mac` | the macro that was executed |
| `events.log` | output of the application |
| `events.h5` | the weighted events ([Output files](output.md)) |
| `jobs/000.json` | state of job 0, written by the job; `jobs/batch.json`: batch identities, written at submit |
| `figures/` | figures made by `fmc figure` |
| `condor.sub`, `job.sh`, `condor.log`, `jobs/000.out` | HTCondor runs: job description, job script, log of the batch system, output of the job |

A run of M jobs has `events_000.mac`, `.log`, `.h5` to `events_<M−1>.*` instead
of `events.*`.

There is no database: the list of runs is a scan of the run folders.

#### Run document `run.json`

Written by `fmc` only.

| Block | Content |
| --- | --- |
| `identity` | store, number, `id` (`local:000003`), name, comment, tags, user, date |
| `provenance` | git hash of fastmc, uncommitted changes yes or no, version of the `fmc` interface, Geant4 version, host, software folder, path of the application |
| `settings` | `form`: the settings of the form; `macro`: the macro text that was executed; `em`: the physics list |
| `execution` | where it ran, state, and per job: seed, primaries, batch id (process id for local runs), host, state, start, end, CPU time, error text |
| `results` | the numbers of the Run page, filled when the run is finished |
| `files` | the files of the run folder with their sizes |

The job executes the macro stored in `run.json`, so the document alone
defines the run: `detector events.mac <em>` with that macro gives the same
event file.

#### Summary file `summary.npz`

Made once when the run finishes. The pages Run and Compare read only this
file and `run.json`, never the event file.

| Array | Content |
| --- | --- |
| `edges` | edges of the bins of the summed deposit in keV: 1 keV to 50 keV, 10 keV to 500 keV, 50 keV to 3 MeV, one open bin above |
| `spectrum_w`, `spectrum_w2` | per selection and bin: sum of weights, sum of squared weights |
| `fine_edges`, `fine_w`, `fine_w2` | the same on 1 keV bins from 0 to 3 MeV. For figures only: a figure sums them to bins of 1, 2, 5, 10, 20, 50 or 100 keV (`--bin`, default on the pages 10 keV) |
| `pair` | per selection and pair of bins (b, b'): sum over primaries of x_b x_b', with x_b the summed weight of the primary in bin b |
| `r2_edges`, `z_edges`, `positions` | r²–z map of the first site, all events. 40 × 40 bins over the fiducial cylinder of the form, so runs with the same fiducial volume have the same bins |
| `positions_c`, `positions_c2` | the map per selection: sum of weights, sum of squared weights (errors of the r² and z distributions). An event counts with its weight: that of the kernel event, 1 for plain Geant4 |
| `weight_edges`, `weight_counts` | distributions of log10 of the weight and of p1 to p4 and pm |
| `classes` | the selections of the arrays with an index c: 0 = all events, k = events with k sites (the eight smallest k present), −k = events with 1 to k sites together (k = 2, 3). The combined selections have their own sums, so their errors are exact (a primary can give events in several classes). Summaries made before 29 November 2026 have no combined selections: `fmc merge RUN` makes them |
| `c2_primaries`, `c2` | c² from the first primaries of the run |
| `physics\|<particle>\|energy`, `physics\|<particle>\|<material>\|<process>`, `physics\|<particle>\|<material>\|density` | the cross-sections of Geant4 of the run (group `physics` of the event file, see [Output](output.md)), copied unchanged: energies in MeV, values in 1/cm, density in g/cm³; particle `gamma` or `neutron`. Processes that are zero at every energy and materials below 10⁻¹⁰ g/cm³ (vacuum) are left out. Absent for runs made before 29 November 2026 |

### Jobs, merge and states

A run can be divided over M jobs ("Jobs" in the form, `fmc submit --jobs M`).

- Job k has the seed `seed + k` and N/M primaries (the first jobs one more if
  N is not a multiple of M). Its macro is the macro of the run document with
  these three lines and the name of the output file replaced.
- Local store: the jobs run one after another in one process. HTCondor: one
  batch job per job, at the same time.
- Every job writes only its own state file. When the last job ends the run is
  **merged**: the summary is made from the event files of all finished jobs
  (the per-primary sums of all primaries, so errors and c² are those of one
  run of N primaries), and `run.json` gets the results. If two jobs end at
  the same moment, a lock lets one of them merge. `fmc status` merges a run
  that was left unmerged.

| State of a run | Meaning |
| --- | --- |
| `starting` | local run: the process is started, the event loop not yet |
| `queued` | HTCondor: no job has started |
| `running` | at least one job runs or is done, and one is not finished |
| `merging` | all jobs ended, summary not yet made |
| `done` | all jobs done |
| `incomplete` | some jobs done, some failed or stopped. The results are from the primaries of the jobs that are done (`primaries_done`). "Run the failed jobs again" (`fmc resubmit`) starts only those and merges again |
| `failed`, `stopped` | no job done |

A job on HTCondor that is no longer in the queue and has not written its end
is marked failed ("left the batch system"); a held job is marked failed with
the reason of the batch system. The batch system is asked at most once per
30 s per run.

### How it is built

| File | Role |
| --- | --- |
| `bin/fmc`, `analysis/fmccli.py` | the command line |
| `analysis/fmcstore.py` | run store, run document, jobs and merge, summary file, comparison. Two interfaces: `Store` (a folder with run folders) and `Runner` (how the jobs run: `LocalRunner`, a subprocess; `CondorRunner`, HTCondor jobs) |
| `analysis/fmcfig.py` | the figures, matplotlib, from the summary file |
| `analysis/fmc.py`, `analysis/fmcrun.py` | numbers and macro, as used by the tests and the analysis scripts |
| `webapp/backend.py` | the form: presets, built-in sources, defaults, checks, translation to the settings of `fmcrun`, geometry drawing |
| `webapp/stores.py` | settings file and one client per store that calls `fmc`: `LocalClient` (subprocess), `SshClient` (through ssh; cache, version check, fetch) |
| `setup_fastmc.sh`, `install/`, `cluster/` | environment, installation and update on the cluster; examples of the site settings |
| `tests/fake/` | stand-ins for ssh and HTCondor, for the test `step5e_stbc` |
| `webapp/dashboard.py`, `templates/`, `static/` | the pages |

### Tests

#### `step5d_dashboard`

Test `tests/check_dashboard.py`:

| Check | Result |
| --- | --- |
| run started from the form against the macro of `run.json` run by hand | identical event tables |
| `run.json` holds git hash, uncommitted-changes flag, Geant4 version, seed, macro, files | yes |
| "copy from run N" | identical settings, macro and events |
| run numbers, six programs taking 20 numbers each at the same time; three `fmc submit` at once | 120 different numbers, 000001 to 000120; three different runs |
| 31 pages, figure, file and JSON routes (Flask test client) | all answer; errors give a message |
| request without token, wrong token, no token set | refused (403) |
| run page against `fmc summary`; figures against `fmc figure` (PNG and CSV, byte for byte) | equal |
| stored results against `analysis/fmc.py` on the event file | equal |
| cross-section figures (CSV, every material, gammas and neutrons) against `fmc.read_physics` on the event file | identical values; total = sum of the processes; cm²/g = value / density |
| run without stored cross-sections | page says so; figure refused with a message |
| Compare from summary files against Compare from event files, four selections | equal to 1e-9 (rate, error, c², ratio, pull, α, spectra) |
| settings file with another run folder | new run goes there (`second:000001`) and is listed; comparison between two stores works |
| no settings file | default store only |
| Setup check | reports a folder that does not exist and one that is not writable |
| conversion of a run folder of the first web application | number and run document; content kept |
| form with neutron, event and cryostat settings; isotope; spectrum file | every setting is in the macro |
| settings that do not go together (eight cases) | refused |
| form of a run document of an earlier version | same macro |
| neutron run in the preset cryostat started from the form | finishes, is listed, run page and figures answer |
| run without any event | run page answers |
| spectrum drawn in bins of 1, 5, 10, 50 keV | bins of one width; summed rate equal to that of the run |
| spectrum at most 2 sites (`--nsites <=2`, page `?most=2`) | 1 or 2 sites = 1 site + 2 sites = the stored class "1 or 2 sites"; page and fmc give the same file; K above the stored numbers of sites refused |
| link to the documentation | pages of the built site are served |

#### `step5e_stbc`

Test `tests/check_stbc.py`. No cluster is used: HTCondor and ssh are
replaced by stand-ins (`tests/fake/`). Jobs are local processes; "the other
machine" is a second checkout with its own run folder, reached through the
same command lines as a cluster.

| Check | Result |
| --- | --- |
| run of 3 jobs against 3 single runs with the seeds 21, 22, 23 | identical event tables; primaries = sum |
| merged results against `analysis/fmc.py` on the 3 files together | equal (rate to 1e-12, error to 1e-9) |
| 1 job against 3 jobs with other seeds, 6×10⁴ primaries | (2.13 ± 0.07)×10⁻⁵ against (2.21 ± 0.07)×10⁻⁵, −0.8 errors |
| c² of a merged run against c² from the spread of the rates of its 16 jobs | 63.5 against 113; ratio 1.8, allowed 1 ± 1.1 (three errors of a variance from 16 values) |
| HTCondor: job description; batch identities; result | as expected; equal to the same jobs run locally |
| a job lost by the batch system | job failed, run incomplete with 40 000 of 60 000 primaries; resubmit runs only that job; result then equal to the full run |
| 201 jobs | refused, no run folder left |
| stop of a run on HTCondor | jobs removed from the queue, run stopped |
| run of 3 jobs started from the form on the other store | in the Runs list; page with summary and six figures; no event file on this side; same result as the same run here |
| fetch | all files identical, checksums equal |
| compare of a local run with a run of the other store | equal to the comparison on the two event files (1e-9) |
| other git hash there | warning, run started |
| uncommitted changes there; other interface version there | run refused |
| update from the page Setup | started, log and state shown |
| other store not reachable | pages answer, its runs marked as last seen, a local run starts |
| local run | state `starting`, then `running`; stop, edit of name and tags, start again, delete of several runs |

### Limits

- Fiducial volumes other than a centred cylinder in the form.
- Selections on the nuclear recoil in the summary file and on the pages.
