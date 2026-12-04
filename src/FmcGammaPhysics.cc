#include "fastmc/FmcGammaPhysics.hh"

#include "fastmc/FmcConfig.hh"

#include "G4EmCalculator.hh"
#include "G4EmParameters.hh"
#include "G4Exception.hh"
#include "G4Gamma.hh"
#include "G4Material.hh"
#include "G4MaterialCutsCouple.hh"
#include "G4ProductionCutsTable.hh"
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

// Elements for which an XCOM table is shipped (option /fastmc/gamma/xsec xcom).
const G4int kElementsWithXcom[] = {54};
}  // namespace

FmcGammaPhysics& FmcGammaPhysics::Instance()
{
  static FmcGammaPhysics instance;
  return instance;
}

void FmcGammaPhysics::Build(Source source)
{
  // The general gamma process hides the processes phot, compt, conv and Rayl:
  // their tables cannot be asked for by name, and the values of the models
  // differ from those of the tracking by 1 to 3 %.
  if (G4EmParameters::Instance()->GeneralProcessActive()) {
    G4Exception("FmcGammaPhysics::Build", "fastmc003", FatalException,
                "The general gamma process is active. fastmc needs the separate gamma processes: "
                "give /process/em/UseGeneralProcess false before /run/initialize.");
  }
  fSource = source;
  fLogEnergy.clear();
  fTables.clear();
  fCompton.clear();

  const G4int n = static_cast<G4int>(std::ceil((kLogMax - kLogMin) * kPerDecade)) + 1;
  for (G4int i = 0; i < n; ++i) fLogEnergy.push_back(kLogMin + static_cast<G4double>(i) / kPerDecade);

  for (G4int Z : kElementsWithXcom) {
    if (fXcom.count(Z) == 0) fXcom[Z] = std::make_unique<FmcXcomTable>(Z);
  }

  if (FmcConfig::Instance().doppler && !fDoppler) fDoppler = std::make_unique<FmcDoppler>();
  if (!FmcConfig::Instance().doppler) fDoppler.reset();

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
    table.rayl.reserve(n);
    // The value Geant4 uses in tracking (its own tables, where the process
    // has them), so that kernel and tracking attenuate identically. Where the
    // table has no value (below a threshold) the model is asked.
    bool inGeometry = false;
    const auto* couples = G4ProductionCutsTable::GetProductionCutsTable();
    for (std::size_t i = 0; i < couples->GetTableSize(); ++i) {
      const auto* couple = couples->GetMaterialCutsCouple(static_cast<G4int>(i));
      if (couple->GetMaterial() == material && couple->IsUsed()) inGeometry = true;
    }
    auto crossSection = [&](G4double energy, const char* process) {
      // A material that is not in the geometry is never on a ray: no table.
      // (Asking a model for it can fail in a worker thread: Penelope reads
      // its data for a new element only in the master thread.)
      if (!inGeometry) return 0.;
      G4double value = calculator.GetCrossSectionPerVolume(energy, gamma, process, material);
      if (value <= 0.) {
        value = calculator.ComputeCrossSectionPerVolume(energy, gamma, process, material);
      }
      return value;
    };
    for (G4double logE : fLogEnergy) {
      const G4double energy = std::pow(10., logE) * MeV;
      table.phot.push_back(crossSection(energy, "phot"));
      table.compt.push_back(crossSection(energy, "compt"));
      table.conv.push_back(crossSection(energy, "conv"));
      table.rayl.push_back(crossSection(energy, "Rayl"));
    }
    // A material of the geometry must have the Compton table of the tracking.
    if (inGeometry
        && calculator.GetCrossSectionPerVolume(1. * MeV, gamma, "compt", material) <= 0.
        && calculator.ComputeCrossSectionPerVolume(1. * MeV, gamma, "compt", material) > 0.) {
      G4ExceptionDescription message;
      message << "No Compton table of the tracking for material " << material->GetName()
              << ". fastmc needs the gamma processes phot, compt, conv of the physics list.";
      G4Exception("FmcGammaPhysics::Build", "fastmc004", FatalException, message);
    }
    // Compton sampler (Klein-Nishina times S(x) of G4EMLOW) for every element
    // that can hold a kernel interaction: the one element of a material in the geometry.
    if (inGeometry && material->GetNumberOfElements() == 1) {
      const G4int Z = material->GetElement(0)->GetZasInt();
      if (fCompton.count(Z) == 0) {
        const auto grid = FmcConfig::Instance().comptonPythonGrid ? FmcCompton::Grid::Python
                                                                   : FmcCompton::Grid::Accurate;
        fCompton[Z] = std::make_unique<FmcCompton>(Z, grid, 1e-3, 20., 50,
                                                   FmcConfig::Instance().scatteringFunction);
      }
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
    mu.pair = table.xcom->Pair(energyMeV) * perMassToPerLength;
  }
  else {
    mu.incoherent = TableValue(table.compt, energy);
    mu.pair = TableValue(table.conv, energy);
    mu.absorption = TableValue(table.phot, energy) + mu.pair;
  }
  return mu;
}

G4double FmcGammaPhysics::Rayleigh(const G4Material* material, G4double energy) const
{
  return TableValue(fTables[material->GetIndex()].rayl, energy);
}

const FmcCompton& FmcGammaPhysics::Compton(G4int Z) const
{
  const auto found = fCompton.find(Z);
  if (found == fCompton.end()) {
    G4ExceptionDescription message;
    message << "No Compton sampler for element Z = " << Z
            << ": it is built for materials of one element that are in the geometry.";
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
