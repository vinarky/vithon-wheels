#!/usr/bin/env bash
set -euo pipefail

LIBJPEG_VER="3.1.0"
PREFIX="$HOME/android-prefix"

mkdir -p /tmp/pillow-deps-build "$PREFIX"
cd /tmp/pillow-deps-build

curl -fSL --retry 3 "https://github.com/libjpeg-turbo/libjpeg-turbo/releases/download/${LIBJPEG_VER}/libjpeg-turbo-${LIBJPEG_VER}.tar.gz" -o libjpeg.tar.gz
tar -xzf libjpeg.tar.gz
cd "libjpeg-turbo-${LIBJPEG_VER}"

cmake -S . -B build \
  -DCMAKE_TOOLCHAIN_FILE="$NDK_DIR/build/cmake/android.toolchain.cmake" \
  -DANDROID_ABI=arm64-v8a \
  -DANDROID_PLATFORM="android-${ANDROID_API}" \
  -DCMAKE_BUILD_TYPE=Release \
  -DCMAKE_INSTALL_PREFIX="$PREFIX" \
  -DCMAKE_POSITION_INDEPENDENT_CODE=ON \
  -DCMAKE_C_FLAGS="-mno-outline-atomics" \
  -DENABLE_SHARED=OFF \
  -DENABLE_STATIC=ON \
  -DWITH_TURBOJPEG=OFF
cmake --build build -j"$(nproc)"
cmake --install build
