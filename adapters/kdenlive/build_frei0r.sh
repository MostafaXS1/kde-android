#!/usr/bin/env bash
# Cross-compile pure-C/C++ Frei0r v2.3.3 video effects/transitions for Android arm64-v8a.
# Plugins are packaged into nativeLibraryDir as lib_frei0r_<name>.so so Android extracts them
# and MLT's patched frei0r factory loads them via FREI0R_PATH.
set -Eeuo pipefail

PREFIX="${1:?Usage: build_frei0r.sh <install-prefix> [work-dir]}"
WORK="${2:-/tmp/kdenlive-frei0r-build}"
API="${ANDROID_API:-28}"
JOBS="$(nproc 2>/dev/null || echo 4)"

FREI0R_VERSION="${FREI0R_VERSION:-3.10.0}"
FREI0R_URL="https://github.com/dyne/frei0r/archive/refs/tags/v${FREI0R_VERSION}.tar.gz"
STAMP="frei0r-${FREI0R_VERSION}-android-arm64"

if [[ -f "$PREFIX/lib/pkgconfig/frei0r.pc" ]] && grep -q "$STAMP" "$PREFIX/.kdenlive-frei0r-stamp" 2>/dev/null; then
    echo "Frei0r ${FREI0R_VERSION} already installed in $PREFIX"
    exit 0
fi

NDK="${ANDROID_NDK_ROOT:-${ANDROID_NDK:-}}"
[[ -n "$NDK" && -d "$NDK" ]] || { echo "ERROR: ANDROID_NDK_ROOT not set" >&2; exit 1; }

mkdir -p "$PREFIX" "$WORK"
TARBALL="$WORK/frei0r-${FREI0R_VERSION}.tar.gz"
if [[ ! -f "$TARBALL" ]]; then
    echo "Downloading Frei0r v${FREI0R_VERSION}..."
    curl -fL --retry 4 -o "$TARBALL" "$FREI0R_URL"
fi

SRC="$WORK/frei0r-${FREI0R_VERSION}"
BLD="$WORK/frei0r-build"
rm -rf "$SRC" "$BLD"
tar -xf "$TARBALL" -C "$WORK"

cmake -G Ninja -S "$SRC" -B "$BLD" \
    -DCMAKE_TOOLCHAIN_FILE="$NDK/build/cmake/android.toolchain.cmake" \
    -DANDROID_ABI=arm64-v8a \
    -DANDROID_PLATFORM="android-${API}" \
    -DANDROID_STL=c++_shared \
    -DCMAKE_BUILD_TYPE=Release \
    -DCMAKE_INSTALL_PREFIX="$PREFIX" \
    -DWITHOUT_OPENCV=ON \
    -DWITHOUT_GAVL=ON \
    -DWITHOUT_CAIRO=ON \
    -DWITHOUT_OPENGL=ON \
    -DWITHOUT_FACERECOGNITION=ON \
    -DCMAKE_DISABLE_FIND_PACKAGE_Cairo=ON \
    -DCMAKE_DISABLE_FIND_PACKAGE_OpenCV=ON \
    -DCMAKE_DISABLE_FIND_PACKAGE_Gavl=ON \
    -DCMAKE_C_FLAGS="-O3 -fPIC" \
    -DCMAKE_CXX_FLAGS="-O3 -fPIC" \
    -DCMAKE_SHARED_LINKER_FLAGS="-Wl,-z,max-page-size=16384"

cmake --build "$BLD" --parallel "$JOBS"
cmake --install "$BLD"

# Ensure pkg-config frei0r.pc exists even if CMake skips installing it for cross builds.
mkdir -p "$PREFIX/lib/pkgconfig"
if [[ ! -f "$PREFIX/lib/pkgconfig/frei0r.pc" ]]; then
    cat > "$PREFIX/lib/pkgconfig/frei0r.pc" <<EOF
prefix=$PREFIX
exec_prefix=\${prefix}
libdir=\${exec_prefix}/lib
includedir=\${prefix}/include

Name: frei0r
Description: minimalistic plugin API for video sources and filters
Version: $FREI0R_VERSION
Cflags: -I\${includedir}
EOF
fi

COUNT="$(find "$PREFIX/lib/frei0r-1" -name '*.so' 2>/dev/null | wc -l)"
echo "Installed $COUNT Frei0r plugins into $PREFIX/lib/frei0r-1"
[[ "$COUNT" -gt 20 ]] || { echo "ERROR: Unexpectedly few Frei0r plugins built ($COUNT)" >&2; exit 1; }
echo "$STAMP" > "$PREFIX/.kdenlive-frei0r-stamp"
