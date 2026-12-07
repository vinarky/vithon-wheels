#!/usr/bin/env bash
set -euo pipefail

OPENBLAS_VER="0.3.29"
TOOLCHAIN="$NDK_DIR/toolchains/llvm/prebuilt/linux-x86_64"
CC="$TOOLCHAIN/bin/aarch64-linux-android${ANDROID_API}-clang"
AR="$TOOLCHAIN/bin/llvm-ar"
RANLIB="$TOOLCHAIN/bin/llvm-ranlib"

mkdir -p /tmp/openblas-build
cd /tmp/openblas-build
curl -fSL "https://github.com/OpenMathLib/OpenBLAS/releases/download/v${OPENBLAS_VER}/OpenBLAS-${OPENBLAS_VER}.tar.gz" -o openblas.tar.gz
tar -xzf openblas.tar.gz
cd "OpenBLAS-${OPENBLAS_VER}"

make -j"$(nproc)" \
  TARGET=ARMV8 \
  HOSTCC=gcc \
  CC="$CC" \
  AR="$AR" \
  RANLIB="$RANLIB" \
  ONLY_CBLAS=1 \
  NOFORTRAN=1 \
  USE_THREAD=1 \
  NUM_THREADS=8 \
  PREFIX="$HOME/android-prefix" \
  libs shared install
