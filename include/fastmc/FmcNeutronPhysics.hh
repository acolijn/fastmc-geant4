#ifndef FASTMC_FMCNEUTRONPHYSICS_HH
#define FASTMC_FMCNEUTRONPHYSICS_HH

#include "G4ThreeVector.hh"
#include "G4TouchableHandle.hh"

#include <map>
#include <memory>
#include <string>
#include <vector>

class G4DynamicParticle;
class G4HadronicProcess;
class G4Material;
class G4ParticleDefinition;

/// Neutron physics used by the kernel, taken from the Geant4 physics list in
/// use: nothing is modelled here.
///
///   - Macroscopic cross-section per process (elastic, inelastic, capture, and
///     every other hadronic process of the neutron) from the cross-section
///     store of the process, the value the Geant4 tracking uses. Evaluated on
///     demand, not tabulated: the high-precision data have resonances.
///   - Final state of an interaction by a call of the PostStepDoIt of the real
///     process on a scratch track at the interaction point (spike B).
///
/// The hadronic processes are objects of one thread: one FmcNeutronPhysics per
/// thread. Energies and lengths in Geant4 units.
class FmcNeutronPhysics
{
  public:
    /// A particle that leaves an interaction.
    struct Particle
    {
      const G4ParticleDefinition* definition = nullptr;
      double energy = 0.;  ///< kinetic
      G4ThreeVector direction;
    };

    /// What an interaction makes.
    struct FinalState
    {
      bool hasNeutron = false;  ///< a neutron goes on (the incoming one, or the first made)
      double neutronEnergy = 0.;
      G4ThreeVector neutronDirection;
      double local = 0.;  ///< energy left at the point: nuclei, light ions, local deposit
      double localRecoil = 0.;  ///< the part of local carried by nuclei with Z > 2
      int recoilZ = 0;  ///< heaviest nucleus made
      int recoilA = 0;
      std::vector<Particle> others;  ///< gammas, electrons, positrons, further neutrons
    };

    FmcNeutronPhysics();
    ~FmcNeutronPhysics();

    std::size_t NumberOfProcesses() const { return fProcesses.size(); }
    const std::string& ProcessName(std::size_t process) const { return fNames[process]; }
    /// Index of the process with this name (hadElastic, neutronInelastic, nCapture); -1 if absent.
    int FindProcess(const std::string& name) const;

    /// Macroscopic cross-section of every process (1/length), and their sum.
    const std::vector<double>& Sigma(const G4Material* material, double energy);
    double Total(const G4Material* material, double energy);

    /// Samples the final state of the process for a neutron of this energy and
    /// direction at the point given by the touchable.
    void Interact(std::size_t process, double energy, const G4ThreeVector& position,
                  const G4ThreeVector& direction, const G4TouchableHandle& touchable,
                  FinalState& state);

  private:
    struct Cached
    {
      std::vector<double> sigma;
      double total = 0.;
    };
    const Cached& Evaluate(const G4Material* material, double energy);

    std::vector<G4HadronicProcess*> fProcesses;  ///< of this thread; not owned
    std::vector<std::string> fNames;
    std::unique_ptr<G4DynamicParticle> fNeutron;
    double fCacheEnergy = -1.;
    std::map<const G4Material*, Cached> fCache;  ///< for fCacheEnergy
};

#endif
