cmake_minimum_required(VERSION 3.16)
project(fastmc VERSION 0.1.0 LANGUAGES CXX)

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)
if(NOT CMAKE_BUILD_TYPE)
  set(CMAKE_BUILD_TYPE Release)
endif()

find_package(Geant4 11.0 REQUIRED)
include(${Geant4_USE_FILE})

option(FASTMC_BUILD_EXAMPLES "Build the example detector application" ON)
option(FASTMC_BUILD_SPIKES "Build the throw-away technical spikes" ON)

# --- the library -------------------------------------------------------------
add_library(fastmc
  src/FmcAnalogScorer.cc
  src/FmcCompton.cc
  src/FmcConfig.cc
  src/FmcDoppler.cc
  src/FmcFiducial.cc
  src/FmcGammaPhysics.cc
  src/FmcKernel.cc
  src/FmcMessenger.cc
  src/FmcNeutronPhysics.cc
  src/FmcOutput.cc
  src/FmcPhysics.cc
  src/FmcPhysicsTables.cc
  src/FmcPhysicsSample.cc
  src/FmcProcess.cc
  src/FmcRayTracer.cc
  src/FmcTables.cc
  src/FmcWriters.cc
)
# File formats of the output. HDF5 is the default format of the library; ROOT is optional.
option(FMC_WITH_HDF5 "Write HDF5 files" ON)
option(FMC_WITH_ROOT "Write ROOT files" OFF)
if(FMC_WITH_HDF5)
  find_package(HDF5 REQUIRED COMPONENTS C)
  target_compile_definitions(fastmc PRIVATE FMC_WITH_HDF5)
  target_include_directories(fastmc PRIVATE ${HDF5_INCLUDE_DIRS})
  target_link_libraries(fastmc PRIVATE ${HDF5_LIBRARIES})
endif()
if(FMC_WITH_ROOT)
  find_package(ROOT REQUIRED COMPONENTS Tree RIO)
  target_compile_definitions(fastmc PRIVATE FMC_WITH_ROOT)
  target_link_libraries(fastmc PRIVATE ROOT::Tree ROOT::RIO)
endif()

# Default location of the data tables; the environment variable FASTMC_DATA overrides it.
target_compile_definitions(fastmc PRIVATE FASTMC_DATA_DIR="${CMAKE_CURRENT_SOURCE_DIR}/data")
target_include_directories(fastmc PUBLIC
  $<BUILD_INTERFACE:${CMAKE_CURRENT_SOURCE_DIR}/include>
)
target_link_libraries(fastmc PUBLIC ${Geant4_LIBRARIES})

# --- examples, spikes, tests --------------------------------------------------
enable_testing()

if(FASTMC_BUILD_EXAMPLES)
  add_subdirectory(examples/detector)
endif()

if(FASTMC_BUILD_EXAMPLES AND FASTMC_BUILD_SPIKES)
  add_subdirectory(spikes)
endif()

if(FASTMC_BUILD_EXAMPLES)
  add_subdirectory(studies)
endif()

option(FASTMC_BUILD_TESTS "Build the validation tests" ON)
if(FASTMC_BUILD_TESTS)
  add_subdirectory(tests)
endif()
