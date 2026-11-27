#ifndef DETECTOR_APPLICATION_HH
#define DETECTOR_APPLICATION_HH

class G4VUserActionInitialization;

/// Shared main program of the detector example and of the spikes.
///
/// Sets up the run manager, the geometry, the physics list (Shielding with
/// Livermore electromagnetic physics, plus fastmc) and the given actions.
/// With a macro as first argument it runs in batch mode, without arguments
/// it opens an interactive terminal session. An optional second argument
/// selects the electromagnetic physics: livermore (default), option4,
/// penelope, option3 or standard.
int RunApplication(int argc, char** argv, G4VUserActionInitialization* actions);

#endif
