# Physics studies that are not automated tests.
add_executable(compton_models doppler/compton_models.cc)
target_link_libraries(compton_models PRIVATE detector_common)

