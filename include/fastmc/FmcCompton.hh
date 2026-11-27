#ifndef FASTMC_FMCCOMPTON_HH
#define FASTMC_FMCCOMPTON_HH

#include "fastmc/FmcTables.hh"

#include <vector>

/// Compton scattering on bound electrons of one element: Klein-Nishina cross
/// section times the incoherent scattering function S(x, Z).
///
///   dsigma/dOmega = r_e^2/2 * P^2 (P + 1/P - sin^2 theta) * S(x, Z)
///   P = E'/E = 1 / (1 + k (1 - cos theta)),  k = E / m_e c^2
///   x = sin(theta/2) / lambda
///
/// This is the physics of the Python FastMC code (physics.py: KleinNishina,
/// do_compton, calculate_cost_min). The class gives the probability that the
/// energy deposit T = E - E' falls in a window, and samples the scattering
/// angle restricted to that window.
///
/// Energies are in MeV. The class does not depend on Geant4. After
/// construction it is read-only and can be shared between threads.
class FmcCompton
{
  public:
    /// Angular grid on which the cumulative distribution is tabulated.
    enum class Grid
    {
      /// Logarithmic in 1 - cos(theta). Resolves the forward peak, needed for
      /// keV energy deposits of MeV gammas.
      Accurate,
      /// 10001 points uniform in cos(theta), discrete cumulative sum: the
      /// numerical procedure of the Python code, for one-to-one comparison.
      Python
    };

    static constexpr double kElectronMass = 0.5109989461;  ///< MeV, value of the Python code
    static constexpr double kRe2 = 0.07940775;  ///< classical electron radius squared, barn

    /// useScatteringFunction false: free Klein-Nishina, S(x) replaced by Z.
    explicit FmcCompton(int Z, Grid grid = Grid::Accurate, double eMin = 1e-3, double eMax = 20.,
                        int tablesPerDecade = 50, bool useScatteringFunction = true);

    int Z() const { return fScattering.Z(); }
    Grid GridType() const { return fGrid; }

    /// 1 - cos(theta) for a deposit T at photon energy E, limited to [0, 2].
    static double OneMinusCosOfDeposit(double energy, double deposit);
    /// Deposit T for 1 - cos(theta) = t.
    static double DepositOfOneMinusCos(double energy, double t);

    /// Differential cross-section in barn/steradian per atom, as a function of t = 1 - cos(theta).
    double DifferentialXS(double energy, double t) const;
    /// Cross-section per atom in barn, integrated over all angles.
    double TotalXS(double energy) const;

    /// Probability that the deposit of one scatter lies in [tLow, tHigh] (MeV).
    double WindowProbability(double energy, double depositLow, double depositHigh) const;

    /// Sample t = 1 - cos(theta) with the deposit restricted to [depositLow,
    /// depositHigh]. u1 and u2 are independent uniform random numbers in [0, 1).
    /// The weight to apply is WindowProbability(...).
    double SampleOneMinusCos(double energy, double depositLow, double depositHigh, double u1,
                             double u2) const;

    /// The same quantities without interpolation in energy: the table is built
    /// at exactly this energy. Slow; for tests.
    double WindowProbabilityExact(double energy, double depositLow, double depositHigh) const;

  private:
    struct Table
    {
      std::vector<double> cdf;  ///< cumulative distribution on the abscissa grid
      double total = 0.;  ///< cross-section in barn (Accurate grid only)
    };

    Table BuildTable(double energy) const;
    /// Cumulative values [low, high] of the window in one table.
    void WindowLimits(const Table& table, double energy, double depositLow, double depositHigh,
                      double& low, double& high) const;
    /// Tables around an energy and the interpolation fraction.
    void Locate(double energy, std::size_t& index, double& fraction) const;

    FmcScatteringFunction fScattering;
    bool fUseScatteringFunction = true;
    Grid fGrid;
    std::vector<double> fAbscissa;  ///< t = 1 - cos (Accurate) or cos (Python), increasing
    std::vector<double> fLogEnergy;  ///< log10 of the table energies
    std::vector<Table> fTables;
};

#endif
