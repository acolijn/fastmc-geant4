#ifndef FASTMC_FMCPROCESS_HH
#define FASTMC_FMCPROCESS_HH

#include "fastmc/FmcKernel.hh"
#include "fastmc/FmcOutput.hh"

#include "G4VRestDiscreteProcess.hh"
#include "G4VUserTrackInformation.hh"

#include <memory>
#include <vector>

class FmcFiducial;
class FmcNeutronPhysics;
class FmcRayTracer;
class G4VPhysicalVolume;

/// Carried by the tracks that fastmc follows for itself.
class FmcTrackInfo : public G4VUserTrackInformation
{
  public:
    /// An electron or positron handed to Geant4 by the kernel, or one of its
    /// descendants (step 5c): handle of the event it belongs to.
    long deferredEvent = -1;
    /// A walker: the scatters it made in passive materials so far (step 6).
    std::vector<FmcPathStep> path;
    /// Start of the primary this walker comes from.
    G4ThreeVector origin;
    double originEnergy = 0.;
    std::string originVolume, originMaterial, originParticle;
    bool hasOrigin = false;
    /// A descendant of a walker that must not start the kernel: what it can
    /// do is already in the kernel events of that walker. Passed on to all
    /// its descendants.
    bool ignored = false;

    /// Companions (/fastmc/companions). Number of this walker in its thread;
    /// -1 for a track that is not a walker.
    long walker = -1;
    /// Start points of this walker after its birth (scatters in passive material).
    int ownScatters = 0;
    /// The walkers this track descends from, each with the number of start
    /// points it had when this line branched off.
    std::vector<std::pair<long, int>> ancestry;
    /// A walker that went into an active volume and is followed there by
    /// Geant4, or a descendant of it: deposits are recorded, no kernel call.
    bool probe = false;
};

/// The hook of fastmc into Geant4 tracking: a process attached to all
/// particles by FmcPhysics. It does nothing unless /fastmc/enable is true.
/// For particles other than gammas, electrons and positrons it only notes the
/// start of a new event.
///
/// Start rule. Every gamma of the event starts the kernel where it is born,
/// whatever made it: a primary gamma, a gamma of a radioactive decay, of
/// bremsstrahlung, of annihilation or of a neutron capture. Excepted are the
/// descendants of a walker, which are either walkers with the history of
/// their parent or ignored (see FmcTrackInfo), and the particles handed over
/// by the kernel. Rates are per event (per decay): the events are counted,
/// not the gammas. The particles of one event are treated as independent.
///
/// Gammas ("walkers"): the kernel is called at the start of the gamma and,
/// with /fastmc/passiveScatters true, after every scatter of the walker in a
/// passive material. The walker itself is followed by plain Geant4 through
/// the passive materials only: it is stopped when it enters an active volume.
/// With /fastmc/passiveScatters false the walker is stopped after the first
/// kernel call (pure kernel mode).
///
/// Electrons and positrons handed over by the kernel
/// (/fastmc/gamma/trackElectrons), and their descendants: their real energy
/// deposits are collected and replace the local deposit of the kernel event.
///
/// One object per thread, with its own ray tracer and kernel.
class FmcProcess : public G4VRestDiscreteProcess
{
  public:
    explicit FmcProcess(const G4String& name = "fastmc");
    ~FmcProcess() override;

    G4bool IsApplicable(const G4ParticleDefinition& particle) override;
    void StartTracking(G4Track* track) override;
    G4double PostStepGetPhysicalInteractionLength(const G4Track& track, G4double previousStepSize,
                                                  G4ForceCondition* condition) override;
    G4VParticleChange* PostStepDoIt(const G4Track& track, const G4Step& step) override;
    /// At rest (positron annihilation): the particles made there are tagged as well.
    G4double AtRestGetPhysicalInteractionLength(const G4Track& track,
                                                G4ForceCondition* condition) override;
    G4VParticleChange* AtRestDoIt(const G4Track& track, const G4Step& step) override;

  protected:
    G4double GetMeanFreePath(const G4Track&, G4double, G4ForceCondition*) override;
    G4double GetMeanLifeTime(const G4Track&, G4ForceCondition*) override;

  private:
    /// Walker: a gamma that can reach the fiducial volume. Carrier: an electron
    /// or positron made by a walker in a passive material; the gammas it makes
    /// there are walkers. Collected: handed over by the kernel.
    enum class Role { None, Walker, Carrier, Collected, Ignored, Probe };

    void Initialise();
    /// Calls the kernel from the present state of the walker and writes the events.
    void RunKernel(const G4Track& track, const FmcTrackInfo* info);
    void Collect(const G4Track& track, const G4Step& step);
    void TagSecondaries(const G4Step& step, long deferredEvent) const;
    /// Gives the secondaries of this step the history of the walker.
    /// only: restrict to secondaries of this kind.
    void InheritHistory(const G4Step& step, const FmcTrackInfo& info,
                        const G4ParticleDefinition* only = nullptr) const;
    /// Marks the secondaries of this step as not to be followed by fastmc.
    /// They keep the ancestry of the track (info may be nullptr).
    /// afterLastStart: the secondaries belong to the fate of a walker after
    /// its last start point (an interaction in an active volume).
    void TagIgnored(const G4Step& step, const FmcTrackInfo* info = nullptr,
                    bool afterLastStart = false) const;
    /// Companions: records the deposit of this step in an active volume.
    void RecordCompanion(const G4Track& track, const G4Step& step, const FmcTrackInfo* info);
    /// Companions: the walker goes on as a particle that Geant4 follows
    /// everywhere. Without the option it is stopped.
    void EndWalker(const G4Track& track, FmcTrackInfo* info);
    bool InActiveVolume(const G4VPhysicalVolume* physical) const;

    Role fRole = Role::None;
    G4bool fAtStart = false;  // kernel call at the start of the track still to do
    long fDeferredEvent = -1;
    G4int fLastEvent = -1;
    std::unique_ptr<FmcFiducial> fFiducial;
    std::unique_ptr<FmcRayTracer> fTracer;
    std::unique_ptr<FmcKernel> fKernel;
    std::unique_ptr<FmcNeutronPhysics> fNeutronPhysics;  ///< made at the first neutron
    G4int fRunId = -1;  ///< run for which tracer, fiducial volume and kernel were made
    FmcEvent fEvent;
    std::vector<G4Track*> fNewTracks;
};

#endif
