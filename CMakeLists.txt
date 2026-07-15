cmake_minimum_required(VERSION 3.16)
project(touchpad-driver
    VERSION 1.0.0
    DESCRIPTION "ASUS ROG Strix G18 I2C HID touchpad userspace driver"
    LANGUAGES CXX
)

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)

set(CMAKE_POSITION_INDEPENDENT_CODE ON)

# --- Compiler flags ---
if(CMAKE_CXX_COMPILER_ID MATCHES "GNU|Clang")
    add_compile_options(-Wall -Wextra -Wpedantic -Werror)
    if(CMAKE_BUILD_TYPE STREQUAL "Release")
        add_compile_options(-O3 -DNDEBUG)
    elseif(CMAKE_BUILD_TYPE STREQUAL "Debug")
        add_compile_options(-O0 -g -DDEBUG)
    endif()
endif()

# --- Source files ---
set(SOURCES
    src/main.cpp
    src/i2c_hid_device.cpp
    src/uinput_device.cpp
)

set(HEADERS
    src/i2c_hid_device.h
    src/uinput_device.h
)

# --- Executable ---
add_executable(touchpad_driver ${SOURCES} ${HEADERS})

# --- Installation ---
include(GNUInstallDirs)

install(TARGETS touchpad_driver
    RUNTIME DESTINATION ${CMAKE_INSTALL_BINDIR}
)

install(FILES systemd/touchpad-driver.service
    DESTINATION ${CMAKE_INSTALL_PREFIX}/lib/systemd/system
)

# --- Packaging ---
set(CPACK_PACKAGE_NAME "touchpad-driver")
set(CPACK_PACKAGE_VERSION ${PROJECT_VERSION})
set(CPACK_PACKAGE_DESCRIPTION_SUMMARY "ASUS ROG Strix G18 Touchpad Driver")
set(CPACK_GENERATOR "DEB;RPM")
include(CPack)
