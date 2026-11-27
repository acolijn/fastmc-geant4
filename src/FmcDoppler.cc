#include "fastmc/FmcDoppler.hh"

#include "G4DopplerProfile.hh"
#include "G4PhysicalConstants.hh"
#include "G4ShellData.hh"
#include "G4SystemOfUnits.hh"
#include "Randomize.hh"

#include <algorithm>
#include <cmath>

FmcDoppler::FmcDoppler()
{
  fShells = std::make_unique<G4ShellData>();
  fShells->SetOccupancyData();
  fShells->LoadData("/doppler/shell-doppler");
  fProfiles = std::make_unique<G4DopplerProfile>();
}

FmcDoppler::~FmcDoppler() = default;

double FmcDoppler::Margin(double deposit)
{
  if (deposit <= 0.) return 0.;
  const double pMax = kMaxMomentum * fine_structure_const;  // in units of m_e c
  return std::max(2. * keV, std::sqrt(2. * electron_mass_c2 * deposit) * pMax);
}

double FmcDoppler::Deposit(int Z, double energy, double t, double* binding) const
{
  const double e0m = energy / electron_mass_c2;
  const double cosTheta = 1. - t;
  const int maxIterations = 1000000;

  double photonEnergy = 0.;
  double eMax = 0.;
  double shellBinding = 0.;
  int iteration = 0;
  do {
    ++iteration;
    const int shell = fShells->SelectRandomShell(Z);
    shellBinding = fShells->BindingEnergy(Z, shell);
    eMax = energy - shellBinding;

    // Momentum of the electron along the scattering vector, in units of m_e c.
    const double pDoppler = fProfiles->RandomSelectMomentum(Z, shell) * fine_structure_const;
    const double pDoppler2 = pDoppler * pDoppler;
    const double var2 = 1. + t * e0m;
    const double var3 = var2 * var2 - pDoppler2;
    const double var4 = var2 - pDoppler2 * cosTheta;
    const double var = var4 * var4 - var3 + pDoppler2 * var3;
    if (var > 0.) {
      const double root = std::sqrt(var);
      const double scale = energy / var3;
      // The electron moves towards or away from the photon with equal probability.
      photonEnergy = (G4UniformRand() < 0.5 ? var4 - root : var4 + root) * scale;
    }
    else {
      photonEnergy = -1.;
    }
  } while (iteration <= maxIterations && photonEnergy > eMax);

  if (iteration >= maxIterations) {
    // No shell can take the deposit: free electron at rest.
    if (binding != nullptr) *binding = 0.;
    return energy * e0m * t / (1. + e0m * t);
  }
  if (binding != nullptr) *binding = shellBinding;
  return energy - std::max(photonEnergy, 0.);
}
