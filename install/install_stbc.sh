#!/usr/bin/env bash
# Install fastmc on the STBC cluster (or any Linux machine with conda), from a checkout.
#
#   mkdir -p /data/<group>/<user>/fastmc && cd /data/<group>/<user>/fastmc
#   git clone https://github.com/acolijn/fastmc-geant4.git
#   fastmc-geant4/install/install_stbc.sh
#
# Updates afterwards: commit and push on the laptop, then install/update.sh here (git pull, build).
#
# Options:  --conda DIR   conda installation to use (default: the conda on PATH, else
#                         /data/xenon/xams_v2/anaconda/miniforge)
#           --tests       run the whole test suite after the build (hours)
#
# Everything goes into the folder that holds the checkout (<home>):
#   <home>/env    a new conda environment by prefix, from environment-stbc.yml (Geant4 11.3.2
#                 with its data sets, compilers, Python). Made with the conda installation
#                 that is already there; conda itself is not installed.
#   <home>/runs   run folders
#   <home>/site   settings of the batch site (site.sh, condor.extra), made from the examples in
#                 cluster/ on the first installation and never overwritten; edit them for the site
#   <home>/conda_base
# The downloaded packages are removed at the end.
# Nothing outside <home> is changed: no other environment, no shell start-up file.
# The script can be started again; steps that are done are skipped.
set -euo pipefail

SOFTWARE=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
HOME_DIR=$(dirname "$SOFTWARE")
CONDA_BASE=""
TESTS=no
while [ $# -gt 0 ]; do
  case "$1" in
    --conda) CONDA_BASE=$2; shift 2 ;;
    --tests) TESTS=yes; shift ;;
    *) echo "unknown option $1" >&2; exit 2 ;;
  esac
done
step() { echo; echo "=== $* ==="; }

step "1. Checks"
echo "checkout: $SOFTWARE"
echo "home:     $HOME_DIR"
if [ -z "$CONDA_BASE" ]; then
  if command -v conda >/dev/null 2>&1; then
    CONDA_BASE=$(conda info --base)
  else
    CONDA_BASE=/data/xenon/xams_v2/anaconda/miniforge
  fi
fi
if [ ! -f "$CONDA_BASE/etc/profile.d/conda.sh" ]; then
  echo "no conda installation in $CONDA_BASE: give one with --conda DIR" >&2
  exit 1
fi
echo "conda:    $CONDA_BASE"
FREE_GB=$(df -Pk "$HOME_DIR" | awk 'NR == 2 {printf "%d", $4 / 1048576}')
echo "free:     ${FREE_GB} GB on the disk of $HOME_DIR"
if [ ! -d "$HOME_DIR/env/conda-meta" ] && [ "$FREE_GB" -lt 15 ]; then
  echo "less than 15 GB free: not enough for the environment and the build" >&2
  exit 1
fi
set +u
# shellcheck disable=SC1091
source "$CONDA_BASE/etc/profile.d/conda.sh"
set -u

step "2. Environment $HOME_DIR/env"
if [ -d "$HOME_DIR/env/conda-meta" ] && [ -x "$HOME_DIR/env/bin/geant4-config" ]; then
  echo "exists: $("$HOME_DIR/env/bin/geant4-config" --version 2>/dev/null || echo '?') (skipped)"
else
  if [ -e "$HOME_DIR/env" ]; then
    echo "$HOME_DIR/env exists but is not complete. Look at it, remove it by hand, and start again." >&2
    exit 1
  fi
  SOLVER=conda
  if [ -x "$CONDA_BASE/bin/mamba" ]; then SOLVER="$CONDA_BASE/bin/mamba"; fi
  # Package cache inside <home>: nothing is written into the conda installation.
  export CONDA_PKGS_DIRS="$HOME_DIR/conda_pkgs"
  "$SOLVER" env create --yes -p "$HOME_DIR/env" -f "$SOFTWARE/environment-stbc.yml"
  rm -rf "$HOME_DIR/conda_pkgs"
fi
echo "$CONDA_BASE" > "$HOME_DIR/conda_base"
mkdir -p "$HOME_DIR/runs"
if [ ! -d "$HOME_DIR/site" ]; then
  mkdir -p "$HOME_DIR/site"
  cp "$SOFTWARE/cluster/site.example.sh" "$HOME_DIR/site/site.sh"
  cp "$SOFTWARE/cluster/condor.example" "$HOME_DIR/site/condor.extra"
  echo "settings of the site: $HOME_DIR/site/site.sh and condor.extra (from cluster/; edit them)"
else
  echo "settings of the site: $HOME_DIR/site (kept)"
fi

step "3. Build"
# The activation scripts of conda packages read variables that may not be set.
set +u
# shellcheck disable=SC1091
source "$SOFTWARE/setup_fastmc.sh"
set -u
echo "Geant4 $(geant4-config --version), compiler $(${CXX:-c++} --version | head -1)"
cmake -S "$SOFTWARE" -B "$SOFTWARE/build" -G Ninja -DCMAKE_BUILD_TYPE=Release
cmake --build "$SOFTWARE/build"

step "4. Check: a short run on this machine"
bash "$SOFTWARE/install/check_run.sh"

if [ "$TESTS" = yes ]; then
  step "5. Test suite"
  (cd "$SOFTWARE/build" && ctest --output-on-failure)
fi

step "Done"
"$SOFTWARE/bin/fmc" --runs "$HOME_DIR/runs" check
cat <<TEXT

Store for the dashboard on the laptop (page Setup, or ~/.config/fastmc/stores.json):
  kind ssh, host $(hostname -s), runs $HOME_DIR/runs, software $SOFTWARE
Not yet tested by this script: a job on a worker node. Start one small run from the dashboard.
TEXT
