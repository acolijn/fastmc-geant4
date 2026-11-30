"""The command-line program `fmc` (bin/fmc): all logic of the run store.

    fmc [--runs FOLDER] [--store NAME] [--exe PATH] COMMAND ...

    version                       software version, git hash, uncommitted changes, interface
    check                         state of the store (folder, free space, number of runs)
    choices                       what the form of a new run offers, with its default values
    macro   [--config FILE|-]     the macro of a form, without starting a run
    submit  [--config FILE|-] [--name ..] [--comment ..] [--tags a,b] [--jobs M]
            [--where local|condor] [--wait]
    status  RUN                   the run document (run.json) with the present state
    list                          one row per run
    summary RUN [--from-events]   the numbers of the Run page
    compare RUN RUN ... [--nsites K|<=K] [--low KEV] [--high KEV] [--from-events]
    figure  KIND [RUN ...] [--format png|pdf|csv] [--out FILE | --stdout]
            KIND attenuation (gammas), cross_sections (neutrons): [--material NAME] [--unit cm|g]
            KIND spectrum: [--bin KEV] [--nsites <=K] (1 to K sites together, and each of 1..K)
    cat     RUN FILE              a file of the run folder, to standard output
    delete  RUN [RUN ...]         remove finished runs
    stop    RUN                   end the unfinished jobs of a run
    resubmit RUN                  start the failed and stopped jobs of a run again
    edit    RUN [--name ..] [--comment ..] [--tags a,b]
    merge   RUN                   make summary and results from the finished jobs again
    checksum RUN                  SHA-256 of the files of a run folder
    update  [--start] [--tests]   state and log of the software update; --start: git pull and build
    execute RUN [--job K ...]     run jobs of a run here (used by submit and by batch jobs)
    summarise RUN                 make the summary file again from the event files
    convert [--from FOLDER]       run folders of the first web application -> run documents

RUN is a run number of the store (000003, or 3); for compare and the figure `comparison`
it may also be a folder with run.json and summary.npz. Output is JSON on standard output;
an error is {"error": "..."} with exit code 1. Only `cat` and `figure --stdout` write bytes.
The program does not depend on the dashboard, so it can be called over ssh.
"""

import argparse
import json
import os
import re
import sys
from pathlib import Path

import fmcstore
from fmcstore import FmcError

DEFAULT_RUNS = fmcstore.ROOT / "webapp" / "runs"


def _number(text):
    return f"{int(text):06d}" if str(text).isdigit() else str(text)


def _config(path):
    """Settings of a form from a JSON file, or from standard input for '-'. None: defaults."""
    if path is None:
        return {}
    text = sys.stdin.read() if path == "-" else Path(path).read_text()
    return json.loads(text) if text.strip() else {}


def _folder(store, item):
    """Run folder for a run number or a folder path."""
    if str(item).isdigit():
        return store.folder(_number(item))
    folder = Path(item).expanduser()
    if not folder.is_dir():
        raise FmcError(f"not a run number and not a folder: {item}")
    return folder


def _sites(text):
    """Number of sites of a selection: K, or <=K (also -K) for the numbers 1 to K together."""
    text = text.strip()
    return -int(text[2:]) if text.startswith("<=") else int(text)


