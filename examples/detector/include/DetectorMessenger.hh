#ifndef DETECTOR_DETECTORMESSENGER_HH
#define DETECTOR_DETECTORMESSENGER_HH

#include "G4String.hh"
#include "G4Types.hh"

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

    /// Commands of the names before release 1.1.0 (/detector/lxeRadius,
    /// lxeHeight, lxeDensity): set the same values, with a warning.
    /// /detector/targetElement Xe|Ar: the element and its default density.
    void SetTargetElement(const G4String& element);

    void SetLxeRadius(G4double value);
    void SetLxeHeight(G4double value);
    void SetLxeDensity(G4double value);

  private:
    DetectorConstruction* fDetector;
    std::unique_ptr<G4GenericMessenger> fMessenger;
};

#endif
