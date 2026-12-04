#ifndef FASTMC_FMCGAMMAPHYSICS_HH
#define FASTMC_FMCGAMMAPHYSICS_HH

#include "fastmc/FmcCompton.hh"
#include "fastmc/FmcDoppler.hh"
#include "fastmc/FmcTables.hh"

#include "globals.hh"

#include <map>
#include <memory>
#include <vector>

class G4Material;

/// Gamma physics used by the kernel: attenuation coefficients per material and
/// the Compton sampling per element.
///
/// As in the Python FastMC code, the attenuation is the total without coherent
/// (Rayleigh) scattering, split into
///   incoherent : Compton scattering
///   absorption : photoelectric effect plus pair production (treated as full absorption)
///
/// Sources of the attenuation coefficients:
///   Geant4 : G4EmCalculator, processes phot, compt, conv of the physics list in use
///   Xcom   : NIST XCOM table shipped with fastmc, for materials made of one
///            element with a table (xenon); other materials fall back to Geant4
///
/// Build() must be called once in the Idle state (physics initialised) before
/// the run. Afterwards the object is read-only and shared between threads.
/// Energies and lengths are in Geant4 units.
class FmcGammaPhysics
{
  public:
    enum class Source
    {
      Geant4,
      Xcom
    };

    /// Attenuation coefficients in 1/length.
    struct Mu
    {
      G4double incoherent = 0.;
      G4double absorption = 0.;  ///< photoelectric effect plus pair production
      G4double pair = 0.;  ///< the pair production part of absorption
      G4double Total() const { return incoherent + absorption; }
    };

    static FmcGammaPhysics& Instance();

    void Build(Source source);
    G4bool IsBuilt() const { return fBuilt; }
    G4int BuiltForRun() const { return fRunId; }
    void SetBuiltForRun(G4int run) { fRunId = run; }
    Source GetSource() const { return fSource; }

    Mu Attenuation(const G4Material* material, G4double energy) const;

    /// Attenuation coefficient of Rayleigh scattering (1/length), from the
    /// tables of the Geant4 physics list for both sources. Not part of
    /// Attenuation(): Rayleigh scattering leaves no deposit and is followed,
    /// not forced (/fastmc/gamma/rayleigh).
    G4double Rayleigh(const G4Material* material, G4double energy) const;

    /// Compton sampling for an element (S(x) from G4EMLOW), built for the
    /// element of every one-element material in the geometry. Throws otherwise.
    const FmcCompton& Compton(G4int Z) const;

    /// Shell binding and Doppler broadening; nullptr unless /fastmc/gamma/doppler is true.
    const FmcDoppler* Doppler() const { return fDoppler.get(); }

    /// Write the attenuation coefficients of a material to a CSV file:
    /// Geant4 per process and, if available, XCOM. For checks and plots.
    void Dump(const G4String& materialName, const G4String& fileName) const;

  private:
    FmcGammaPhysics() = default;

    struct MaterialTable
    {
      std::vector<G4double> phot, compt, conv, rayl;  ///< 1/length on the energy grid
      const FmcXcomTable* xcom = nullptr;  ///< set for single-element materials with a table
      G4double density = 0.;
    };

    G4double TableValue(const std::vector<G4double>& values, G4double energy) const;

    G4bool fBuilt = false;
    G4int fRunId = -1;
    Source fSource = Source::Geant4;
    std::vector<G4double> fLogEnergy;  ///< log10(E/MeV) of the grid
    std::vector<MaterialTable> fTables;  ///< by material index
    std::map<G4int, std::unique_ptr<FmcXcomTable>> fXcom;
    mutable std::map<G4int, std::unique_ptr<FmcCompton>> fCompton;
    std::unique_ptr<FmcDoppler> fDoppler;
};

#endif
