#!/usr/bin/env bash
set -euo pipefail

GMP_VER="6.3.0"
MPFR_VER="4.2.1"
MPC_VER="1.4.1"
TOOLCHAIN="$NDK_DIR/toolchains/llvm/prebuilt/linux-x86_64"
PREFIX="$HOME/android-prefix"

export CC="$TOOLCHAIN/bin/aarch64-linux-android${ANDROID_API}-clang -mno-outline-atomics"
export CXX="$TOOLCHAIN/bin/aarch64-linux-android${ANDROID_API}-clang++ -mno-outline-atomics"
export CFLAGS="-fPIC -O2"
export CXXFLAGS="-fPIC -O2"
export AR="$TOOLCHAIN/bin/llvm-ar"
export RANLIB="$TOOLCHAIN/bin/llvm-ranlib"
export STRIP="$TOOLCHAIN/bin/llvm-strip"

mkdir -p /tmp/gmp-build "$PREFIX"
cd /tmp/gmp-build

curl -fSL -k "https://gmplib.org/download/gmp/gmp-${GMP_VER}.tar.xz" -o gmp.tar.xz
tar -xf gmp.tar.xz
cd "gmp-${GMP_VER}"
./configure \
  --host=aarch64-linux-android \
  --prefix="$PREFIX" \
  --disable-shared \
  --enable-static \
  --with-pic
make -j"$(nproc)"
make install

cd /tmp/gmp-build
curl -fSL -k "https://www.mpfr.org/mpfr-${MPFR_VER}/mpfr-${MPFR_VER}.tar.xz" -o mpfr.tar.xz
tar -xf mpfr.tar.xz
cd "mpfr-${MPFR_VER}"
./configure \
  --host=aarch64-linux-android \
  --prefix="$PREFIX" \
  --disable-shared \
  --enable-static \
  --with-pic \
  --with-gmp="$PREFIX"
make -j"$(nproc)"
make install

cd /tmp/gmp-build
curl -fSL -k "https://ftp.gnu.org/gnu/mpc/mpc-${MPC_VER}.tar.gz" -o mpc.tar.gz
tar -xzf mpc.tar.gz
cd "mpc-${MPC_VER}"
./configure \
  --host=aarch64-linux-android \
  --prefix="$PREFIX" \
  --disable-shared \
  --enable-static \
  --with-pic \
  --with-gmp="$PREFIX" \
  --with-mpfr="$PREFIX"
make -j"$(nproc)"
make install
