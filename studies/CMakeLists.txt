# Physics studies that are not automated tests.
add_executable(compton_models doppler/compton_models.cc)
target_link_libraries(compton_models PRIVATE detector_common)

# Plain Geant4 reference for the kernel: interactions of the primary gamma.
add_executable(geant4_truth largefv/geant4_truth.cc)
target_link_libraries(geant4_truth PRIVATE detector_common)
