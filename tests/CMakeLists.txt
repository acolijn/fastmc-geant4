# Validation tests. Each test runs a program and checks its output with a
# Python script against a reference.
find_package(Python3 COMPONENTS Interpreter REQUIRED)

# Python tests that need no Geant4 (also run by GitHub Actions, workflow python).
add_test(NAME python_unit
  COMMAND ${Python3_EXECUTABLE} -m pytest ${CMAKE_CURRENT_SOURCE_DIR}/python -q)

set(FASTMC_DATA ${PROJECT_SOURCE_DIR}/data)

add_executable(test_compton test_compton.cc)
target_link_libraries(test_compton PRIVATE fastmc)

add_test(NAME step1_compton
  COMMAND ${Python3_EXECUTABLE} ${CMAKE_CURRENT_SOURCE_DIR}/check_compton.py
          --exe $<TARGET_FILE:test_compton> --data ${FASTMC_DATA})

if(TARGET detector)
  add_test(NAME step1_attenuation
    COMMAND ${Python3_EXECUTABLE} ${CMAKE_CURRENT_SOURCE_DIR}/check_attenuation.py
            --exe $<TARGET_FILE:detector>
            --macro ${CMAKE_CURRENT_SOURCE_DIR}/macros/dump_attenuation.mac
            --data ${FASTMC_DATA})
endif()

# Step 2: ray tracer and fiducial volume. No run manager needed.
if(TARGET detector_common)
  add_executable(test_raytracer test_raytracer.cc)
  target_link_libraries(test_raytracer PRIVATE detector_common)
  foreach(mode paper layers asymmetric)
    add_test(NAME step2_raytracer_${mode} COMMAND test_raytracer ${mode})
  endforeach()
endif()

# Step 3: kernel for gammas with one forced interaction, against reference
# histograms made with the original Python FastMC code (make_python_reference.py).
if(TARGET detector)
  add_test(NAME step3_kernel_python
    COMMAND ${Python3_EXECUTABLE} ${CMAKE_CURRENT_SOURCE_DIR}/check_kernel.py
            --exe $<TARGET_FILE:detector>
            --macro ${CMAKE_CURRENT_SOURCE_DIR}/macros/kernel_gamma_1MeV.mac
            --data ${FASTMC_DATA}
            --reference ${CMAKE_CURRENT_SOURCE_DIR}/reference/python_gamma_1MeV_fixphi.json)
endif()

# Step 4: recoil window and several forced interactions. Consistency of the
# window sampling, and comparison with the original Python FastMC code.
if(TARGET detector)
  add_test(NAME step4_window
    COMMAND ${Python3_EXECUTABLE} ${CMAKE_CURRENT_SOURCE_DIR}/check_window.py
            --exe $<TARGET_FILE:detector>
            --macro ${CMAKE_CURRENT_SOURCE_DIR}/macros/kernel_window_1MeV.mac
            --data ${FASTMC_DATA}
            --reference-dir ${CMAKE_CURRENT_SOURCE_DIR}/reference)
endif()

# Step 5: kernel against plain Geant4 with matched physics, plain Geant4
# reference mode (FmcAnalogScorer), analysis module.
if(TARGET detector)
  add_test(NAME step5_geant4
    COMMAND ${Python3_EXECUTABLE} ${CMAKE_CURRENT_SOURCE_DIR}/check_geant4.py
            --exe $<TARGET_FILE:detector> --data ${FASTMC_DATA})
endif()

# Step 5o: output formats. ROOT is included if the library was built with it.
if(TARGET detector)
  set(FMC_TEST_FORMATS csv)
  if(FMC_WITH_HDF5)
    list(APPEND FMC_TEST_FORMATS h5)
  endif()
  if(FMC_WITH_ROOT)
    list(APPEND FMC_TEST_FORMATS root)
  endif()
  add_test(NAME step5o_output
    COMMAND ${Python3_EXECUTABLE} ${CMAKE_CURRENT_SOURCE_DIR}/check_output.py
            --exe $<TARGET_FILE:detector> --data ${FASTMC_DATA} --formats ${FMC_TEST_FORMATS})
endif()

# Step 5a: shell binding and Doppler broadening against G4LivermoreComptonModel.
# compton_models: single Compton scatters with the Compton models of Geant4.
if(TARGET detector_common)
  add_executable(compton_models compton_models/compton_models.cc)
  target_link_libraries(compton_models PRIVATE detector_common)
endif()
if(TARGET detector AND TARGET compton_models)
  add_test(NAME step5a_doppler
    COMMAND ${Python3_EXECUTABLE} ${CMAKE_CURRENT_SOURCE_DIR}/check_doppler.py
            --exe $<TARGET_FILE:detector> --study $<TARGET_FILE:compton_models>
            --macro ${CMAKE_CURRENT_SOURCE_DIR}/compton_models/compton_models.mac
            --data ${FASTMC_DATA})
endif()

