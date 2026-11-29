#ifndef FASTMC_FMCPHYSICSSAMPLE_HH
#define FASTMC_FMCPHYSICSSAMPLE_HH

#include <string>

/// Final states of a Geant4 neutron process, sampled outside the event loop
/// for figures of the physics (macro /fastmc/physics/sample). Nothing of
/// fastmc is in these numbers: the process of the physics list is called as
/// the tracking calls it, for a neutron along +z at rest in the material.
///
/// Uses a private random engine with a fixed seed: the random sequence of
/// the run is not touched. Writes a CSV file with one row per interaction:
///
///   Z, A                 heaviest nucleus made (0 0 if none, e.g. capture
///                        without recoil above the tracking cut)
///   recoil_keV           kinetic energy of nuclei with Z > 2 plus the local
///                        deposit of the process (a recoil too slow to be a track)
///   cos_theta            cosine of the outgoing neutron in the lab (nan if none)
///   neutron_MeV          kinetic energy of the outgoing neutron (0 if none)
///   n_gamma, gamma_sum_MeV, gamma_MeV   number, sum and the energies of the
///                        gammas (energies separated by ';')
///   others_MeV           kinetic energy of all other particles (protons,
///                        alphas, further neutrons, electrons)
///
/// The excitation energy of the residual nucleus is not given by the process
/// (Geant4 returns only the products); for inelastic scatters it equals
/// the gamma sum plus internal conversion, up to the Q value of the reaction.
///
/// Done in a worker thread (the hadronic models of the master do not sample
/// final states), at the start of the next run: give the command, then for
/// example /fastmc/analog/enable true, /gps/particle geantino, /run/beamOn 1. Material: a material of the
/// geometry (its cross-section data are loaded).
void FmcSampleNeutronFinalStates(const std::string& process, const std::string& material,
                                 double energy, long n, const std::string& file, long seed);

/// The macro command keeps the request; the first thread that starts the
/// fastmc part of the next run (kernel or analog scorer) does the sampling.
void FmcRequestSample(const std::string& process, const std::string& material, double energy,
                      long n, const std::string& file, long seed);
/// Samples the pending requests and forgets them. Called in a worker thread.
void FmcRunPendingSamples();

#endif
