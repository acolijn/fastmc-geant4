#include "fastmc/FmcCompton.hh"

#include <algorithm>
#include <cmath>

namespace
{
const double kTwoPi = 6.283185307179586;
// x = sin(theta/2)/lambda = 2 k sqrt((1 - cos)/2) * 20.60774 per Angstrom (Hubbell 1975).
const double kXFactor = 20.60774;

// Accurate grid: t = 1 - cos(theta), 0 and then logarithmic from kTMin to 2.
const double kTMin = 1e-12;
const int kAccuratePoints = 3000;
// Python grid: numpy.linspace(-1, 1, 10001).
const int kPythonPoints = 10001;

// Inverse of a tabulated cumulative distribution: abscissa at which cdf = u.
double Invert(double u, const std::vector<double>& cdf, const std::vector<double>& abscissa)
{
  return fmc::Interp(u, cdf, abscissa);
}
}  // namespace

FmcCompton::FmcCompton(int Z, Grid grid, double eMin, double eMax, int tablesPerDecade,
                       bool useScatteringFunction)
  : fScattering(Z), fUseScatteringFunction(useScatteringFunction), fGrid(grid)
{
  if (fGrid == Grid::Accurate) {
    fAbscissa.reserve(kAccuratePoints + 1);
    fAbscissa.push_back(0.);
    const double logMin = std::log10(kTMin);
    const double logMax = std::log10(2.);
    for (int i = 0; i < kAccuratePoints; ++i) {
      fAbscissa.push_back(std::pow(10., logMin + (logMax - logMin) * i / (kAccuratePoints - 1)));
    }
    fAbscissa.back() = 2.;
  }
  else {
    fAbscissa.reserve(kPythonPoints);
    for (int i = 0; i < kPythonPoints; ++i) {
      fAbscissa.push_back(-1. + 2. * i / (kPythonPoints - 1));
    }
  }

  const double logMin = std::log10(eMin);
  const double logMax = std::log10(eMax);
  const int n = static_cast<int>(std::ceil((logMax - logMin) * tablesPerDecade)) + 1;
  fLogEnergy.reserve(n);
  fTables.reserve(n);
  for (int i = 0; i < n; ++i) {
    const double logE = logMin + static_cast<double>(i) / tablesPerDecade;
    fLogEnergy.push_back(logE);
    fTables.push_back(BuildTable(std::pow(10., logE)));
  }
}

double FmcCompton::OneMinusCosOfDeposit(double energy, double deposit)
{
  if (deposit <= 0.) return 0.;
  if (deposit >= energy) return 2.;
  const double t = kElectronMass * (1. / (energy - deposit) - 1. / energy);
  return std::min(t, 2.);
}

double FmcCompton::DepositOfOneMinusCos(double energy, double t)
{
  const double kt = energy / kElectronMass * t;
  return energy * kt / (1. + kt);
}

double FmcCompton::DifferentialXS(double energy, double t) const
{
  const double k = energy / kElectronMass;
  const double ff = 1. + k * t;
  const double cosTheta = 1. - t;
  const double kleinNishina =
    kRe2 * (1. + cosTheta * cosTheta + k * k * t * t / ff) / (ff * ff) / 2.;
  const double x = 2. * k * std::sqrt(t / 2.) * kXFactor;
  return kleinNishina * (fUseScatteringFunction ? fScattering.S(x) : fScattering.Z());
}

FmcCompton::Table FmcCompton::BuildTable(double energy) const
{
  Table table;
  const std::size_t n = fAbscissa.size();
  table.cdf.resize(n);

  if (fGrid == Grid::Accurate) {
    // Trapezoidal integral in t from 0.
    table.cdf[0] = 0.;
    double previous = DifferentialXS(energy, 0.);
    for (std::size_t i = 1; i < n; ++i) {
      const double current = DifferentialXS(energy, fAbscissa[i]);
      table.cdf[i] =
        table.cdf[i - 1] + 0.5 * (previous + current) * (fAbscissa[i] - fAbscissa[i - 1]);
      previous = current;
    }
    table.total = kTwoPi * table.cdf.back();
  }
  else {
    // dsigma.cumsum() / dsigma.sum() on the uniform cos(theta) grid.
    double sum = 0.;
    for (std::size_t i = 0; i < n; ++i) {
      sum += DifferentialXS(energy, 1. - fAbscissa[i]);
      table.cdf[i] = sum;
    }
    table.total = kTwoPi * sum * 2. / (kPythonPoints - 1);
  }

  const double norm = table.cdf.back();
  for (double& value : table.cdf) value /= norm;
  return table;
}