def _figure(store, args):
    """Bytes of a figure, and the file name it has in the run folder (None: not kept)."""
    import fmcfig

    if args.kind not in fmcfig.KINDS:
        raise FmcError(f"unknown figure {args.kind!r} (known: {', '.join(fmcfig.KINDS)})")
    if args.format not in fmcfig.FORMATS:
        raise FmcError(f"unknown format {args.format!r} (known: {', '.join(fmcfig.FORMATS)})")
    if args.kind in ("comparison_r2", "comparison_z", "comparison_map"):
        if len(args.runs) < 2:
            raise FmcError("a comparison needs at least two runs")
        loaded = [fmcstore.load_summary(_folder(store, item)) for item in args.runs]
        if args.kind == "comparison_map":
            return fmcfig.render(*fmcfig.compare_map(loaded, args.nsites), args.format), None
        return fmcfig.render(*fmcfig.compare_projection(loaded, args.nsites, args.kind[-2:].lstrip("_")),
                             args.format), None
    if args.kind == "comparison":
        result = fmcstore.compare([_folder(store, item) for item in args.runs], nsites=args.nsites,
                                  low=args.low, high=args.high, from_events=args.from_events,
                                  bin=None if args.from_events else args.bin)
        return fmcfig.render(*fmcfig.comparison(result), args.format), None
    if args.kind == "geometry":
        _, _, backend = fmcstore._modules()
        if args.runs:   # of a run: the size of the other figures of a run
            form = backend.validate({key: value for key, value in
                                     store.read(_number(args.runs[0]))["settings"]["form"].items()
                                     if key in backend.DEFAULT_CONFIG})
            return fmcfig.render(*fmcfig.geometry(form, backend, fmcfig.SIZE), args.format), None
        form = backend.validate(_config(args.config))
        return fmcfig.render(*fmcfig.geometry(form, backend), args.format), None
    if len(args.runs) != 1:
        raise FmcError(f"figure {args.kind} needs one run")
    folder = _folder(store, args.runs[0])
    # Figures of a run are kept in its folder and made again when the summary, or the
    # program that draws them, is newer.
    width = args.bin if args.kind == "spectrum" else None
    most = abs(args.nsites) if args.kind == "spectrum" and args.nsites else None   # at most that many sites
    name = f"{args.kind}{f'-{width}keV' if width else ''}{f'-le{most}' if most else ''}"
    if args.kind in fmcfig.PHYSICS:
        name += f"-{re.sub(r'[^A-Za-z0-9_.-]', '_', args.material or 'first')}-{args.unit}"
    kept = folder / "figures" / f"{name}.{args.format}"
    summary = folder / "summary.npz"
    if (kept.exists() and summary.exists() and kept.stat().st_mtime >= summary.stat().st_mtime
            and kept.stat().st_mtime >= Path(fmcfig.__file__).stat().st_mtime):
        return kept.read_bytes(), kept
    if args.kind in fmcfig.PHYSICS:
        data = fmcfig.render(*fmcfig.physics(*fmcstore.load_summary(folder), fmcfig.PHYSICS[args.kind],
                                             args.material, args.unit), args.format)
    else:
        options = dict(width=width) if width else {}
        if most:
            options["nsites"] = -most
        data = fmcfig.render(*fmcfig.RUN_FIGURES[args.kind](*fmcstore.load_summary(folder), **options),
                             args.format)
    kept.parent.mkdir(exist_ok=True)
    temporary = kept.with_name(f".{kept.name}.{os.getpid()}.tmp")
    temporary.write_bytes(data)
    os.replace(temporary, kept)
    return data, kept


