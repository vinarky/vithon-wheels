#!/usr/bin/env bash
set -euo pipefail

OPENBLAS_VER="0.3.29"
TOOLCHAIN="$NDK_DIR/toolchains/llvm/prebuilt/linux-x86_64"
CC="$TOOLCHAIN/bin/aarch64-linux-android${ANDROID_API}-clang -mno-outline-atomics"
AR="$TOOLCHAIN/bin/llvm-ar"
RANLIB="$TOOLCHAIN/bin/llvm-ranlib"

mkdir -p /tmp/openblas-build
cd /tmp/openblas-build
curl -fSL "https://github.com/OpenMathLib/OpenBLAS/releases/download/v${OPENBLAS_VER}/OpenBLAS-${OPENBLAS_VER}.tar.gz" -o openblas.tar.gz
tar -xzf openblas.tar.gz
cd "OpenBLAS-${OPENBLAS_VER}"

COMMON_ARGS=(
  TARGET=ARMV8
  HOSTCC=gcc
  CC="$CC"
  FC="$FC"
  AR="$AR"
  RANLIB="$RANLIB"
  EXTRALIB="-L$GFORTRAN_LIBDIR -lgfortran -lm"
  USE_THREAD=1
  NUM_THREADS=8
  PREFIX="$HOME/android-prefix"
)

make -j"$(nproc)" "${COMMON_ARGS[@]}" NO_SHARED=1 libs
make -j"$(nproc)" "${COMMON_ARGS[@]}" NO_SHARED=1 netlib
make "${COMMON_ARGS[@]}" NO_SHARED=1 install
"$TOOLCHAIN/bin/llvm-nm" -g --defined-only "$HOME/android-prefix/lib/libopenblas.a" > /tmp/openblas_syms.txt
grep -q "sgetrs_N_single" /tmp/openblas_syms.txt
ln -sf openblas.pc "$HOME/android-prefix/lib/pkgconfig/blas.pc"
ln -sf openblas.pc "$HOME/android-prefix/lib/pkgconfig/lapack.pc"