void FmcCompton::WindowLimits(const Table& table, double energy, double depositLow,
                              double depositHigh, double& low, double& high) const
{
  const double tLow = OneMinusCosOfDeposit(energy, depositLow);
  const double tHigh = OneMinusCosOfDeposit(energy, depositHigh);
  if (fGrid == Grid::Accurate) {
    low = fmc::Interp(tLow, fAbscissa, table.cdf);
    high = fmc::Interp(tHigh, fAbscissa, table.cdf);
  }
  else {
    // Cumulative distribution in cos(theta): a large deposit is a small cosine.
    low = fmc::Interp(1. - tHigh, fAbscissa, table.cdf);
    high = fmc::Interp(1. - tLow, fAbscissa, table.cdf);
  }
  if (high < low) high = low;
}

void FmcCompton::Locate(double energy, std::size_t& index, double& fraction) const
{
  const double logE = std::log10(energy);
  if (logE <= fLogEnergy.front()) {
    index = 0;
    fraction = 0.;
    return;
  }
  if (logE >= fLogEnergy.back()) {
    index = fLogEnergy.size() - 2;
    fraction = 1.;
    return;
  }
  const double step = fLogEnergy[1] - fLogEnergy[0];
  index = std::min(static_cast<std::size_t>((logE - fLogEnergy.front()) / step),
                   fLogEnergy.size() - 2);
  fraction = (logE - fLogEnergy[index]) / step;
}

double FmcCompton::TotalXS(double energy) const
{
  std::size_t i = 0;
  double f = 0.;
  Locate(energy, i, f);
  return (1. - f) * fTables[i].total + f * fTables[i + 1].total;
}

double FmcCompton::WindowProbability(double energy, double depositLow, double depositHigh) const
{
  std::size_t i = 0;
  double f = 0.;
  Locate(energy, i, f);
  double low0, high0, low1, high1;
  WindowLimits(fTables[i], energy, depositLow, depositHigh, low0, high0);
  WindowLimits(fTables[i + 1], energy, depositLow, depositHigh, low1, high1);
  return (1. - f) * (high0 - low0) + f * (high1 - low1);
}

double FmcCompton::SampleOneMinusCos(double energy, double depositLow, double depositHigh,
                                     double u1, double u2) const
{
  std::size_t i = 0;
  double f = 0.;
  Locate(energy, i, f);
  double low0, high0, low1, high1;
  WindowLimits(fTables[i], energy, depositLow, depositHigh, low0, high0);
  WindowLimits(fTables[i + 1], energy, depositLow, depositHigh, low1, high1);

  // The distribution at this energy is the mixture of the two neighbouring
  // tables. Choose one of them in proportion to its share of the window.
  const double w0 = (1. - f) * (high0 - low0);
  const double w1 = f * (high1 - low1);
  const bool useUpper = u1 * (w0 + w1) >= w0;
  const Table& table = useUpper ? fTables[i + 1] : fTables[i];
  const double low = useUpper ? low1 : low0;
  const double high = useUpper ? high1 : high0;

  const double abscissa = Invert(low + u2 * (high - low), table.cdf, fAbscissa);
  return fGrid == Grid::Accurate ? abscissa : 1. - abscissa;
}

double FmcCompton::WindowProbabilityExact(double energy, double depositLow,
                                          double depositHigh) const
{
  const Table table = BuildTable(energy);
  double low, high;
  WindowLimits(table, energy, depositLow, depositHigh, low, high);
  return high - low;
}
