#ifndef FASTMC_FMCKERNEL_HH
#define FASTMC_FMCKERNEL_HH

#include "fastmc/FmcRay.hh"

#include "G4ThreeVector.hh"

#include <vector>

class FmcGammaPhysics;
class FmcRayTracer;

/// One energy deposit in the fiducial volume.
struct FmcSite
{
  enum class Process { Compton, Absorption };

  G4ThreeVector position;
  double deposit = 0.;
  Process process = Process::Compton;
};

/// One weighted event made by the kernel. Each weight factor is kept
/// separately; weight is their product times the weight of the walker.
struct FmcEvent
{
  double weight = 0.;
  double p1 = 1.;  ///< transport to the fiducial volume without interaction
  double p2 = 1.;  ///< interaction inside the fiducial volume
  double p3 = 1.;  ///< deposit inside the recoil window
  double p4 = 1.;  ///< escape without a deposit in an active volume
  std::vector<FmcSite> sites;

  void Clear()
  {
    weight = 0.;
    p1 = p2 = p3 = p4 = 1.;
    sites.clear();
  }
};

/// The transport kernel: a port of propagate() of the Python FastMC code
/// (particle.py), written for any geometry.
///
/// From a start point and direction the particle is transported to the
/// fiducial volume, forced to interact there, and followed out of the active
/// volumes, all as weights:
///
///   p1 = exp(-tau) from the start to the first entry of the fiducial volume,
///        over all materials on the way
///   p2 = probability of an interaction inside the fiducial volume, given that
///        the particle arrived at its first entry
///   p3 = probability that the deposit lies in the recoil window (step 4; 1 here)
///   p4 = exp(-tau) of the scattered photon through the active volumes
///
/// Step 3: gammas, exactly one interaction in the fiducial volume, no window.
///
/// The kernel uses the ray tracer and the gamma physics tables only, not the
/// Geant4 tracking. One object per thread (it owns work space; the ray tracer
/// is per thread as well).
class FmcKernel
{
  public:
    FmcKernel(FmcRayTracer& tracer, const FmcGammaPhysics& physics);

    /// Makes one weighted event for a gamma. Returns false, and no event, if
    /// the ray does not cross the fiducial volume or cannot interact in it.
    bool RunGamma(double energy, const G4ThreeVector& position, const G4ThreeVector& direction,
                  double walkerWeight, FmcEvent& event);

  private:
    struct Piece
    {
      std::size_t segment;
      double probability;  ///< of the first interaction in this segment, after the first entry
      double mu;
    };

    FmcRayTracer& fTracer;
    const FmcGammaPhysics& fPhysics;
    FmcRay fRay;
    std::vector<Piece> fPieces;
};

#endif
