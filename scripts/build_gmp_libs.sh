#!/usr/bin/env bash
set -euo pipefail

GMP_VER="6.3.0"
MPFR_VER="4.2.2"
MPC_VER="1.4.1"
TOOLCHAIN="$NDK_DIR/toolchains/llvm/prebuilt/linux-x86_64"
PREFIX="$HOME/android-prefix"

download_with_fallback() {
  local output="$1"
  shift
  local url

  for url in "$@"; do
    echo "Downloading $url"
    if curl -fSL --connect-timeout 15 --max-time 60 --retry 3 --retry-all-errors "$url" -o "$output"; then
      return 0
    fi
  done

  echo "Failed to download $output from all configured URLs" >&2
  return 1
}

export CC="$TOOLCHAIN/bin/aarch64-linux-android${ANDROID_API}-clang -mno-outline-atomics"
export CXX="$TOOLCHAIN/bin/aarch64-linux-android${ANDROID_API}-clang++ -mno-outline-atomics"
export CFLAGS="-fPIC -O2"
export CXXFLAGS="-fPIC -O2"
export AR="$TOOLCHAIN/bin/llvm-ar"
export RANLIB="$TOOLCHAIN/bin/llvm-ranlib"
export STRIP="$TOOLCHAIN/bin/llvm-strip"

mkdir -p /tmp/gmp-build "$PREFIX"
cd /tmp/gmp-build

download_with_fallback gmp.tar.xz \
  "http://deb.debian.org/debian/pool/main/g/gmp/gmp_${GMP_VER}+dfsg.orig.tar.xz" \
  "https://ftp.osuosl.org/pub/blfs/conglomeration/gmp/gmp-${GMP_VER}.tar.xz"
tar -xf gmp.tar.xz
cd "$(find . -maxdepth 1 -type d -name "gmp-${GMP_VER}*" -print -quit)"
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
curl -fSL -k "https://ftp.gnu.org/gnu/mpc/mpc-${MPC_VER}.tar.xz" -o mpc.tar.xz
tar -xf mpc.tar.xz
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
