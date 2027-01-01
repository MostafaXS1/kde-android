#!/usr/bin/env bash
# Cross-compile GNU Scientific Library (ampl/gsl 2.7.0 CMake fork) for Android.
# Used by LabPlot (GSL is a required dependency for numerical analysis/fitting).
set -Eeuo pipefail

PREFIX="${1:?Usage: build_gsl.sh <install-prefix> [work-dir]}"
WORK="${2:-/tmp/kdenlive-gsl-build}"
VERSION="${GSL_VERSION:-2.7.0}"
URL="https://github.com/ampl/gsl/archive/v${VERSION}.tar.gz"
SHA256="8a584e671931e975758d2e156c0ab7838af7cf02a984bfab5c545464615c8214"
STAMP="$PREFIX/.stamp-gsl-${VERSION}"
API="${ANDROID_API:-28}"
_SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=abi.sh
source "$_SCRIPT_DIR/abi.sh"
JOBS="$(nproc 2>/dev/null || echo 4)"

if [[ -f "$STAMP" && -f "$PREFIX/lib/libgsl.a" && -f "$PREFIX/lib/libgslcblas.a" \
      && -f "$PREFIX/include/gsl/gsl_math.h" ]]; then
    echo "GSL ${VERSION} already installed in $PREFIX"
    exit 0
fi

NDK="${ANDROID_NDK_ROOT:-${ANDROID_NDK:-}}"
[[ -n "$NDK" && -d "$NDK" ]] || { echo "ERROR: ANDROID_NDK_ROOT not set" >&2; exit 1; }

mkdir -p "$PREFIX" "$WORK"
TAR="$WORK/gsl-${VERSION}.tar.gz"
if [[ ! -f "$TAR" ]] || ! printf '%s  %s\n' "$SHA256" "$TAR" | sha256sum -c - >/dev/null 2>&1; then
    rm -f "$TAR"
    curl -fSL --retry 3 --retry-delay 5 "$URL" -o "$TAR"
fi
printf '%s  %s\n' "$SHA256" "$TAR" | sha256sum -c -

rm -rf "$WORK/src" "$WORK/build"
mkdir -p "$WORK/src"
tar -xzf "$TAR" -C "$WORK/src" --strip-components=1

cmake -G Ninja -S "$WORK/src" -B "$WORK/build" \
    -DCMAKE_TOOLCHAIN_FILE="$NDK/build/cmake/android.toolchain.cmake" \
    -DANDROID_ABI="$ABI" \
    -DANDROID_PLATFORM="android-${API}" \
    -DANDROID_STL=c++_shared \
    -DCMAKE_BUILD_TYPE=Release \
    -DCMAKE_INSTALL_PREFIX="$PREFIX" \
    -DCMAKE_IGNORE_PATH="$NDK/toolchains/llvm/prebuilt/linux-x86_64/lib" \
    -DCMAKE_POLICY_VERSION_MINIMUM=3.5 \
    -DCMAKE_POSITION_INDEPENDENT_CODE=ON \
    -DBUILD_SHARED_LIBS=OFF \
    -DGSL_DISABLE_TESTS=ON \
    -DNO_AMPL_BINDINGS=ON
cmake --build "$WORK/build" --parallel "$JOBS"
cmake --install "$WORK/build"

for f in "$PREFIX/lib/libgsl.a" "$PREFIX/lib/libgslcblas.a" "$PREFIX/include/gsl/gsl_math.h"; do
    [[ -f "$f" ]] || { echo "ERROR: GSL output missing: $f" >&2; exit 1; }
done

touch "$STAMP"
echo "Installed GSL ${VERSION} (${ABI}) into $PREFIX"
