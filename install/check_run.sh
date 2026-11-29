#!/usr/bin/env bash
# A short run with the program fmc in a temporary run folder: shows that the application,
# its data and the Python side work on this machine. Prints the rate; exit code 1 on failure.
# The numbers are those of the same run on any machine with the same Geant4 and compiler:
# 20000 primaries, seed 5, default settings.
set -euo pipefail
SOFTWARE=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
RUNS=$(mktemp -d "${TMPDIR:-/tmp}/fastmc-check.XXXXXX")
trap 'rm -rf "$RUNS"' EXIT
echo '{"n": 20000, "seed": 5}' | "$SOFTWARE/bin/fmc" --runs "$RUNS" submit --config - --name check --wait > "$RUNS/out.json"
python - "$RUNS/out.json" <<'PY'
import json, sys
document = json.load(open(sys.argv[1]))
if "error" in document:
    sys.exit("check run failed: " + document["error"])
state = document["execution"]["state"]
if state != "done":
    sys.exit(f"check run: state {state}: {document['execution']['jobs'][0].get('error')}")
numbers = document["results"]["selections"]["all"]
print(f"check run done on {document['provenance']['host']}, Geant4 {document['provenance']['geant4_version']}: "
      f"{numbers['events']} events, {numbers['rate']:.6e} +- {numbers['error']:.1e} per primary")
PY
