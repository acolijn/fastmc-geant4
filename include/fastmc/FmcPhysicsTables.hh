#ifndef FASTMC_FMCPHYSICSTABLES_HH
#define FASTMC_FMCPHYSICSTABLES_HH

#include <string>
#include <vector>

/// Cross-sections as Geant4 uses them in the tracking, for the physics list
/// and the materials of the run, on a grid of energies. Stored in every
/// output file so that the physics of a run can be looked at afterwards.
/// Nothing of fastmc is in these numbers.
///
/// Gammas: attenuation coefficient per process (phot, compt, conv, Rayl) from
/// G4EmCalculator::GetCrossSectionPerVolume. Neutrons: macroscopic
/// cross-section per hadronic process from the cross-section store of the
/// process, the call the tracking makes for the mean free path.
///
/// Values are exact at the grid energies. Structure between two grid
/// energies (resonances, absorption edges) is not resolved.
struct FmcPhysicsTables
{
  struct Curve
  {
    std::string process;
    std::vector<double> value;  ///< 1/cm, one per energy
  };
  struct Material
  {
    std::string name;
    double density = 0.;  ///< g/cm3
    std::vector<Curve> curves;
  };
  struct Particle
  {
    std::vector<double> energy;  ///< MeV
    std::vector<Material> materials;
  };

  Particle gamma;
  Particle neutron;
  std::string physicsNote;  ///< for example the names of the gamma models; may be empty
  bool built = false;

  /// Fills the tables for the materials that are in the geometry. Must be
  /// called during a run (physics tables built), from a worker thread or the
  /// only thread: the processes are objects of the calling thread.
  void Build();
};

#endif
