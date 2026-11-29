#!/usr/bin/env bash
# Update this checkout of fastmc: git pull, build, a short check run; with --tests the whole
# test suite. Started by `fmc update --start` (button on the page Setup of the dashboard) or by hand.
set -euo pipefail
SOFTWARE=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
cd "$SOFTWARE"
echo "=== $(date '+%Y-%m-%d %H:%M:%S') update of $SOFTWARE on $(hostname -s) ==="
echo "before: $(git rev-parse --short HEAD)"
if [ -n "$(git status --porcelain --untracked-files=no)" ]; then
  echo "uncommitted changes in this checkout; not updated:" >&2
  git status --short --untracked-files=no >&2
  exit 1
fi
git pull --ff-only
echo "after:  $(git rev-parse --short HEAD)"
# The activation scripts of conda packages read variables that may not be set.
set +u
# shellcheck disable=SC1091
source "$SOFTWARE/setup_fastmc.sh"
set -u
cmake -S "$SOFTWARE" -B "$SOFTWARE/build" -G Ninja -DCMAKE_BUILD_TYPE=Release
cmake --build "$SOFTWARE/build"
bash "$SOFTWARE/install/check_run.sh"
if [ "${1:-}" = "--tests" ]; then
  (cd "$SOFTWARE/build" && ctest --output-on-failure)
fi
echo "=== update done ==="
