#ifndef FASTMC_FMCMESSENGER_HH
#define FASTMC_FMCMESSENGER_HH

#include "G4UImessenger.hh"

#include <memory>

class G4UIdirectory;
class G4UIcmdWithABool;

/// Macro commands under /fastmc/. They write into FmcConfig.
class FmcMessenger : public G4UImessenger
{
  public:
    FmcMessenger();
    ~FmcMessenger() override;

    void SetNewValue(G4UIcommand* command, G4String value) override;
    G4String GetCurrentValue(G4UIcommand* command) override;

  private:
    std::unique_ptr<G4UIdirectory> fDirectory;
    std::unique_ptr<G4UIcmdWithABool> fEnableCmd;
};

#endif
