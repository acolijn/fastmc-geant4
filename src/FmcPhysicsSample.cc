#include "fastmc/FmcPhysicsSample.hh"

#include "G4CrossSectionDataStore.hh"
#include "G4DynamicParticle.hh"
#include "G4Exception.hh"
#include "G4Gamma.hh"
#include "G4HadronicProcess.hh"
#include "G4LogicalVolume.hh"
#include "G4Material.hh"
#include "G4Neutron.hh"
#include "G4PhysicalVolumeStore.hh"
#include "G4VPhysicalVolume.hh"
#include "G4ParticleChange.hh"
#include "G4ProcessManager.hh"
#include "G4Step.hh"
#include "G4SystemOfUnits.hh"
#include "G4NavigationHistory.hh"
#include "G4TouchableHistory.hh"
#include "G4Track.hh"
#include "G4AutoLock.hh"
#include "Randomize.hh"
#include "G4ios.hh"

#include <cmath>
#include <fstream>
#include <limits>
#include <memory>
#include <sstream>
#include <vector>

namespace
{
struct Request
{
  std::string process, material, file;
  double energy;
  long n, seed;
};
std::vector<Request> gPending;
G4Mutex gPendingMutex = G4MUTEX_INITIALIZER;
}  // namespace

void FmcRequestSample(const std::string& process, const std::string& material, double energy,
                      long n, const std::string& file, long seed)
{
  G4AutoLock lock(&gPendingMutex);
  gPending.push_back({process, material, file, energy, n, seed});
}

void FmcRunPendingSamples()
{
  G4AutoLock lock(&gPendingMutex);
  for (const auto& r : gPending) {
    FmcSampleNeutronFinalStates(r.process, r.material, r.energy, r.n, r.file, r.seed);
  }
  gPending.clear();
}

void FmcSampleNeutronFinalStates(const std::string& processName, const std::string& materialName,
                                 double energy, long n, const std::string& file, long seed)
{
  auto* material = G4Material::GetMaterial(materialName, false);
  if (material == nullptr) {
    G4Exception("FmcSampleNeutronFinalStates", "fastmc090", JustWarning,
                ("material " + materialName + " is not in the geometry: nothing sampled").c_str());
    return;
  }
  G4HadronicProcess* process = nullptr;
  if (auto* manager = G4Neutron::Definition()->GetProcessManager()) {
    auto* list = manager->GetProcessList();
    for (std::size_t i = 0; i < list->size(); ++i) {
      auto* candidate = dynamic_cast<G4HadronicProcess*>((*list)[i]);
      if (candidate != nullptr && candidate->GetProcessName() == processName) process = candidate;
    }
  }
  if (process == nullptr) {
    G4Exception("FmcSampleNeutronFinalStates", "fastmc091", JustWarning,
                ("neutron process " + processName + " not in the physics list: nothing sampled").c_str());
    return;
  }

  // A physical volume of the geometry made of the material: its touchable gives the scratch
  // track its material. (No new volume: geometry cannot be made in a worker thread.)
  G4VPhysicalVolume* physical = nullptr;
  for (auto* volume : *G4PhysicalVolumeStore::GetInstance()) {
    if (volume->GetLogicalVolume()->GetMaterial() == material) {
      physical = volume;
      break;
    }
  }
  if (physical == nullptr) {
    G4Exception("FmcSampleNeutronFinalStates", "fastmc090", JustWarning,
                ("no volume of material " + materialName + " in the geometry: nothing sampled").c_str());
    return;
  }
  G4NavigationHistory path;
  path.SetFirstEntry(physical);
  G4TouchableHandle touchable(new G4TouchableHistory(path));

  auto* runEngine = G4Random::getTheEngine();
  CLHEP::HepJamesRandom sampleEngine(seed);
  G4Random::setTheEngine(&sampleEngine);

  std::ofstream out(file);
  out.precision(8);
  out << "# neutron " << processName << " in " << materialName << ", " << energy / MeV
      << " MeV, " << n << " samples, seed " << seed << "\n";
  out << "Z,A,recoil_keV,cos_theta,neutron_MeV,n_gamma,gamma_sum_MeV,gamma_MeV,others_MeV\n";
  const G4ThreeVector axis(0., 0., 1.);
  for (long i = 0; i < n; ++i) {
    auto* particle = new G4DynamicParticle(G4Neutron::Definition(), axis, energy);
    G4Track track(particle, 0., G4ThreeVector());
    track.SetTouchableHandle(touchable);
    track.SetNextTouchableHandle(touchable);
    track.SetTrackStatus(fAlive);
    G4Step step;
    step.InitializeStep(&track);
    track.SetStep(&step);
    // As in the tracking: the store keeps the element and isotope of this evaluation.
    process->GetCrossSectionDataStore()->ComputeCrossSection(particle, material);
    auto* change = dynamic_cast<G4ParticleChange*>(process->PostStepDoIt(track, step));
    if (change == nullptr) break;

    bool hasNeutron = false;
    double neutronEnergy = 0., cosTheta = std::numeric_limits<double>::quiet_NaN();
    if (change->GetTrackStatus() == fAlive && change->GetEnergy() > 0.) {
      hasNeutron = true;
      neutronEnergy = change->GetEnergy();
      cosTheta = change->GetMomentumDirection()->z();
    }
    double recoil = change->GetLocalEnergyDeposit(), gammaSum = 0., others = 0.;
    int recoilZ = 0, recoilA = 0, nGamma = 0;
    std::ostringstream gammas;
    gammas.precision(7);
    for (G4int k = 0; k < change->GetNumberOfSecondaries(); ++k) {
      auto* secondary = change->GetSecondary(k);
      const auto* definition = secondary->GetParticleDefinition();
      const double kinetic = secondary->GetKineticEnergy();
      if (definition == G4Neutron::Definition() && !hasNeutron) {
        hasNeutron = true;
        neutronEnergy = kinetic;
        cosTheta = secondary->GetMomentumDirection().z();
      }
      else if (definition == G4Gamma::Definition()) {
        gammas << (nGamma ? ";" : "") << kinetic / MeV;
        gammaSum += kinetic;
        ++nGamma;
      }
      else if (definition->GetAtomicNumber() > 2 && definition->GetPDGCharge() != 0.) {
        recoil += kinetic;
        if (definition->GetAtomicMass() > recoilA) {
          recoilZ = definition->GetAtomicNumber();
          recoilA = definition->GetAtomicMass();
        }
      }
      else {
        others += kinetic;
      }
      delete secondary;
    }
    change->Clear();
    track.SetStep(nullptr);
    out << recoilZ << "," << recoilA << "," << recoil / keV << "," << cosTheta << ","
        << neutronEnergy / MeV << "," << nGamma << "," << gammaSum / MeV << "," << gammas.str()
        << "," << others / MeV << "\n";
  }
  G4Random::setTheEngine(runEngine);
}
