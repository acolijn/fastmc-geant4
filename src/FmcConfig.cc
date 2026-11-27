#include "fastmc/FmcConfig.hh"

FmcConfig& FmcConfig::Instance()
{
  static FmcConfig instance;
  return instance;
}
