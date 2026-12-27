cmake_minimum_required(VERSION 3.20)

project(BakuganDotCRecomp
    VERSION 0.1.0
    LANGUAGES C CXX
    DESCRIPTION "Bakugan: Defenders of the Core (PS3) native PC recompilation"
)

# ---------------------------------------------------------------------------
# Language standards & compiler guard
# ---------------------------------------------------------------------------
set(CMAKE_C_STANDARD 17)
set(CMAKE_C_STANDARD_REQUIRED ON)
set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)

if(WIN32 AND MSVC AND NOT CMAKE_CXX_COMPILER_ID MATCHES "Clang")
    message(FATAL_ERROR
        "Plain MSVC cl.exe is not supported by ps3recomp lifted code "
        "(__int128, __atomic_*, __attribute__((musttail))).\n"
        "Configure with Visual Studio's clang-cl.exe (or run Build-Windows.cmd / "
        "scripts/build-windows.ps1).")
endif()

if(NOT CMAKE_GENERATOR MATCHES "Ninja" AND NOT DEFINED ENV{CMAKE_GENERATOR})
    message(STATUS "Tip: use -G Ninja for much faster builds")
endif()

# ---------------------------------------------------------------------------
# Region selection: AUTO | US (BLUS30577) | EU (BLES01036) | SMOKE
# ---------------------------------------------------------------------------
set(DOTC_REGION "AUTO" CACHE STRING
    "Target disc build: AUTO, US (BLUS30577), EU (BLES01036), or SMOKE")
set_property(CACHE DOTC_REGION PROPERTY STRINGS AUTO US EU SMOKE)
string(TOUPPER "${DOTC_REGION}" DOTC_REGION_UPPER)

if(DOTC_REGION_UPPER STREQUAL "US")
    set(_default_recomp_dir "${CMAKE_CURRENT_SOURCE_DIR}/recompiled-us")
    set(_default_spu_dir    "${CMAKE_CURRENT_SOURCE_DIR}/spu-us")
    set(_exe_output_name    "BakuganDotCRecomp-US")
    set(_region_define      "DOTC_REGION_US=1")
elseif(DOTC_REGION_UPPER STREQUAL "EU")
    set(_default_recomp_dir "${CMAKE_CURRENT_SOURCE_DIR}/recompiled-eu")
    set(_default_spu_dir    "${CMAKE_CURRENT_SOURCE_DIR}/spu-eu")
    set(_exe_output_name    "BakuganDotCRecomp-EU")
    set(_region_define      "DOTC_REGION_EU=1")
elseif(DOTC_REGION_UPPER STREQUAL "SMOKE")
    set(_default_recomp_dir "${CMAKE_CURRENT_SOURCE_DIR}/recompiled-smoke")
    set(_default_spu_dir    "${CMAKE_CURRENT_SOURCE_DIR}/spu-smoke")
    set(_exe_output_name    "BakuganDotCRecomp-Smoke")
    set(_region_define      "DOTC_REGION_SMOKE=1")
elseif(DOTC_REGION_UPPER STREQUAL "AUTO")
    set(_default_recomp_dir "${CMAKE_CURRENT_SOURCE_DIR}/recompiled")
    set(_default_spu_dir    "${CMAKE_CURRENT_SOURCE_DIR}/spu")
    set(_exe_output_name    "BakuganDotCRecomp")
    set(_region_define      "DOTC_REGION_AUTO=1")
else()
    message(FATAL_ERROR
        "Unknown DOTC_REGION='${DOTC_REGION}'. Expected AUTO, US, EU, or SMOKE.")
endif()

# ---------------------------------------------------------------------------
# Toolkit & lifted source directories
# ---------------------------------------------------------------------------
set(PS3RECOMP_DIR "${CMAKE_CURRENT_SOURCE_DIR}/../third_party/ps3recomp" CACHE PATH
    "Path to pinned sp00nznet/ps3recomp checkout (run tools/setup_sdk.py)")
