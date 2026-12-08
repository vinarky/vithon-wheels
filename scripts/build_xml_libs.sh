#!/usr/bin/env bash
set -euo pipefail

LIBXML2_VER="2.13.6"
LIBXSLT_VER="1.1.42"
TOOLCHAIN="$NDK_DIR/toolchains/llvm/prebuilt/linux-x86_64"
PREFIX="$HOME/android-prefix"

export CC="$TOOLCHAIN/bin/aarch64-linux-android${ANDROID_API}-clang -mno-outline-atomics"
export CXX="$TOOLCHAIN/bin/aarch64-linux-android${ANDROID_API}-clang++ -mno-outline-atomics"
export CFLAGS="-fPIC -O2"
export CXXFLAGS="-fPIC -O2"
export AR="$TOOLCHAIN/bin/llvm-ar"
export RANLIB="$TOOLCHAIN/bin/llvm-ranlib"
export STRIP="$TOOLCHAIN/bin/llvm-strip"

mkdir -p /tmp/xml-build "$PREFIX"
cd /tmp/xml-build

curl -fSL "https://download.gnome.org/sources/libxml2/2.13/libxml2-${LIBXML2_VER}.tar.xz" -o libxml2.tar.xz
tar -xf libxml2.tar.xz
cd "libxml2-${LIBXML2_VER}"
./configure \
  --host=aarch64-linux-android \
  --prefix="$PREFIX" \
  --disable-shared \
  --enable-static \
  --without-python \
  --without-lzma \
  --without-iconv \
  --with-zlib
make -j"$(nproc)"
make install

cd /tmp/xml-build
curl -fSL "https://download.gnome.org/sources/libxslt/1.1/libxslt-${LIBXSLT_VER}.tar.xz" -o libxslt.tar.xz
tar -xf libxslt.tar.xz
cd "libxslt-${LIBXSLT_VER}"
./configure \
  --host=aarch64-linux-android \
  --prefix="$PREFIX" \
  --disable-shared \
  --enable-static \
  --without-python \
  --with-libxml-prefix="$PREFIX" \
  --without-crypto
make -j"$(nproc)"
make install
