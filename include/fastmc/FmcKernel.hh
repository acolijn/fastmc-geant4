#ifndef FASTMC_FMCKERNEL_HH
#define FASTMC_FMCKERNEL_HH

#include "fastmc/FmcRay.hh"

#include "G4ThreeVector.hh"

#include <cfloat>
#include <functional>
#include <map>
#include <memory>
#include <string>
#include <vector>

class FmcGammaPhysics;
class FmcNeutronPhysics;
class FmcRayTracer;
class G4ParticleDefinition;
class G4DynamicParticle;
class G4Material;
class G4MaterialCutsCouple;
class G4VEmModel;

/// One energy deposit in the fiducial volume.
struct FmcSite
{
  enum class Process { Compton, Absorption, Pair, Other };

  /// A particle made at the site that Geant4 follows (neutron interactions:
  /// gammas, electrons, further neutrons).
  struct Secondary
  {
    const G4ParticleDefinition* definition = nullptr;
    double energy = 0.;
    G4ThreeVector direction;
  };

  G4ThreeVector position;
  double deposit = 0.;
  /// The part of deposit that is the recoil of a nucleus (Z > 2).
  double depositNR = 0.;
  Process process = Process::Compton;
  std::string name;  ///< process name if process is Other (neutrons)
  std::vector<Secondary> secondaries;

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
  /// Companions: 1/m when m particles of the event that start kernel events of
  /// their own (this one included) have sites in the fiducial volume; each of
  /// their m kernel events holds the same configuration, so each counts 1/m.
  double pm = 1.;
  double pRoulette = 1.;  ///< 1/q if the start point survived the Russian roulette, else 1
  int nRayleigh = 0;  ///< Rayleigh scatters on the path of the photon (option)
  std::vector<FmcSite> sites;

  /// With the follow-out option: the particle after the last interaction, at
  /// the point where it leaves the active volume. p4 is then the probability
  /// to reach that point without interaction; Geant4 follows it from there.
  bool hasExit = false;
  const G4ParticleDefinition* exitParticle = nullptr;
  G4ThreeVector exitPosition;
  G4ThreeVector exitDirection;
  double exitEnergy = 0.;

  void Clear()
  {
    weight = 0.;
    p1 = p2 = p3 = p4 = pm = pRoulette = 1.;
    nRayleigh = 0;
    sites.clear();
    hasExit = false;
  }

  double Deposit() const
  {
    double sum = 0.;
    for (const auto& site : sites) sum += site.deposit;
    return sum;
  }
};

/// Cost of the photon paths of the kernel, per phase: 0 first ray from the
/// start point, 1 path after a site that is not the last, 2 path after the
/// last site. Traces = navigator traces (one per straight piece); kinks =
/// Rayleigh scatters drawn on the path.
struct FmcTraceStats
{
  long paths[3] = {0, 0, 0};
  long traces[3] = {0, 0, 0};
  long kinks[3] = {0, 0, 0};
  double seconds[3] = {0., 0., 0.};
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
/// Rayleigh scattering (option, SetRayleigh): it leaves no deposit, so it is
/// not forced and has no weight. It is followed as it happens: on every part
/// of the photon path the distance to a Rayleigh scatter is drawn from its
/// attenuation coefficient, and there the path changes direction. The path
/// is then a broken line; p1, p2 and p4 are taken along it, with the
/// attenuation of the other processes as before. The scatter angle comes
/// from the Rayleigh model of the Geant4 physics list.
///
/// The kernel uses the ray tracer and the gamma physics tables only, not the
/// Geant4 tracking. One object per thread.
class FmcKernel
{
  public:
    FmcKernel(FmcRayTracer& tracer, const FmcGammaPhysics& physics);
    ~FmcKernel();

    /// Recoil window on the summed deposit. Default: no window.
    void SetWindow(double eMin, double eMax)
    {
      fEMin = eMin;
      fEMax = eMax;
    }

    /// Rayleigh scattering followed on the photon path. Default: off (the
    /// method of the paper). Needs a physics list with Rayleigh scattering.
    void SetRayleigh(bool use) { fRayleigh = use; }

    /// Rayleigh option: no more scatters are drawn on a path once the optical
    /// depth of the other processes in active volumes passes the cut (the path
    /// goes on straight). Changes the result by at most exp(-cut) per call.
    /// 0 = no cut.
    void SetRayleighCut(double cut) { fRayleighCut = cut; }

    /// Number of calls that gave no event because a ray did not reach the
    /// world boundary (navigator stuck: overlap or tangent surface). Reset on reading.
    long TakeIncompleteRays()
    {
      const long n = fIncompleteRays;
      fIncompleteRays = 0;
      return n;
    }