get_filename_component(PS3RECOMP_DIR "${PS3RECOMP_DIR}" ABSOLUTE)

set(RECOMP_DIR "${_default_recomp_dir}" CACHE PATH
    "Directory holding ppu_recomp.h and the lifted PPU translation units")
get_filename_component(RECOMP_DIR "${RECOMP_DIR}" ABSOLUTE)

message(STATUS "DOTC region:     ${DOTC_REGION_UPPER}")
message(STATUS "ps3recomp SDK:   ${PS3RECOMP_DIR}")
message(STATUS "Lifted PPU dir:  ${RECOMP_DIR}")

if(NOT EXISTS "${PS3RECOMP_DIR}/CMakeLists.txt")
    message(FATAL_ERROR
        "ps3recomp SDK not found at: ${PS3RECOMP_DIR}\n"
        "Run 'python tools/setup_sdk.py' (or scripts/setup-windows.ps1) first, "
        "or pass -DPS3RECOMP_DIR=<path>.")
endif()

if(NOT EXISTS "${RECOMP_DIR}/ppu_recomp.h")
    message(FATAL_ERROR
        "No ppu_recomp.h found in: ${RECOMP_DIR}\n"
        "Run 'python tools/analyze_and_lift.py' with your decrypted EBOOT.elf "
        "(or 'python tools/verify_smoke.py' to test the toolchain without a disc), "
        "or pass -DRECOMP_DIR=<path>.")
endif()

file(GLOB RECOMP_SOURCES CONFIGURE_DEPENDS
    "${RECOMP_DIR}/*.c"
    "${RECOMP_DIR}/*.cpp"
)
# Prevent duplicate compilation when ppu_hle_nids.cpp is pre-generated inside RECOMP_DIR.
list(FILTER RECOMP_SOURCES EXCLUDE REGEX "/ppu_hle_nids\\.cpp$")

if(NOT RECOMP_SOURCES)
    message(FATAL_ERROR
        "${RECOMP_DIR} has ppu_recomp.h but no lifted .c/.cpp sources beside it.")
endif()
list(LENGTH RECOMP_SOURCES RECOMP_SOURCE_COUNT)
message(STATUS "Lifted PPU TUs:  ${RECOMP_SOURCE_COUNT} file(s)")

# ---------------------------------------------------------------------------
# ps3recomp runtime library
# ---------------------------------------------------------------------------
add_subdirectory("${PS3RECOMP_DIR}" "${CMAKE_BINARY_DIR}/ps3recomp_sdk"
                 EXCLUDE_FROM_ALL)

# ---------------------------------------------------------------------------
# HLE NID -> handler table
# ---------------------------------------------------------------------------
if(EXISTS "${RECOMP_DIR}/ppu_hle_nids.cpp")
    set(HLE_NID_TABLE "${RECOMP_DIR}/ppu_hle_nids.cpp")
    message(STATUS "HLE NID table:   ${HLE_NID_TABLE} (pre-generated)")
else()
    find_package(Python3 COMPONENTS Interpreter REQUIRED)
    set(HLE_NID_TABLE "${CMAKE_CURRENT_BINARY_DIR}/ppu_hle_nids.cpp")
    file(GLOB_RECURSE HLE_NID_SOURCES CONFIGURE_DEPENDS
        "${PS3RECOMP_DIR}/libs/*.c")
    set(HLE_NID_SOURCE_LIST "${CMAKE_CURRENT_BINARY_DIR}/hle_nid_sources.txt")
    file(GENERATE OUTPUT "${HLE_NID_SOURCE_LIST}" CONTENT "${HLE_NID_SOURCES}\n")
    add_custom_command(
        OUTPUT "${HLE_NID_TABLE}"
        COMMAND "${Python3_EXECUTABLE}"
                "${PS3RECOMP_DIR}/tools/gen_hle_nids.py"
                --out "${HLE_NID_TABLE}" --all
        DEPENDS "${PS3RECOMP_DIR}/tools/gen_hle_nids.py"
                "${PS3RECOMP_DIR}/tools/nid_database.py"
                ${HLE_NID_SOURCES} "${HLE_NID_SOURCE_LIST}"
        COMMENT "Generating ps3recomp HLE NID -> handler table")
    message(STATUS "HLE NID table:   auto-generated at build time")
