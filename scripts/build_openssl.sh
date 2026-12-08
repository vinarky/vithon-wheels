#!/usr/bin/env bash
set -euo pipefail

OPENSSL_VER="3.4.1"
PREFIX="$HOME/android-openssl"
TOOLCHAIN="$NDK_DIR/toolchains/llvm/prebuilt/linux-x86_64"

export ANDROID_NDK_ROOT="$NDK_DIR"
export PATH="$TOOLCHAIN/bin:$PATH"

mkdir -p /tmp/openssl-build "$PREFIX"
cd /tmp/openssl-build

curl -fSL "https://github.com/openssl/openssl/releases/download/openssl-${OPENSSL_VER}/openssl-${OPENSSL_VER}.tar.gz" -o openssl.tar.gz
tar -xzf openssl.tar.gz
cd "openssl-${OPENSSL_VER}"

./Configure android-arm64 -D__ANDROID_API__="$ANDROID_API" --prefix="$PREFIX" no-shared no-tests
make -j"$(nproc)"
make install_sw
