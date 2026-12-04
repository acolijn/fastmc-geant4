# Parametrised cylindrical liquid xenon or argon detector. The common sources are a small static
# library so that other programs (tests) can reuse geometry, physics list and actions.
add_library(detector_common STATIC
  src/Actions.cc
  src/Application.cc
  src/DetectorConstruction.cc
  src/DetectorMessenger.cc
)
target_include_directories(detector_common PUBLIC include)
target_compile_definitions(detector_common PRIVATE
  DETECTOR_SOURCE_DIR="${CMAKE_CURRENT_SOURCE_DIR}")
target_link_libraries(detector_common PUBLIC fastmc)

add_executable(detector detector.cc)
target_link_libraries(detector PRIVATE detector_common)

# Step 0 test: the paper geometry builds and runs 1000 gammas of 1 MeV.
add_test(NAME step0_paper_gamma_runs
  COMMAND detector macros/paper_gamma_1MeV.mac)
set_tests_properties(step0_paper_gamma_runs PROPERTIES
  PASS_REGULAR_EXPRESSION "events with deposit in target" LABELS quick)
