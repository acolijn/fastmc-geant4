# Environment of fastmc on a machine where it was installed with install/install_stbc.sh.
# Source this file (bash):   source /path/to/fastmc-geant4/setup_fastmc.sh
#
# Layout:  <home>/fastmc-geant4   this checkout
#          <home>/env             conda environment (Geant4 11.3.2, compilers, Python)
#          <home>/runs            run folders of the store
#          <home>/conda_base      one line: folder of the conda installation used for <home>/env
#          <home>/site            settings of the batch site: site.sh, condor.extra (not in git)
#
# It activates <home>/env if that exists and changes nothing else: no other environment, no
# files. On a machine without <home>/env (a laptop with the environment `fastmc` already
# active) it only sets the variables below. Used by the program fmc when it is called over
# ssh and by the batch jobs.

FASTMC_SOFTWARE=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
export FASTMC_SOFTWARE
export FASTMC_HOME=${FASTMC_HOME:-$(dirname "$FASTMC_SOFTWARE")}

if [ -d "$FASTMC_HOME/env/conda-meta" ]; then
  if [ -f "$FASTMC_HOME/conda_base" ]; then
    # shellcheck disable=SC1091
    source "$(cat "$FASTMC_HOME/conda_base")/etc/profile.d/conda.sh"
  fi
  if command -v conda >/dev/null 2>&1; then
    conda activate "$FASTMC_HOME/env"
  else
    echo "setup_fastmc.sh: conda not found; $FASTMC_HOME/conda_base missing?" >&2
  fi
fi

export FASTMC_EXE=${FASTMC_EXE:-$FASTMC_SOFTWARE/build/examples/detector/detector}

# Settings of the site (batch system, limits), outside the checkout: $FASTMC_SITE, by default
# <home>/site (made from the examples in cluster/ by install/install_stbc.sh).
export FASTMC_SITE=${FASTMC_SITE:-$FASTMC_HOME/site}
if [ -f "$FASTMC_SITE/site.sh" ] && [ -d "$FASTMC_HOME/env/conda-meta" ]; then
  # shellcheck disable=SC1091
  source "$FASTMC_SITE/site.sh"
fi
