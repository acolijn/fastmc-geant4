#!/usr/bin/env bash
# Start the dashboard of fastmc on this machine.
#
#   webapp/start_dashboard.sh [port]
#
# The server listens on 127.0.0.1 only and every request needs a token. The token is taken
# from the environment variable FASTMC_TOKEN, or made new at every start. The address to
# open, with the token, is printed. Run inside the conda environment fastmc.
set -euo pipefail
DIR=$(cd "$(dirname "$0")" && pwd)
PORT=${1:-${FASTMC_PORT:-8050}}

# The conda environment fastmc: activated here if the shell does not have it.
if ! python -c "import flask, matplotlib" >/dev/null 2>&1; then
  BASE=""
  if command -v conda >/dev/null 2>&1; then BASE=$(conda info --base 2>/dev/null); fi
  for CANDIDATE in "$BASE" "$HOME/miniconda3" "$HOME/miniforge3" "$HOME/mambaforge" "$HOME/anaconda3"; do
    if [ -n "$CANDIDATE" ] && [ -f "$CANDIDATE/etc/profile.d/conda.sh" ]; then
      set +u
      # shellcheck disable=SC1091
      source "$CANDIDATE/etc/profile.d/conda.sh"
      conda activate fastmc 2>/dev/null || true
      set -u
      break
    fi
  done
  if ! python -c "import flask, matplotlib" >/dev/null 2>&1; then
    echo "The conda environment fastmc is not active and could not be activated." >&2
    echo "Do:  conda activate fastmc   and start again (environment: environment.yml)." >&2
    exit 1
  fi
fi
# Documentation (link in the dashboard): built again when a page of docs/ is newer than the site.
ROOT=$(dirname "$DIR")
if command -v mkdocs >/dev/null 2>&1; then
  if [ ! -f "$ROOT/site/index.html" ] || [ -n "$(find "$ROOT/docs" "$ROOT/mkdocs.yml" -newer "$ROOT/site/index.html" -print -quit)" ]; then
    echo "building the documentation ..."
    (cd "$ROOT" && mkdocs build -q) || echo "documentation not built (mkdocs failed); the dashboard starts without it"
  fi
fi
export FASTMC_TOKEN=${FASTMC_TOKEN:-$(python -c 'import secrets; print(secrets.token_urlsafe(24))')}
echo "fastmc dashboard: http://127.0.0.1:${PORT}/?token=${FASTMC_TOKEN}"
exec python "$DIR/dashboard.py" --port "$PORT"