endif()

# ---------------------------------------------------------------------------
# Per-game PPU boot scaffold (compiled against this title's ppu_recomp.h)
# ---------------------------------------------------------------------------
set(PS3RECOMP_SCAFFOLD
    "${PS3RECOMP_DIR}/runtime/ppu/ppu_loader.cpp"
    "${PS3RECOMP_DIR}/runtime/ppu/ppu_hle.cpp"
    "${PS3RECOMP_DIR}/runtime/ppu/ppu_fs.cpp"
    "${PS3RECOMP_DIR}/runtime/ppu/ppu_sysprx.cpp"
)

# ---------------------------------------------------------------------------
# Lifted SPU programs (auto-discovery via PORT_SPU_INPUTS or manual SPU_DIR)
# ---------------------------------------------------------------------------
set(SPU_DIR "${_default_spu_dir}" CACHE PATH
    "Directory holding lifted SPU images (<SPU_DIR>/<image>/spu_recomp.c)")
option(PORT_ENABLE_SPU "Compile and register lifted SPU workloads" ON)
set(PORT_SPU_INPUTS "" CACHE STRING
    "Decrypted ELF/PRX inputs for automatic SPU ELF discovery and lifting")

set(SPU_SOURCES "")
if(PORT_ENABLE_SPU AND PORT_SPU_INPUTS)
    include("${PS3RECOMP_DIR}/cmake/PS3RecompSPU.cmake")
    ps3recomp_generate_spu("${CMAKE_CURRENT_BINARY_DIR}/generated_spu" ${PORT_SPU_INPUTS})
    list(APPEND SPU_SOURCES ${SPU_GENERATED_SOURCES}
         "${PS3RECOMP_DIR}/runtime/spu/spu_dispatch_mt.c")
elseif(PORT_ENABLE_SPU AND NOT DOTC_REGION_UPPER STREQUAL "SMOKE")
    file(GLOB SPU_LIFTED CONFIGURE_DEPENDS "${SPU_DIR}/*/spu_recomp.c")
    if(SPU_LIFTED)
        list(LENGTH SPU_LIFTED SPU_IMAGE_COUNT)
        message(STATUS "Lifted SPU:      ${SPU_IMAGE_COUNT} image(s) from ${SPU_DIR}")
        list(APPEND SPU_SOURCES ${SPU_LIFTED}
             "${PS3RECOMP_DIR}/runtime/spu/spu_dispatch_mt.c")
        foreach(gen IN ITEMS
            spu_workloads.c
            spu_audio_overlays.c
            jobmods_register.c
            taskset_policy_bytes.c)
            if(EXISTS "${SPU_DIR}/${gen}")
                list(APPEND SPU_SOURCES "${SPU_DIR}/${gen}")
            endif()
        endforeach()
    else()
        message(STATUS "Lifted SPU:      none in ${SPU_DIR} (SPU_INTERP_UNLIFTED fallback active)")
    endif()
endif()

# ---------------------------------------------------------------------------
# Executable target
# ---------------------------------------------------------------------------
add_executable(${PROJECT_NAME}
    main.cpp
    stubs.cpp
    port_extension.cpp
    ${PS3RECOMP_SCAFFOLD}
    ${HLE_NID_TABLE}
    ${RECOMP_SOURCES}
    ${SPU_SOURCES}
)

set_target_properties(${PROJECT_NAME} PROPERTIES
    OUTPUT_NAME "${_exe_output_name}"
    LINKER_LANGUAGE CXX
)

