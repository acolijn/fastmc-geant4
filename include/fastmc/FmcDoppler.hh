#ifndef FASTMC_FMCDOPPLER_HH
#define FASTMC_FMCDOPPLER_HH

#include <memory>

class G4DopplerProfile;
class G4ShellData;

/// Shell binding and Doppler broadening in Compton scattering (step 5a).
///
/// The kernel fixes the deposit by the scattering angle, as for a free
/// electron at rest. A bound electron moves, and a shell takes part only if
/// the deposit exceeds its binding energy. Given the scattering angle (drawn
/// from Klein-Nishina x S(x), unchanged), this class draws the deposit:
///
///   1. a shell, in proportion to its number of electrons;
///   2. the momentum p_z of the electron along the scattering vector, from the
///      Compton profile of that shell;
///   3. the energy E' of the scattered photon from the angle and p_z;
///   4. if E' is above E - (binding energy of the shell), start again.
///
/// This is the procedure of G4LivermoreComptonModel (impulse approximation),
/// with the same data: shell occupancies, binding energies and Compton
/// profiles of Biggs et al. from the Geant4 data set G4EMLOW. The deposit
/// E - E' includes the binding energy.
///
/// Read-only after construction; shared between threads.
class FmcDoppler
{
  public:
    FmcDoppler();
    ~FmcDoppler();

    /// Deposit for a photon of the given energy scattered by 1 - cos(theta) = t.
    /// binding, if given, receives the binding energy of the shell that was hit.
    double Deposit(int Z, double energy, double t, double* binding = nullptr) const;

    /// Largest shift of the deposit by the electron momentum that is taken
    /// into account when a deposit limit is turned into an angle limit:
    /// momentum transfer of a deposit T times kMaxMomentum, over m_e.
    static double Margin(double deposit);

    /// Electron momenta above this value (atomic units) are neglected in
    /// Margin(). Only K-shell electrons of heavy elements reach it.
    static constexpr double kMaxMomentum = 30.;

  private:
    std::unique_ptr<G4ShellData> fShells;
    std::unique_ptr<G4DopplerProfile> fProfiles;
};

#endif
