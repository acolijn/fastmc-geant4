# Settings of a batch site for fastmc (example). install/install_stbc.sh copies this file to
# <home>/site/site.sh on the first installation; setup_fastmc.sh reads it from there
# ($FASTMC_SITE). Edit the copy, not this file.

export FASTMC_WHERE=condor            # fmc submit: jobs go to HTCondor
export FASTMC_MAX_JOBS=200            # jobs per run
export FASTMC_MAX_USER_JOBS=400       # jobs of the user in the queue, all runs together
export FASTMC_CONDOR_MEMORY="2 GB"    # memory request per job
