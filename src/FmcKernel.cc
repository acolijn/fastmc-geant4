#include "fastmc/FmcKernel.hh"

#include "fastmc/FmcGammaPhysics.hh"
#include "fastmc/FmcRayTracer.hh"

#include "G4Element.hh"
#include "G4Exception.hh"
#include "G4Material.hh"
#include "G4PhysicalConstants.hh"
#include "G4SystemOfUnits.hh"
#include "Randomize.hh"

#include <cmath>

FmcKernel::FmcKernel(FmcRayTracer& tracer, const FmcGammaPhysics& physics)
  : fTracer(tracer), fPhysics(physics)
{}

bool FmcKernel::RunGamma(double energy, const G4ThreeVector& position,
                         const G4ThreeVector& direction, double walkerWeight, FmcEvent& event)
{
  event.Clear();

  fTracer.Trace(position, direction, fRay);
  if (fRay.fiducial.empty()) return false;

  auto muTotal = [this, energy](const G4Material* material) {
    return fPhysics.Attenuation(material, energy).Total();
  };

  // p1: no interaction before the first entry of the fiducial volume.
  const double entry = fRay.fiducial.front().begin;
  event.p1 = std::exp(-fRay.OpticalDepth(muTotal, 0., entry));

  // p2: first interaction inside the fiducial volume, given arrival at the
  // entry. Sum over the fiducial segments of
  //   (survival up to the segment) * (1 - exp(-mu * length)).
  // For one segment this is 1 - exp(-mu L), as in the Python code. For a
  // fiducial volume crossed more than once, the material between the
  // crossings attenuates but gives no event.
  fPieces.clear();
  double survival = 1.;
  double total = 0.;
  for (std::size_t i = 0; i < fRay.segments.size(); ++i) {
    const auto& segment = fRay.segments[i];
    if (segment.end <= entry) continue;
    const double mu = muTotal(segment.material);
    const double tau = mu * segment.Length();
    if (segment.fiducial && tau > 0.) {
      const double probability = survival * -std::expm1(-tau);
      fPieces.push_back({i, probability, mu});
      total += probability;
    }
    survival *= std::exp(-tau);
  }
  if (total <= 0.) return false;
  event.p2 = total;

  // Interaction point: a segment in proportion to its probability, then the
  // distance inside it from the exponential distribution cut at its length.
  double pick = G4UniformRand() * total;
  std::size_t chosen = 0;
  for (; chosen + 1 < fPieces.size(); ++chosen) {
    if (pick < fPieces[chosen].probability) break;
    pick -= fPieces[chosen].probability;
  }
  const auto& piece = fPieces[chosen];
  const auto& segment = fRay.segments[piece.segment];
  const double cut = -std::expm1(-piece.mu * segment.Length());
  const double depth = -std::log1p(-G4UniformRand() * cut) / piece.mu;

  FmcSite site;
  site.position = fRay.PointAt(segment.begin + depth);

  // Process: Compton scattering or absorption, by their attenuation coefficients.
  const G4Material* material = segment.material;
  const auto mu = fPhysics.Attenuation(material, energy);
  if (G4UniformRand() * mu.Total() < mu.incoherent) {
    if (material->GetNumberOfElements() != 1) {
      G4ExceptionDescription message;
      message << "Fiducial volume material " << material->GetName()
              << " has more than one element; Compton sampling for compounds is not implemented.";
      G4Exception("FmcKernel::RunGamma", "fastmc010", FatalException, message);
    }
    const auto& compton = fPhysics.Compton(material->GetElement(0)->GetZasInt());
    const double energyMeV = energy / MeV;
    const double t = compton.SampleOneMinusCos(energyMeV, 0., energyMeV, G4UniformRand(),
                                               G4UniformRand());
    site.process = FmcSite::Process::Compton;
    site.deposit = FmcCompton::DepositOfOneMinusCos(energyMeV, t) * MeV;

    // Direction of the scattered photon.
    const double cosTheta = 1. - t;
    const double sinTheta = std::sqrt(std::max(0., 1. - cosTheta * cosTheta));
    const double phi = twopi * G4UniformRand();
    G4ThreeVector scattered(sinTheta * std::cos(phi), sinTheta * std::sin(phi), cosTheta);
    scattered.rotateUz(direction);

    // p4: the scattered photon leaves without an interaction in an active volume.
    const double scatteredEnergy = energy - site.deposit;
    fTracer.Trace(site.position, scattered, fRay);
    auto muScattered = [this, scatteredEnergy](const G4Material* m) {
      return fPhysics.Attenuation(m, scatteredEnergy).Total();
    };
    event.p4 = std::exp(-fRay.OpticalDepth(muScattered, 0., fRay.Length(), true));
  }
  else {
    site.process = FmcSite::Process::Absorption;
    site.deposit = energy;
  }

  event.sites.push_back(site);
  event.weight = walkerWeight * event.p1 * event.p2 * event.p3 * event.p4;
  return true;
}
