#include "fastmc/FmcNeutronPhysics.hh"

#include "G4CrossSectionDataStore.hh"
#include "G4DynamicParticle.hh"
#include "G4Exception.hh"
#include "G4HadronicProcess.hh"
#include "G4Material.hh"
#include "G4Neutron.hh"
#include "G4ParticleChange.hh"
#include "G4ProcessManager.hh"
#include "G4Step.hh"
#include "G4SystemOfUnits.hh"
#include "G4Track.hh"

FmcNeutronPhysics::FmcNeutronPhysics()
{
  auto* processes = G4Neutron::Definition()->GetProcessManager()->GetProcessList();
  for (std::size_t i = 0; i < processes->size(); ++i) {
    auto* process = dynamic_cast<G4HadronicProcess*>((*processes)[i]);
    if (process == nullptr) continue;
    fProcesses.push_back(process);
    fNames.push_back(process->GetProcessName());
  }
  if (fProcesses.empty()) {
    G4Exception("FmcNeutronPhysics", "fastmc060", FatalException,
                "The physics list has no hadronic process for neutrons.");
  }
  fNeutron = std::make_unique<G4DynamicParticle>(G4Neutron::Definition(),
                                                 G4ThreeVector(0., 0., 1.), 1. * MeV);
}

FmcNeutronPhysics::~FmcNeutronPhysics() = default;

int FmcNeutronPhysics::FindProcess(const std::string& name) const
{
  for (std::size_t i = 0; i < fNames.size(); ++i) {
    if (fNames[i] == name) return static_cast<int>(i);
  }
  return -1;
}

const FmcNeutronPhysics::Cached& FmcNeutronPhysics::Evaluate(const G4Material* material,
                                                             double energy)
{
  if (energy != fCacheEnergy) {
    fCache.clear();
    fCacheEnergy = energy;
  }
  auto found = fCache.find(material);
  if (found != fCache.end()) return found->second;

  Cached values;
  values.sigma.reserve(fProcesses.size());
  fNeutron->SetKineticEnergy(energy);
  for (auto* process : fProcesses) {
    const double sigma =
      process->GetCrossSectionDataStore()->ComputeCrossSection(fNeutron.get(), material);
    values.sigma.push_back(sigma > 0. ? sigma : 0.);
    values.total += values.sigma.back();
  }
  return fCache.emplace(material, std::move(values)).first->second;
}

const std::vector<double>& FmcNeutronPhysics::Sigma(const G4Material* material, double energy)
{
  return Evaluate(material, energy).sigma;
}

double FmcNeutronPhysics::Total(const G4Material* material, double energy)
{
  return Evaluate(material, energy).total;
}

void FmcNeutronPhysics::Interact(std::size_t index, double energy, const G4ThreeVector& position,
                                 const G4ThreeVector& direction,
                                 const G4TouchableHandle& touchable, FinalState& state)
{
  state = FinalState();
  auto* process = fProcesses[index];

  // A scratch track at the interaction point; it owns its dynamic particle.
  auto* particle = new G4DynamicParticle(G4Neutron::Definition(), direction, energy);
  G4Track track(particle, 0., position);
  track.SetTouchableHandle(touchable);
  track.SetNextTouchableHandle(touchable);
  track.SetTrackStatus(fAlive);
  G4Step step;
  step.InitializeStep(&track);
  track.SetStep(&step);

  // The cross-section store keeps the element and isotope of its last
  // evaluation: evaluate for this particle, energy and material first, as
  // GetMeanFreePath does in the tracking.
  process->GetCrossSectionDataStore()->ComputeCrossSection(particle, track.GetMaterial());

  auto* change = dynamic_cast<G4ParticleChange*>(process->PostStepDoIt(track, step));
  if (change == nullptr) {
    G4Exception("FmcNeutronPhysics::Interact", "fastmc061", FatalException,
                "The hadronic process did not return a G4ParticleChange.");
    return;
  }

  if (change->GetTrackStatus() == fAlive && change->GetEnergy() > 0.) {
    state.hasNeutron = true;
    state.neutronEnergy = change->GetEnergy();
    state.neutronDirection = *change->GetMomentumDirection();
  }
  state.local = change->GetLocalEnergyDeposit();
  // A local deposit of the process is the recoil of a nucleus too slow to be made a track.
  state.localRecoil = state.local;

  const G4int n = change->GetNumberOfSecondaries();
  for (G4int i = 0; i < n; ++i) {
    auto* secondary = change->GetSecondary(i);
    const auto* definition = secondary->GetParticleDefinition();
    const double kinetic = secondary->GetKineticEnergy();
    if (definition == G4Neutron::Definition() && !state.hasNeutron) {
      state.hasNeutron = true;
      state.neutronEnergy = kinetic;
      state.neutronDirection = secondary->GetMomentumDirection();
    }
    else if (definition->GetAtomicNumber() > 0 && definition->GetPDGCharge() != 0.) {
      // A nucleus or a light ion: its range is far below a millimetre.
      state.local += kinetic;
      if (definition->GetAtomicNumber() > 2) {
        state.localRecoil += kinetic;
        if (definition->GetAtomicMass() > state.recoilA) {
          state.recoilZ = definition->GetAtomicNumber();
          state.recoilA = definition->GetAtomicMass();
        }
      }
    }
    else {
      state.others.push_back({definition, kinetic, secondary->GetMomentumDirection()});
    }
    delete secondary;
  }
  change->Clear();
  track.SetStep(nullptr);
}
