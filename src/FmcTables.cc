#include "fastmc/FmcTables.hh"

#include <algorithm>
#include <cstdlib>
#include <fstream>
#include <sstream>
#include <stdexcept>

#ifndef FASTMC_DATA_DIR
#  define FASTMC_DATA_DIR "data"
#endif

namespace fmc
{
double Interp(double x, const std::vector<double>& xs, const std::vector<double>& ys)
{
  if (x <= xs.front()) return ys.front();
  if (x >= xs.back()) return ys.back();
  // First grid point above x; with repeated grid values (absorption edges)
  // this selects the upper side of the edge, as numpy.interp does.
  const auto upper = std::upper_bound(xs.begin(), xs.end(), x);
  const std::size_t i = static_cast<std::size_t>(upper - xs.begin());
  const double x0 = xs[i - 1];
  const double x1 = xs[i];
  if (x1 <= x0) return ys[i];
  return ys[i - 1] + (ys[i] - ys[i - 1]) * (x - x0) / (x1 - x0);
}

std::string DataFile(const std::string& name)
{
  const char* env = std::getenv("FASTMC_DATA");
  const std::string directory = (env != nullptr && *env != '\0') ? env : FASTMC_DATA_DIR;
  return directory + "/" + name;
}
}  // namespace fmc

namespace
{
std::ifstream Open(const std::string& name)
{
  const std::string path = fmc::DataFile(name);
  std::ifstream in(path);
  if (!in) {
    throw std::runtime_error("fastmc: cannot open data file " + path
                             + " (set FASTMC_DATA to the fastmc data directory)");
  }
  return in;
}
}  // namespace

FmcScatteringFunction::FmcScatteringFunction(int Z) : fZ(Z)
{
  auto in = Open("hubbell_Z" + std::to_string(Z) + ".txt");
  std::string line;
  int lineNumber = 0;
  while (std::getline(in, line)) {
    if (++lineNumber <= 2) continue;  // header
    std::istringstream row(line);
    double x = 0., formFactor = 0., s = 0.;
    if (!(row >> x >> formFactor >> s)) continue;  // blank line
    fX.push_back(x);
    fS.push_back(s);
  }
  if (fX.size() < 2) throw std::runtime_error("fastmc: empty scattering function table");
}

FmcXcomTable::FmcXcomTable(int Z) : fZ(Z)
{
  auto in = Open("xcom_Z" + std::to_string(Z) + ".txt");
  std::string line;
  int lineNumber = 0;
  while (std::getline(in, line)) {
    if (++lineNumber <= 6) continue;  // header
    if (line.size() < 8) continue;  // blank line
    // The first 7 characters hold the absorption edge label, if any.
    std::istringstream row(line.substr(7));
    double v[8];
    bool ok = true;
    for (double& value : v) ok = ok && static_cast<bool>(row >> value);
    if (!ok) continue;
    fE.push_back(v[0]);
    fCoherent.push_back(v[1]);
    fIncoherent.push_back(v[2]);
    fPhoto.push_back(v[3]);
    fPair.push_back(v[4] + v[5]);
    fTotal.push_back(v[7]);
  }
  if (fE.size() < 2) throw std::runtime_error("fastmc: empty XCOM table");
}