def main(argv=None):
    parser = argparse.ArgumentParser(prog="fmc", description="Run store of fastmc.",
                                     epilog=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--runs", dest="runs_folder", default=os.environ.get("FASTMC_RUNS", str(DEFAULT_RUNS)),
                        help="folder with the run folders")
    parser.add_argument("--store", default="local", help="name of the store, used in run identities")
    parser.add_argument("--exe", default=None, help="the Geant4 application")
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("version", "check", "choices", "list"):
        commands.add_parser(name)
    for name in ("macro", "submit"):
        sub = commands.add_parser(name)
        sub.add_argument("--config", help="JSON file with the settings of the form, - for standard input")
    sub.add_argument("--name", default="")
    sub.add_argument("--comment", default="")
    sub.add_argument("--tags", default="")
    sub.add_argument("--where", default=os.environ.get("FASTMC_WHERE", "local"))
    sub.add_argument("--jobs", type=int, default=1)
    sub.add_argument("--wait", action="store_true")
    for name in ("status", "summarise", "stop", "resubmit", "merge", "checksum"):
        commands.add_parser(name).add_argument("run")
    commands.add_parser("delete").add_argument("runs", nargs="+")
    sub = commands.add_parser("execute")
    sub.add_argument("run")
    sub.add_argument("--job", type=int, action="append")
    sub = commands.add_parser("edit")
    sub.add_argument("run")
    for name in ("name", "comment", "tags"):
        sub.add_argument(f"--{name}")
    sub = commands.add_parser("update")
    sub.add_argument("--start", action="store_true")
    sub.add_argument("--tests", action="store_true")
    sub = commands.add_parser("summary")
    sub.add_argument("run")
    sub.add_argument("--from-events", action="store_true")
    for name in ("compare", "figure"):
        sub = commands.add_parser(name)
        if name == "figure":
            sub.add_argument("kind")
            sub.add_argument("--format", default="png")
            sub.add_argument("--out")
            sub.add_argument("--stdout", action="store_true")
            sub.add_argument("--config")
            sub.add_argument("--material", help="attenuation, cross_sections: material (default: the first)")
            sub.add_argument("--unit", default="cm", help="attenuation, cross_sections: cm (1/cm) or g (cm2/g)")
        sub.add_argument("runs", nargs="*")
        sub.add_argument("--nsites", type=_sites, help="K, or <=K (also -K) for 1 to K sites together")
        sub.add_argument("--low", type=float)
        sub.add_argument("--high", type=float)
        sub.add_argument("--from-events", action="store_true")
        sub.add_argument("--bin", type=int, help="bin width of the spectra in keV: "
                         + ", ".join(map(str, fmcstore.BIN_WIDTHS)))
    sub = commands.add_parser("cat")
    sub.add_argument("run")
    sub.add_argument("file")
    commands.add_parser("convert").add_argument("--from", dest="source")
    args = parser.parse_args(argv)

    store = fmcstore.Store(args.runs_folder, name=args.store, exe=args.exe)
    try:
        command = args.command
        if command == "version":
            result = fmcstore.version(args.exe)
        elif command == "check":
            result = store.check()
        elif command == "choices":
            result = fmcstore._modules()[2].choices()
        elif command == "macro":
            _, fmcrun, backend = fmcstore._modules()
            form = backend.validate(_config(args.config))
            text, em = fmcrun.macro("events.h5", **backend.settings_of(form))
            result = dict(form=form, macro=text, em=em)
        elif command == "submit":
            tags = [tag.strip() for tag in args.tags.split(",") if tag.strip()]
            result = store.submit(_config(args.config), name=args.name, comment=args.comment, tags=tags,
                                  where=args.where, wait=args.wait, jobs=args.jobs)
        elif command == "status":
            result = store.status(_number(args.run))
        elif command == "list":
            result = store.list()
        elif command == "summary":
            result = store.summary(_number(args.run), from_events=args.from_events)
        elif command == "compare":
            result = fmcstore.compare([_folder(store, item) for item in args.runs], nsites=args.nsites,
                                      low=args.low, high=args.high, from_events=args.from_events,
                                      bin=None if args.from_events else args.bin)
        elif command == "figure":
            data, kept = _figure(store, args)
            if args.stdout:
                sys.stdout.buffer.write(data)
                return 0
            if args.out:
                Path(args.out).write_bytes(data)
                kept = Path(args.out)
            elif kept is None:
                raise FmcError(f"figure {args.kind} needs --out FILE or --stdout")
            result = dict(file=str(kept), bytes=len(data), format=args.format)
        elif command == "cat":
            number = _number(args.run)
            names = [entry["name"] for entry in store.files(number)]
            if args.file not in names:
                raise FmcError(f"run {store.name}:{number} has no file {args.file!r}")
            with open(store.folder(number) / args.file, "rb") as handle:
                while block := handle.read(1 << 20):
                    sys.stdout.buffer.write(block)
            return 0
        elif command == "delete":
            result = store.delete([_number(run) for run in args.runs])
        elif command == "stop":
            result = store.stop(_number(args.run))
        elif command == "resubmit":
            result = store.resubmit(_number(args.run))
        elif command == "edit":
            tags = None if args.tags is None else [tag.strip() for tag in args.tags.split(",") if tag.strip()]
            result = store.edit(_number(args.run), name=args.name, comment=args.comment, tags=tags)
        elif command == "merge":
            store.merge(_number(args.run), force=True)
            result = store.status(_number(args.run))
        elif command == "checksum":
            result = store.checksums(_number(args.run))
        elif command == "update":
            result = fmcstore.update(start=args.start, tests=args.tests)
        elif command == "execute":
            document = store.execute(_number(args.run), jobs=args.job)
            result = dict(id=document["identity"]["id"], state=document["execution"]["state"])
        elif command == "summarise":
            number = _number(args.run)
            document = store.read(number)
            document["results"] = store.summarise(number)
            document["files"] = store.files(number)
            store.write(number, document)
            result = store.summary(number)
        elif command == "convert":
            result = store.convert(args.source)
    except (FmcError, ValueError, json.JSONDecodeError) as error:
        print(json.dumps(dict(error=str(error))))
        return 1
    print(json.dumps(fmcstore.clean(result), indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
