# Video Processor Service - Dockerfile
# Multi-stage build for C++ with FFmpeg and CUDA

# Build stage
FROM nvidia/cuda:12.2-devel-ubuntu22.04 AS builder

# Install build dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    cmake \
    pkg-config \
    libavcodec-dev \
    libavformat-dev \
    libavutil-dev \
    libavfilter-dev \
    libswscale-dev \
    libswresample-dev \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /build

# Copy source files
COPY CMakeLists.txt .
COPY src/ ./src/

# Build
RUN mkdir build && cd build \
    && cmake -DCMAKE_BUILD_TYPE=Release .. \
    && make -j$(nproc)

# Runtime stage
FROM nvidia/cuda:12.2-runtime-ubuntu22.04

# Install runtime dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
    ffmpeg \
    libavcodec59 \
    libavformat59 \
    libavutil57 \
    libavfilter8 \
    libswscale6 \
    libswresample4 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Copy binary from builder
COPY --from=builder /build/build/video_processor .

# Create directories
RUN mkdir -p /tmp/clips /tmp/buffer

# Run the service
CMD ["./video_processor"]
