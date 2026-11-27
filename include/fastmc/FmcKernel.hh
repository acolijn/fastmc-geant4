#ifndef FASTMC_FMCKERNEL_HH
#define FASTMC_FMCKERNEL_HH

#include "fastmc/FmcRay.hh"

#include "G4ThreeVector.hh"

#include <cfloat>
#include <vector>

class FmcGammaPhysics;
class FmcRayTracer;

/// One energy deposit in the fiducial volume.
struct FmcSite
{
  enum class Process { Compton, Absorption, Pair };

  G4ThreeVector position;
  double deposit = 0.;
  Process process = Process::Compton;

  /// The charged particles made at the site, for the option that hands them
  /// to Geant4 (step 5c). Kinetic energies; 0 = none. deposit - electronEnergy
  /// - positronEnergy (- 2 m_e c^2 for pair production) stays local (binding energy).
  double electronEnergy = 0.;
  double positronEnergy = 0.;
  G4ThreeVector electronDirection;
  G4ThreeVector positronDirection;
};

/// One weighted event made by the kernel. Each weight factor is kept
/// separately; weight is their product times the weight of the walker. For
/// several interactions p2 and p3 are products over the interactions.
struct FmcEvent
{
  double weight = 0.;
  double p1 = 1.;  ///< transport to the fiducial volume without interaction
  double p2 = 1.;  ///< interactions inside the fiducial volume
  double p3 = 1.;  ///< deposits inside the recoil window
  double p4 = 1.;  ///< escape without a deposit in an active volume
  std::vector<FmcSite> sites;

  void Clear()
  {
    weight = 0.;
    p1 = p2 = p3 = p4 = 1.;
    sites.clear();
  }

  double Deposit() const
  {
    double sum = 0.;
    for (const auto& site : sites) sum += site.deposit;
    return sum;
  }
};

/// The transport kernel: a port of propagate() of the Python FastMC code
/// (particle.py), written for any geometry.
///
/// From a start point and direction the particle is transported to the
/// fiducial volume, forced to interact there a given number of times, and
/// followed out of the active volumes, all as weights:
///
///   p1 = exp(-tau) from the start to the first entry of the fiducial volume,
///        over all materials on the way
///   p2 = probability of an interaction inside the fiducial volume, for every
///        forced interaction (the first: given arrival at the entry)
///   p3 = probability that the interaction is accepted: the summed deposit of
///        the event must end inside the recoil window [eMin, eMax]
///   p4 = exp(-tau) of the last scattered photon through the active volumes
///
/// Recoil window on the summed deposit S of the event, with nScatter forced
/// interactions:
///   - a Compton scatter that is not the last deposits T in [0, eMax - S];
///   - the last Compton scatter deposits T in [max(0, eMin - S), eMax - S];
///   - absorption (deposit = photon energy E) is allowed only as the last
///     interaction and only if S + E lies in the window.
/// The acceptance of an interaction is
///   P_acc = f_inc * P_C(T_lo, T_hi) + f_abs * [absorption allowed],
/// the process is chosen in proportion to the two terms, and the Compton
/// angle is drawn inside its limits. With eMin = 0 this is
/// select_scatter_process() and do_compton() of the Python code.
///
/// The kernel uses the ray tracer and the gamma physics tables only, not the
/// Geant4 tracking. One object per thread.
class FmcKernel
{
  public:
    FmcKernel(FmcRayTracer& tracer, const FmcGammaPhysics& physics);

    /// Recoil window on the summed deposit. Default: no window.
    void SetWindow(double eMin, double eMax)
    {
      fEMin = eMin;
      fEMax = eMax;
    }

    /// Makes one weighted event for a gamma with exactly nScatter interactions
    /// in the fiducial volume. Returns false, and no event, if the ray does
    /// not cross the fiducial volume or if no accepted event is possible.
    bool RunGamma(double energy, const G4ThreeVector& position, const G4ThreeVector& direction,
                  double walkerWeight, int nScatter, FmcEvent& event);

  private:
    struct Piece
    {
      std::size_t segment;
      double probability;  ///< of the first interaction in this segment
      double mu;
    };

    /// Forces the next interaction on the fiducial part of fRay beyond the
    /// distance from. Returns its probability (0 = not possible), and the
    /// segment and the distance along the ray of the interaction point.
    double ForceInteraction(double energy, double from, std::size_t& segment, double& distance);

    FmcRayTracer& fTracer;
    const FmcGammaPhysics& fPhysics;
    double fEMin = 0.;
    double fEMax = DBL_MAX;
    FmcRay fRay;
    std::vector<Piece> fPieces;
};

#endif