    /// Follow-out: after the last interaction the particle is not weighted
    /// out of the whole geometry along a straight line; p4 is taken up to the
    /// point where it leaves the active volume it is in, and that point,
    /// direction and energy are returned in the event for Geant4 to go on.
    void SetFollowOut(bool use) { fFollowOut = use; }

    /// Neutrons: physics of this thread (not owned), options.
    void SetNeutronPhysics(FmcNeutronPhysics* physics) { fNeutron = physics; }
    void SetNeutronOptions(bool secondaries, bool forceElastic)
    {
      fNeutronSecondaries = secondaries;
      fForceElastic = forceElastic;
    }

    /// Makes one weighted event for a neutron with exactly nScatter
    /// interactions in the fiducial volume. No recoil window: the recoil
    /// energy is stored and selected in the analysis. The process of each
    /// interaction is chosen in proportion to the cross-sections and its final
    /// state is sampled by Geant4. p3 is 1, or with forceElastic the product
    /// of the elastic fractions. An interaction that leaves no neutron ends
    /// the chain: it gives an event only as the last one.
    bool RunNeutron(double energy, const G4ThreeVector& position, const G4ThreeVector& direction,
                    double walkerWeight, int nScatter, FmcEvent& event);

    /// Makes one weighted event for a gamma with exactly nScatter interactions
    /// in the fiducial volume. Returns false, and no event, if the ray does
    /// not cross the fiducial volume or if no accepted event is possible.
    bool RunGamma(double energy, const G4ThreeVector& position, const G4ThreeVector& direction,
                  double walkerWeight, int nScatter, FmcEvent& event);

    /// Russian roulette on kernel calls (option). Traces the first ray of a
    /// start point once; the following RunGamma or RunNeutron calls of the
    /// same start point use it instead of tracing their own. Returns p1 along
    /// it. Since p2, p3 and p4 are probabilities, walker weight x p1 is an
    /// upper bound of the weight of every event from this start point.
    /// Returns 1 if the ray is incomplete or misses the fiducial volume: the
    /// runs then give no event anyway and no decision is needed. For neutrons
    /// SetNeutronPhysics must have been called.
    double PrepareFirstRay(bool neutron, double energy, const G4ThreeVector& position,
                           const G4ThreeVector& direction);

    /// The events of this start point get the weight factor pRoulette = factor
    /// (1/q after surviving the roulette).
    void SetRouletteFactor(double factor) { fRouletteFactor = factor; }

    /// Path statistics since the last call (gamma kernel); reset on reading.
    FmcTraceStats TakeTraceStats()
    {
      const FmcTraceStats stats = fStats;
      fStats = FmcTraceStats();
      return stats;
    }

    /// Forgets the shared first ray and the roulette factor: called before
    /// every new start point.
    void ResetStartPoint()
    {
      fUseFirst = false;
      fRouletteFactor = 1.;
    }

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
    /// toFirstPassive: only up to the first segment that is not active, where
    /// the follow-out hands the particle to Geant4 (interactions after the
    /// first, with follow-out); beyond it Geant4 makes the further sites.
    double ForceInteraction(const std::function<double(const G4Material*)>& mu, double from,
                            bool toFirstPassive, std::size_t& segment, double& distance);

    /// p4 and, with follow-out, the exit point of the particle on fRay.
    void Escape(const std::function<double(const G4Material*)>& mu, double energy,
                const G4ParticleDefinition* particle, FmcEvent& event);

    /// Traces the path of a photon into fRay: a straight ray, or with the
    /// Rayleigh option a broken line.
    void TracePath(const G4ThreeVector& position, const G4ThreeVector& direction, double energy,
                   int phase);

    /// Direction after a Rayleigh scatter in the material.
    G4ThreeVector SampleRayleigh(const G4Material* material, double energy,
                                 const G4ThreeVector& direction);

    FmcRayTracer& fTracer;
    const FmcGammaPhysics& fPhysics;
    double fEMin = 0.;
    double fEMax = DBL_MAX;
    bool fRayleigh = false;
    double fRayleighCut = 0.;
    bool fFollowOut = false;
    FmcNeutronPhysics* fNeutron = nullptr;
    bool fNeutronSecondaries = true;
    bool fForceElastic = false;
    long fIncompleteRays = 0;
    FmcRay fRay;
    FmcRay fNext;
    FmcRay fFirst;  ///< first ray of the start point (roulette)
    bool fUseFirst = false;
    double fRouletteFactor = 1.;
    FmcTraceStats fStats;
    std::vector<Piece> fPieces;
    G4VEmModel* fRayleighModel = nullptr;  ///< of this thread; not owned
    std::map<const G4Material*, const G4MaterialCutsCouple*> fCouples;
};

#endif
