# Settings of fastmc on the STBC cluster of Nikhef. Sourced by setup_fastmc.sh there.

export FASTMC_WHERE=condor            # fmc submit: jobs go to HTCondor
export FASTMC_MAX_JOBS=200            # jobs per run
export FASTMC_MAX_USER_JOBS=400       # jobs of the user in the queue, all runs together
export FASTMC_CONDOR_MEMORY="2 GB"    # memory request per job
