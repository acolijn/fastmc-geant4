#ifndef FASTMC_FMCTABLES_HH
#define FASTMC_FMCTABLES_HH

#include <string>
#include <vector>

/// Small numerical helpers and data tables. No Geant4 dependence.
namespace fmc
{
/// Linear interpolation of y(x) on an increasing grid, constant outside the
/// grid. Same behaviour as numpy.interp.
double Interp(double x, const std::vector<double>& xs, const std::vector<double>& ys);

/// Full path of a file in the fastmc data directory. The directory is taken
/// from the environment variable FASTMC_DATA, or else from the source tree
/// the library was built from.
std::string DataFile(const std::string& name);
}  // namespace fmc

/// Incoherent scattering function S(x, Z) of Hubbell et al., J. Phys. Chem.
/// Ref. Data 4 (1975) 471, for one element. x = sin(theta/2) / lambda in 1/Angstrom.
class FmcScatteringFunction
{
  public:
    /// Read data/hubbell_Z<Z>.txt (columns x, F, S; two header lines).
    explicit FmcScatteringFunction(int Z);

    int Z() const { return fZ; }
    /// S(x), linear interpolation as in the Python reference code.
    double S(double x) const { return fmc::Interp(x, fX, fS); }

  private:
    int fZ;
    std::vector<double> fX, fS;
};

/// NIST XCOM photon cross-sections of one element, in cm2/g, as a function of
/// the photon energy in MeV. Linear interpolation as in the Python reference.
class FmcXcomTable
{
  public:
    /// Read data/xcom_Z<Z>.txt (XCOM text output with absorption edges).
    explicit FmcXcomTable(int Z);

    int Z() const { return fZ; }
    double Coherent(double energyMeV) const { return fmc::Interp(energyMeV, fE, fCoherent); }
    double Incoherent(double energyMeV) const { return fmc::Interp(energyMeV, fE, fIncoherent); }
    double Photoelectric(double energyMeV) const { return fmc::Interp(energyMeV, fE, fPhoto); }
    double Pair(double energyMeV) const { return fmc::Interp(energyMeV, fE, fPair); }
    /// Total attenuation without coherent scattering ("att" in the Python code).
    double TotalNoCoherent(double energyMeV) const { return fmc::Interp(energyMeV, fE, fTotal); }

  private:
    int fZ;
    std::vector<double> fE, fCoherent, fIncoherent, fPhoto, fPair, fTotal;
};

#endif
