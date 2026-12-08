#!/usr/bin/env bash
set -euo pipefail

GEOS_VER="3.13.0"
PREFIX="$HOME/android-prefix"

mkdir -p /tmp/geos-build "$PREFIX"
cd /tmp/geos-build

curl -fSL --retry 3 "https://github.com/libgeos/geos/releases/download/${GEOS_VER}/geos-${GEOS_VER}.tar.bz2" -o geos.tar.bz2
tar -xjf geos.tar.bz2
cd "geos-${GEOS_VER}"

cmake -S . -B build \
  -DCMAKE_TOOLCHAIN_FILE="$NDK_DIR/build/cmake/android.toolchain.cmake" \
  -DANDROID_ABI=arm64-v8a \
  -DANDROID_PLATFORM="android-${ANDROID_API}" \
  -DANDROID_STL=c++_static \
  -DCMAKE_BUILD_TYPE=Release \
  -DCMAKE_INSTALL_PREFIX="$PREFIX" \
  -DCMAKE_POSITION_INDEPENDENT_CODE=ON \
  -DCMAKE_C_FLAGS="-mno-outline-atomics" \
  -DCMAKE_CXX_FLAGS="-mno-outline-atomics" \
  -DBUILD_SHARED_LIBS=OFF \
  -DBUILD_TESTING=OFF
cmake --build build -j"$(nproc)"
cmake --install build
