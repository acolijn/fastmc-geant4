// Example application: parametrised cylindrical liquid xenon or argon detector.
//
//   detector macros/paper_gamma_1MeV.mac     batch run
//   detector                                 interactive session

#include "Actions.hh"
#include "Application.hh"

int main(int argc, char** argv)
{
  return RunApplication(argc, argv, new ActionInitialization);
}
