#ifndef FASTMC_FMCPROCESS_HH
#define FASTMC_FMCPROCESS_HH

#include "fastmc/FmcKernel.hh"

#include "G4VDiscreteProcess.hh"

#include <memory>

class FmcFiducial;
class FmcRayTracer;

/// The hook of fastmc into Geant4 tracking: a process attached to gammas by
/// FmcPhysics. It does nothing unless /fastmc/enable is true.
///
/// Step 3 (pure kernel mode): at the start of every primary gamma the kernel
/// is called once from the emission point, the weighted event is written, and
/// the Geant4 track is stopped. Scatters in passive materials (step 6) are
/// not followed yet.
///
/// One object per thread, with its own ray tracer and kernel.
class FmcProcess : public G4VDiscreteProcess
{
  public:
    explicit FmcProcess(const G4String& name = "fastmc");
    ~FmcProcess() override;

    G4bool IsApplicable(const G4ParticleDefinition& particle) override;
    void StartTracking(G4Track* track) override;
    G4double PostStepGetPhysicalInteractionLength(const G4Track& track, G4double previousStepSize,
                                                  G4ForceCondition* condition) override;
    G4VParticleChange* PostStepDoIt(const G4Track& track, const G4Step& step) override;

  protected:
    G4double GetMeanFreePath(const G4Track&, G4double, G4ForceCondition*) override;

  private:
    void Initialise();

    G4bool fPending = false;  // kernel still to be called for the current track
    std::unique_ptr<FmcFiducial> fFiducial;
    std::unique_ptr<FmcRayTracer> fTracer;
    std::unique_ptr<FmcKernel> fKernel;
    FmcEvent fEvent;
};

#endif
