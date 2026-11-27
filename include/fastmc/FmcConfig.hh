#ifndef FASTMC_FMCCONFIG_HH
#define FASTMC_FMCCONFIG_HH

/// Run configuration of the fastmc library.
///
/// The values are set on the master thread through the macro commands of
/// FmcMessenger before the run starts, and are read-only during the run.
class FmcConfig
{
  public:
    static FmcConfig& Instance();

    /// Master switch. false = plain Geant4, the library does nothing.
    bool enabled = false;

    /// Attenuation coefficients from the NIST XCOM table instead of Geant4,
    /// where a table exists. For comparison with the Python code.
    bool gammaXcom = false;

    /// Compton cumulative distribution on the angular grid of the Python code
    /// (10001 points uniform in cos theta) instead of the accurate grid.
    /// For comparison with the Python code only.
    bool comptonPythonGrid = false;

  private:
    FmcConfig() = default;
    FmcConfig(const FmcConfig&) = delete;
    FmcConfig& operator=(const FmcConfig&) = delete;
};

#endif
