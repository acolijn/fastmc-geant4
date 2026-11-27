// Step 1 test program for FmcCompton. Prints CSV records to standard output;
// tests/check_compton.py compares them with an independent numpy calculation.
//
// Records:
//   window,<grid>,<E>,<Tlow>,<Thigh>,<probability>
//   interp,<grid>,<E>,<Tlow>,<Thigh>,<tabulated>,<exact at E>
//   xs,<E>,<barn per atom>
//   hist,<grid>,<E>,<Tlow>,<Thigh>,<bin>,<edge low>,<edge high>,<count>
// Energies in MeV.

#include "fastmc/FmcCompton.hh"

#include <algorithm>
#include <cmath>
#include <iomanip>
#include <iostream>
#include <random>
#include <vector>

namespace
{
const double kInfinity = 1e30;

const char* Name(FmcCompton::Grid grid)
{
  return grid == FmcCompton::Grid::Accurate ? "accurate" : "python";
}

void Windows(const FmcCompton& compton)
{
  for (double energy : {0.2, 0.5, 1.0, 2.6}) {
    for (double high : {0.001, 0.005, 0.010, 0.050, 0.250}) {
      std::cout << "window," << Name(compton.GridType()) << "," << energy << ",0," << high << ","
                << compton.WindowProbability(energy, 0., high) << "\n";
    }
  }
}

void Interpolation(const FmcCompton& compton)
{
  const double windows[][2] = {{0., 0.010}, {0., 0.250}, {0.002, 0.050}};
  for (double energy : {0.137, 0.662, 1.173, 1.3325, 2.6145}) {
    for (const auto& window : windows) {
      std::cout << "interp," << Name(compton.GridType()) << "," << energy << "," << window[0]
                << "," << window[1] << ","
                << compton.WindowProbability(energy, window[0], window[1]) << ","
                << compton.WindowProbabilityExact(energy, window[0], window[1]) << "\n";
    }
  }
}

void Histogram(const FmcCompton& compton, double energy, double low, double high,
               std::mt19937_64& rng)
{
  const int nBins = 100;
  const long nSamples = 1000000;
  const double k = energy / FmcCompton::kElectronMass;
  const double maxDeposit = energy * 2. * k / (1. + 2. * k);
  const double edgeLow = std::max(low, 0.);
  const double edgeHigh = std::min(high, maxDeposit);
  const double width = (edgeHigh - edgeLow) / nBins;

  std::uniform_real_distribution<double> uniform(0., 1.);
  std::vector<long> counts(nBins, 0);
  for (long i = 0; i < nSamples; ++i) {
    const double t = compton.SampleOneMinusCos(energy, low, high, uniform(rng), uniform(rng));
    const double deposit = FmcCompton::DepositOfOneMinusCos(energy, t);
    const int bin = std::clamp(static_cast<int>((deposit - edgeLow) / width), 0, nBins - 1);
    ++counts[bin];
  }
  for (int bin = 0; bin < nBins; ++bin) {
    std::cout << "hist," << Name(compton.GridType()) << "," << energy << "," << low << ","
              << (high > 1e29 ? -1. : high) << "," << bin << "," << edgeLow + bin * width << ","
              << edgeLow + (bin + 1) * width << "," << counts[bin] << "\n";
  }
}
}  // namespace

int main()
{
  std::cout << std::setprecision(12);
  std::mt19937_64 rng(20201);

  for (auto grid : {FmcCompton::Grid::Accurate, FmcCompton::Grid::Python}) {
    const FmcCompton compton(54, grid);
    Windows(compton);
    Interpolation(compton);
    if (grid == FmcCompton::Grid::Accurate) {
      for (double energy : {0.02, 0.05, 0.1, 0.2, 0.5, 1.0, 2.0, 5.0, 10.0}) {
        std::cout << "xs," << energy << "," << compton.TotalXS(energy) << "\n";
      }
    }
    Histogram(compton, 0.2, 0., kInfinity, rng);
    Histogram(compton, 1.0, 0., kInfinity, rng);
    Histogram(compton, 2.6, 0., kInfinity, rng);
    Histogram(compton, 1.0, 0., 0.250, rng);
    Histogram(compton, 1.0, 0.002, 0.050, rng);
  }
  return 0;
}
