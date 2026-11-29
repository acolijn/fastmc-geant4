#include "fastmc/FmcPhysicsTables.hh"

#include "G4CrossSectionDataStore.hh"
#include "G4DynamicParticle.hh"
#include "G4EmCalculator.hh"
#include "G4Gamma.hh"
#include "G4HadronicProcess.hh"
#include "G4Material.hh"
#include "G4MaterialCutsCouple.hh"
#include "G4Neutron.hh"
#include "G4ProcessManager.hh"
#include "G4ProductionCutsTable.hh"
#include "G4SystemOfUnits.hh"
#include "Randomize.hh"

#include <cmath>

namespace
{
// Gammas: 1 keV to 20 MeV, 200 points per decade (one step is 1.2 % in energy).
const double kGammaLogMin = -3.;
const double kGammaLogMax = std::log10(20.);
const int kGammaPerDecade = 200;
// Neutrons: 1 meV to 20 MeV, 100 points per decade.
const double kNeutronLogMin = -9.;
const double kNeutronLogMax = std::log10(20.);
const int kNeutronPerDecade = 100;

std::vector<double> Grid(double logMin, double logMax, int perDecade)
{
  std::vector<double> energies;
  const int n = static_cast<int>(std::ceil((logMax - logMin) * perDecade)) + 1;
  for (int i = 0; i < n; ++i) {
    energies.push_back(std::pow(10., logMin + static_cast<double>(i) / perDecade));
  }
  return energies;
}

// The materials that are in the geometry.
std::vector<const G4Material*> UsedMaterials()
{
  std::vector<const G4Material*> materials;
  const auto* couples = G4ProductionCutsTable::GetProductionCutsTable();
  for (std::size_t i = 0; i < couples->GetTableSize(); ++i) {
    const auto* couple = couples->GetMaterialCutsCouple(static_cast<G4int>(i));
    if (!couple->IsUsed()) continue;
    const auto* material = couple->GetMaterial();
    bool known = false;
    for (const auto* m : materials) known = known || m == material;
    if (!known) materials.push_back(material);
  }
  return materials;
}
}  // namespace

void FmcPhysicsTables::Build()
{
  gamma = Particle();
  neutron = Particle();
  const auto materials = UsedMaterials();

  // The high-precision neutron cross-sections at low energy are averaged over
  // the thermal motion of the target with random numbers. A private random
  // engine with a fixed seed is used for the tables: the random sequence of
  // the run is not touched, and the tables are the same in every run.
  auto* runEngine = G4Random::getTheEngine();
  CLHEP::HepJamesRandom tableEngine(20261129);
  G4Random::setTheEngine(&tableEngine);

  // Gammas.
  gamma.energy = Grid(kGammaLogMin, kGammaLogMax, kGammaPerDecade);
  G4EmCalculator calculator;
  const char* gammaProcesses[] = {"phot", "compt", "conv", "Rayl"};
  for (const auto* material : materials) {
    Material entry;
    entry.name = material->GetName();
    entry.density = material->GetDensity() / (g / cm3);
    for (const char* process : gammaProcesses) {
      Curve curve;
      curve.process = process;
      curve.value.reserve(gamma.energy.size());
      for (double energy : gamma.energy) {
        const double value = calculator.GetCrossSectionPerVolume(
          energy * MeV, G4Gamma::Definition(), process, material);
        curve.value.push_back(value > 0. ? value * cm : 0.);
      }
      entry.curves.push_back(std::move(curve));
    }
    gamma.materials.push_back(std::move(entry));
  }

  // Neutrons: every hadronic process of the neutron in this thread.
  std::vector<G4HadronicProcess*> processes;
  if (auto* manager = G4Neutron::Definition()->GetProcessManager()) {
    auto* list = manager->GetProcessList();
    for (std::size_t i = 0; i < list->size(); ++i) {
      if (auto* process = dynamic_cast<G4HadronicProcess*>((*list)[i])) {
        processes.push_back(process);
      }
    }
  }
  if (!processes.empty()) {
    neutron.energy = Grid(kNeutronLogMin, kNeutronLogMax, kNeutronPerDecade);
    G4DynamicParticle particle(G4Neutron::Definition(), G4ThreeVector(0., 0., 1.), 1. * MeV);
    for (const auto* material : materials) {
      Material entry;
      entry.name = material->GetName();
      entry.density = material->GetDensity() / (g / cm3);
      for (auto* process : processes) {
        Curve curve;
        curve.process = process->GetProcessName();
        curve.value.reserve(neutron.energy.size());
        for (double energy : neutron.energy) {
          particle.SetKineticEnergy(energy * MeV);
          const double value =
            process->GetCrossSectionDataStore()->ComputeCrossSection(&particle, material);
          curve.value.push_back(value > 0. ? value * cm : 0.);
        }
        entry.curves.push_back(std::move(curve));
      }
      neutron.materials.push_back(std::move(entry));
    }
  }
  G4Random::setTheEngine(runEngine);
  built = true;
}
