# Validation tests. Each test runs a program and checks its output with a
# Python script against a reference.
find_package(Python3 COMPONENTS Interpreter REQUIRED)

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
