# Paper production on STBC

Scripts used on the STBC login node, in `/data/xenon/acolijn/fastmc/production/`, for the runs
of the paper (list of jobs of 29 November 2026). They call `bin/fmc` of the checkout next to
that folder and assume its run store (`../runs`).

- `feeder.py`: the list of runs with their settings; submits them through `fmc submit` while
  keeping the queue of the user below the limit, resubmits failed jobs at most twice.
  `python feeder.py --check` only checks that every run gives a macro. State in `state.json`,
  log in `feeder.log`.
- `state.py RUN ...`: one line per run of the production; prints READY when the named runs
  (number or name of the list) are finished.
- `results.py BLOCK`: tables (rate per number of sites, ratio kernel / plain Geant4,
  acceleration factor) and figures (PNG and CSV) per pair; for neutrons also for events with
  nuclear recoils only. Writes `results-BLOCK.md` and `figures-BLOCK/`.

Start: `source ../fastmc-geant4/setup_fastmc.sh; nohup python feeder.py > feeder.out 2>&1 &`
