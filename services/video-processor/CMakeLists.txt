# CMake build configuration for Video Processor
cmake_minimum_required(VERSION 3.20)
project(video_processor VERSION 1.0.0 LANGUAGES CXX)

set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_EXPORT_COMPILE_COMMANDS ON)

# Build type
if(NOT CMAKE_BUILD_TYPE)
    set(CMAKE_BUILD_TYPE Release)
endif()

# Compiler flags
set(CMAKE_CXX_FLAGS_RELEASE "-O3 -DNDEBUG")
set(CMAKE_CXX_FLAGS_DEBUG "-g -O0")

# Find required packages
find_package(PkgConfig REQUIRED)

# FFmpeg libraries
pkg_check_modules(FFMPEG REQUIRED IMPORTED_TARGET
    libavcodec
    libavformat
    libavutil
    libavfilter
    libswscale
    libswresample
)

# gRPC (optional, for service communication)
find_package(gRPC CONFIG)
find_package(Protobuf CONFIG)

# Threads
find_package(Threads REQUIRED)

# Source files
set(SOURCES
    src/main.cpp
    src/caption_overlay.cpp
)

# Create executable
add_executable(video_processor ${SOURCES})

# Include directories
target_include_directories(video_processor PRIVATE
    ${CMAKE_CURRENT_SOURCE_DIR}/src
    ${CMAKE_CURRENT_SOURCE_DIR}/include
)

# Link libraries
target_link_libraries(video_processor PRIVATE
    PkgConfig::FFMPEG
    Threads::Threads
)

# Link gRPC if available
if(gRPC_FOUND)
    target_link_libraries(video_processor PRIVATE
        gRPC::grpc++
        protobuf::libprotobuf
    )
    target_compile_definitions(video_processor PRIVATE GRPC_ENABLED)
endif()

# CUDA support (for NVENC)
include(CheckLanguage)
check_language(CUDA)
if(CMAKE_CUDA_COMPILER)
    enable_language(CUDA)
    find_package(CUDAToolkit)
    if(CUDAToolkit_FOUND)
        target_link_libraries(video_processor PRIVATE CUDA::cudart CUDA::nvEncodeAPI)
        target_compile_definitions(video_processor PRIVATE CUDA_ENABLED)
        message(STATUS "CUDA support enabled")
    endif()
endif()

# Install
install(TARGETS video_processor DESTINATION bin)

# Print configuration
message(STATUS "Build type: ${CMAKE_BUILD_TYPE}")
message(STATUS "C++ Standard: ${CMAKE_CXX_STANDARD}")
message(STATUS "FFmpeg found: ${FFMPEG_FOUND}")
if(gRPC_FOUND)
    message(STATUS "gRPC found")
endif()