# Step 5d: dashboard, program fmc, run document (replaces the test of step 5b).
if(TARGET detector)
  add_test(NAME step5d_dashboard
    COMMAND ${Python3_EXECUTABLE} ${CMAKE_CURRENT_SOURCE_DIR}/check_dashboard.py
            --exe $<TARGET_FILE:detector>)
  # Form setting hp_doppler: Doppler broadening of the Geant4 neutron cross-sections.
  add_test(NAME step5d_hp_doppler
    COMMAND ${Python3_EXECUTABLE} ${CMAKE_CURRENT_SOURCE_DIR}/check_hp_doppler.py
            --exe $<TARGET_FILE:detector>)
  # Russian roulette on kernel calls: off changes nothing, on keeps the rate (gammas, neutrons).
  add_test(NAME step10_roulette
    COMMAND ${Python3_EXECUTABLE} ${CMAKE_CURRENT_SOURCE_DIR}/check_roulette.py
            --exe $<TARGET_FILE:detector>)
  # Optical-depth cut on the Rayleigh scatters of the kernel: same rates, fewer scatters.
  add_test(NAME step10r_rayleigh_cut
    COMMAND ${Python3_EXECUTABLE} ${CMAKE_CURRENT_SOURCE_DIR}/check_rayleigh_cut.py
            --exe $<TARGET_FILE:detector>)
  # Step 5e: runs of several jobs, merge, HTCondor and a store over ssh (stand-ins in tests/fake).
  add_test(NAME step5e_stbc
    COMMAND ${Python3_EXECUTABLE} ${CMAKE_CURRENT_SOURCE_DIR}/check_stbc.py
            --exe $<TARGET_FILE:detector>)
endif()

# Step 5c: electrons of the forced interactions followed by Geant4.
# Step 6: scatters in passive materials, preset "shielded".
if(TARGET detector)
  add_test(NAME step5c_electrons
    COMMAND ${Python3_EXECUTABLE} ${CMAKE_CURRENT_SOURCE_DIR}/check_electrons.py
            --exe $<TARGET_FILE:detector> --data ${FASTMC_DATA})
  add_test(NAME step6_passive
    COMMAND ${Python3_EXECUTABLE} ${CMAKE_CURRENT_SOURCE_DIR}/check_passive.py
            --exe $<TARGET_FILE:detector> --data ${FASTMC_DATA})
  add_test(NAME step6f_followout
    COMMAND ${Python3_EXECUTABLE} ${CMAKE_CURRENT_SOURCE_DIR}/check_followout.py
            --exe $<TARGET_FILE:detector> --data ${FASTMC_DATA})
  add_test(NAME step6r_rayleigh
    COMMAND ${Python3_EXECUTABLE} ${CMAKE_CURRENT_SOURCE_DIR}/check_rayleigh.py
            --exe $<TARGET_FILE:detector> --data ${FASTMC_DATA})
  add_test(NAME step6g_guards
    COMMAND ${Python3_EXECUTABLE} ${CMAKE_CURRENT_SOURCE_DIR}/check_guards.py
            --exe $<TARGET_FILE:detector> --data ${FASTMC_DATA})
  add_test(NAME step6n_old_names
    COMMAND ${Python3_EXECUTABLE} ${CMAKE_CURRENT_SOURCE_DIR}/check_old_names.py
            --exe $<TARGET_FILE:detector> --data ${FASTMC_DATA})
  add_test(NAME step6a_argon
    COMMAND ${Python3_EXECUTABLE} ${CMAKE_CURRENT_SOURCE_DIR}/check_argon.py
            --exe $<TARGET_FILE:detector> --data ${FASTMC_DATA})
  add_test(NAME step6s_start
    COMMAND ${Python3_EXECUTABLE} ${CMAKE_CURRENT_SOURCE_DIR}/check_start.py
            --exe $<TARGET_FILE:detector> --data ${FASTMC_DATA})
  add_test(NAME step7_neutron
    COMMAND ${Python3_EXECUTABLE} ${CMAKE_CURRENT_SOURCE_DIR}/check_neutron.py
            --exe $<TARGET_FILE:detector> --data ${FASTMC_DATA})
  add_test(NAME step7c_neutron_cryostat
    COMMAND ${Python3_EXECUTABLE} ${CMAKE_CURRENT_SOURCE_DIR}/check_neutron_cryostat.py
            --exe $<TARGET_FILE:detector> --data ${FASTMC_DATA})
  add_test(NAME step6c_companions
    COMMAND ${Python3_EXECUTABLE} ${CMAKE_CURRENT_SOURCE_DIR}/check_companions.py
            --exe $<TARGET_FILE:detector> --data ${FASTMC_DATA})
  add_test(NAME step9_framework
    COMMAND ${Python3_EXECUTABLE} ${CMAKE_CURRENT_SOURCE_DIR}/check_framework.py
            --exe $<TARGET_FILE:detector> --data ${FASTMC_DATA})
  add_test(NAME step9q_physics_sample
    COMMAND ${Python3_EXECUTABLE} ${CMAKE_CURRENT_SOURCE_DIR}/check_physics_sample.py
            --exe $<TARGET_FILE:detector> --data ${FASTMC_DATA})
  add_test(NAME step9s_size_presets
    COMMAND ${Python3_EXECUTABLE} ${CMAKE_CURRENT_SOURCE_DIR}/check_sizes.py
            --exe $<TARGET_FILE:detector> --data ${FASTMC_DATA})
  add_test(NAME step9p_physics_tables
    COMMAND ${Python3_EXECUTABLE} ${CMAKE_CURRENT_SOURCE_DIR}/check_physics.py
            --exe $<TARGET_FILE:detector> --data ${FASTMC_DATA} --formats ${FMC_TEST_FORMATS})
endif()

# Label "quick": the tests run on every pull request (workflow build, in parallel: about
# 3 minutes). The whole suite runs every night and on demand (workflow full).
foreach(name python_unit step1_compton step1_attenuation step2_raytracer_paper
             step2_raytracer_layers step2_raytracer_asymmetric step3_kernel_python step5_geant4
             step5o_output step5c_electrons step5d_dashboard step5d_hp_doppler step10_roulette step10r_rayleigh_cut step6g_guards
             step6n_old_names step6a_argon step6f_followout step6s_start step9_framework step9p_physics_tables step9q_physics_sample
             step9s_size_presets)
  if(TEST ${name})
    set_tests_properties(${name} PROPERTIES LABELS quick)
  endif()
endforeach()
