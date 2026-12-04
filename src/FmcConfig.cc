#include "fastmc/FmcConfig.hh"

#include "G4Exception.hh"

FmcConfig& FmcConfig::Instance()
{
  static FmcConfig instance;
  return instance;
}

void FmcConfig::AddVolumeAlias(const G4String& oldName, const G4String& newName)
{
  volumeAliases[oldName] = newName;
}

G4String FmcConfig::ResolveVolumeName(const G4String& name) const
{
  const auto found = volumeAliases.find(name);
  if (found == volumeAliases.end()) return name;
  G4ExceptionDescription message;
  message << "Volume name " << name << " is an old name; using " << found->second
          << ". Write " << found->second << " in new macros.";
  G4Exception("FmcConfig::ResolveVolumeName", "fastmc070", JustWarning, message);
  return found->second;
}
