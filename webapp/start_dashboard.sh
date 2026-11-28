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
export FASTMC_TOKEN=${FASTMC_TOKEN:-$(python -c 'import secrets; print(secrets.token_urlsafe(24))')}
echo "fastmc dashboard: http://127.0.0.1:${PORT}/?token=${FASTMC_TOKEN}"
exec python "$DIR/dashboard.py" --port "$PORT"
