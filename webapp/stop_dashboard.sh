#!/usr/bin/env bash
# Stop the dashboard of fastmc that listens on a port of this machine, so the port is free.
#
#   webapp/stop_dashboard.sh [port]        (default 8050)
#
# Only a process that runs webapp/dashboard.py is stopped; anything else on the port is
# shown and left alone. Runs that were started keep running: they are separate processes.
set -euo pipefail
PORT=${1:-${FASTMC_PORT:-8050}}
PIDS=$(lsof -nP -t -iTCP:"$PORT" -sTCP:LISTEN 2>/dev/null || true)
if [ -z "$PIDS" ]; then
  echo "port $PORT is free"
  exit 0
fi
for PID in $PIDS; do
  COMMAND=$(ps -o command= -p "$PID")
  case "$COMMAND" in
    *dashboard.py*)
      kill "$PID"
      echo "stopped the dashboard on port $PORT (process $PID)"
      ;;
    *)
      echo "port $PORT is used by another program, not stopped: $PID $COMMAND" >&2
      exit 1
      ;;
  esac
done
