#ifndef DETECTOR_DETECTORMESSENGER_HH
#define DETECTOR_DETECTORMESSENGER_HH

#include <memory>

class DetectorConstruction;
class G4GenericMessenger;

/// Macro commands under /detector/ for the dimensions and materials.
/// They must be given before /run/initialize.
class DetectorMessenger
{
  public:
    explicit DetectorMessenger(DetectorConstruction* detector);
    ~DetectorMessenger();

  private:
    std::unique_ptr<G4GenericMessenger> fMessenger;
};

#endif
