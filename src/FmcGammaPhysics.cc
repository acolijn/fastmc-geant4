#include "fastmc/FmcGammaPhysics.hh"

#include "fastmc/FmcConfig.hh"

#include "G4EmCalculator.hh"
#include "G4Exception.hh"
#include "G4Gamma.hh"
#include "G4Material.hh"
#include "G4SystemOfUnits.hh"

#include <algorithm>
#include <cmath>
#include <fstream>
#include <stdexcept>

namespace
{
// Energy grid of the Geant4 tables: 1 keV to 20 MeV, 200 points per decade.
// Absorption edges are resolved to within one grid step (1.2 percent in energy).
const G4double kLogMin = -3.;
const G4double kLogMax = std::log10(20.);
const G4int kPerDecade = 200;

// Elements for which a scattering function and an XCOM table are shipped.
const G4int kElementsWithData[] = {54};
}  // namespace

FmcGammaPhysics& FmcGammaPhysics::Instance()
{
  static FmcGammaPhysics instance;
  return instance;
}

void FmcGammaPhysics::Build(Source source)
{
  fSource = source;
  fLogEnergy.clear();
  fTables.clear();

  const G4int n = static_cast<G4int>(std::ceil((kLogMax - kLogMin) * kPerDecade)) + 1;
  for (G4int i = 0; i < n; ++i) fLogEnergy.push_back(kLogMin + static_cast<G4double>(i) / kPerDecade);

  for (G4int Z : kElementsWithData) {
    if (fXcom.count(Z) == 0) fXcom[Z] = std::make_unique<FmcXcomTable>(Z);
    if (fCompton.count(Z) == 0) {
      const auto grid = FmcConfig::Instance().comptonPythonGrid ? FmcCompton::Grid::Python
                                                                 : FmcCompton::Grid::Accurate;
      fCompton[Z] = std::make_unique<FmcCompton>(Z, grid);
    }
  }

  G4EmCalculator calculator;
  const auto* gamma = G4Gamma::Definition();
  const auto* materials = G4Material::GetMaterialTable();
  fTables.resize(materials->size());
  for (const auto* material : *materials) {
    auto& table = fTables[material->GetIndex()];
    table.density = material->GetDensity();
    if (material->GetNumberOfElements() == 1) {
      const auto found = fXcom.find(material->GetElement(0)->GetZasInt());
      if (found != fXcom.end()) table.xcom = found->second.get();
    }
    table.phot.reserve(n);
    table.compt.reserve(n);
    table.conv.reserve(n);
    for (G4double logE : fLogEnergy) {
      const G4double energy = std::pow(10., logE) * MeV;
      table.phot.push_back(calculator.ComputeCrossSectionPerVolume(energy, gamma, "phot", material));
      table.compt.push_back(
        calculator.ComputeCrossSectionPerVolume(energy, gamma, "compt", material));
      table.conv.push_back(calculator.ComputeCrossSectionPerVolume(energy, gamma, "conv", material));
    }
  }
  fBuilt = true;
}

G4double FmcGammaPhysics::TableValue(const std::vector<G4double>& values, G4double energy) const
{
  const G4double logE = std::log10(energy / MeV);
  if (logE <= fLogEnergy.front()) return values.front();
  if (logE >= fLogEnergy.back()) return values.back();
  const G4double position = (logE - kLogMin) * kPerDecade;
  const std::size_t i = std::min(static_cast<std::size_t>(position), values.size() - 2);
  const G4double fraction = position - static_cast<G4double>(i);
  return values[i] + (values[i + 1] - values[i]) * fraction;
}

FmcGammaPhysics::Mu FmcGammaPhysics::Attenuation(const G4Material* material,
                                                 G4double energy) const
{
  const auto& table = fTables[material->GetIndex()];
  Mu mu;
  if (fSource == Source::Xcom && table.xcom != nullptr) {
    // cm2/g times density, as in the Python code.
    const G4double perMassToPerLength = table.density / (g / cm3) / cm;
    const G4double energyMeV = energy / MeV;
    const G4double incoherent = table.xcom->Incoherent(energyMeV);
    mu.incoherent = incoherent * perMassToPerLength;
    mu.absorption = (table.xcom->TotalNoCoherent(energyMeV) - incoherent) * perMassToPerLength;
  }
  else {
    mu.incoherent = TableValue(table.compt, energy);
    mu.absorption = TableValue(table.phot, energy) + TableValue(table.conv, energy);
  }
  return mu;
}

const FmcCompton& FmcGammaPhysics::Compton(G4int Z) const
{
  const auto found = fCompton.find(Z);
  if (found == fCompton.end()) {
    G4ExceptionDescription message;
    message << "No scattering function table for element Z = " << Z
            << ". The fiducial volume material must consist of elements with a table "
               "data/hubbell_Z<Z>.txt.";
    G4Exception("FmcGammaPhysics::Compton", "fastmc001", FatalException, message);
  }
  return *found->second;
}

void FmcGammaPhysics::Dump(const G4String& materialName, const G4String& fileName) const
{
  const auto* material = G4Material::GetMaterial(materialName, false);
  if (material == nullptr) {
    G4ExceptionDescription message;
    message << "Material " << materialName << " not found.";
    G4Exception("FmcGammaPhysics::Dump", "fastmc002", JustWarning, message);
    return;
  }
  const auto& table = fTables[material->GetIndex()];
  const G4double perMassToPerLength = table.density / (g / cm3) / cm;

  std::ofstream out(fileName);
  out << "# material " << materialName << ", density " << table.density / (g / cm3) << " g/cm3\n"
      << "# attenuation coefficients in 1/cm; xcom columns are -1 if no table is available\n"
      << "energy_MeV,g4_phot,g4_compt,g4_conv,xcom_phot,xcom_incoherent,xcom_pair,"
         "xcom_total_no_coherent,xcom_coherent\n";
  out.precision(8);
  for (std::size_t i = 0; i < fLogEnergy.size(); ++i) {
    const G4double energyMeV = std::pow(10., fLogEnergy[i]);
    out << energyMeV << "," << table.phot[i] * cm << "," << table.compt[i] * cm << ","
        << table.conv[i] * cm;
    if (table.xcom != nullptr) {
      const G4double scale = perMassToPerLength * cm;
      out << "," << table.xcom->Photoelectric(energyMeV) * scale << ","
          << table.xcom->Incoherent(energyMeV) * scale << "," << table.xcom->Pair(energyMeV) * scale
          << "," << table.xcom->TotalNoCoherent(energyMeV) * scale << ","
          << table.xcom->Coherent(energyMeV) * scale;
    }
    else {
      out << ",-1,-1,-1,-1,-1";
    }
    out << "\n";
  }
  G4cout << "fastmc: attenuation of " << materialName << " written to " << fileName << G4endl;
}