target_compile_definitions(${PROJECT_NAME} PRIVATE ${_region_define})

if(SPU_SOURCES)
    set_source_files_properties(${SPU_SOURCES} PROPERTIES
        INCLUDE_DIRECTORIES "${PS3RECOMP_DIR}/runtime/spu"
        COMPILE_DEFINITIONS SPU_USE_DISPATCH_MT)
    if(NOT MSVC OR CMAKE_CXX_COMPILER_ID MATCHES "Clang")
        set_source_files_properties(${SPU_SOURCES} PROPERTIES COMPILE_OPTIONS "-O2")
    endif()
endif()

target_include_directories(${PROJECT_NAME} PRIVATE
    "${RECOMP_DIR}"
    "${PS3RECOMP_DIR}/include"
    "${PS3RECOMP_DIR}/runtime/ppu"
    "${PS3RECOMP_DIR}/runtime/spu"
    "${PS3RECOMP_DIR}/runtime/memory"
    "${PS3RECOMP_DIR}/runtime/syscalls"
    "${PS3RECOMP_DIR}/runtime/platform"
    "${PS3RECOMP_DIR}/libs/video"
    "${PS3RECOMP_DIR}/libs/system"
    "${PS3RECOMP_DIR}/libs/input"
    "${PS3RECOMP_DIR}/libs/audio"
    "${PS3RECOMP_DIR}/libs/misc"
    "${CMAKE_CURRENT_SOURCE_DIR}"
)

target_link_libraries(${PROJECT_NAME} PRIVATE ps3recomp_runtime)

if(WIN32)
    target_link_libraries(${PROJECT_NAME} PRIVATE
        dbghelp
        user32
        gdi32
        winmm
    )
    if(MSVC AND EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/app.manifest")
        target_link_options(${PROJECT_NAME} PRIVATE
            "/MANIFEST:EMBED"
            "/MANIFESTINPUT:${CMAKE_CURRENT_SOURCE_DIR}/app.manifest"
        )
    endif()
endif()

# ---------------------------------------------------------------------------
# Compiler flags for host + generated lifted TUs
# ---------------------------------------------------------------------------
if(MSVC AND CMAKE_CXX_COMPILER_ID MATCHES "Clang")
    # Windows clang-cl driver
    target_compile_options(${PROJECT_NAME} PRIVATE
        /W3 /wd4100 /wd4244 /wd4267
        /Zc:__cplusplus
        /clang:-fno-strict-aliasing
        /clang:-fwrapv
        $<$<NOT:$<CONFIG:Debug,Release,RelWithDebInfo,MinSizeRel>>:/O1>
    )
    target_compile_definitions(${PROJECT_NAME} PRIVATE _CRT_SECURE_NO_WARNINGS)
    set_source_files_properties(${RECOMP_SOURCES} PROPERTIES
        COMPILE_OPTIONS "/w;/bigobj;/clang:-ffp-contract=off")
elseif(CMAKE_CXX_COMPILER_ID MATCHES "Clang|GNU")
    target_compile_options(${PROJECT_NAME} PRIVATE
        -Wall -Wextra -Wno-unused-parameter
        -fno-strict-aliasing
        -fwrapv
        $<$<NOT:$<CONFIG:Debug,Release,RelWithDebInfo,MinSizeRel>>:-O1>
    )
    set_source_files_properties(${RECOMP_SOURCES} PROPERTIES
        COMPILE_OPTIONS "-w;-ffp-contract=off")
endif()

# ---------------------------------------------------------------------------
# Optional external extensions (-DPORT_EXTENSIONS=...)
# ---------------------------------------------------------------------------
include("${CMAKE_CURRENT_SOURCE_DIR}/cmake/PortExtensions.cmake")
port_apply_extensions(${PROJECT_NAME})

install(TARGETS ${PROJECT_NAME} RUNTIME DESTINATION bin)
