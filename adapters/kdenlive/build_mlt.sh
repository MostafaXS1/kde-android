#!/usr/bin/env bash
# Cross-compile MLT v7.42.0 for Android arm64-v8a against MediaCodec FFmpeg + Qt6.
set -Eeuo pipefail

PREFIX="${1:?Usage: build_mlt.sh <install-prefix> <craft-root> <ffmpeg-prefix> [work-dir]}"
CRAFT_ROOT="${2:?}"
FFMPEG_PREFIX="${3:?}"
WORK="${4:-/tmp/kdenlive-mlt-build}"
JOBS="$(nproc 2>/dev/null || echo 4)"
API="${ANDROID_API:-28}"

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
MLT_VERSION="${MLT_VERSION:-7.42.0}"
MLT_URL="https://github.com/mltframework/mlt/archive/refs/tags/v${MLT_VERSION}.tar.gz"

if [[ -f "$PREFIX/lib/cmake/Mlt7/Mlt7Config.cmake" ]] && grep -q "$MLT_VERSION" "$PREFIX/.kdenlive-mlt-stamp" 2>/dev/null; then
    echo "MLT ${MLT_VERSION} already installed in $PREFIX"
    exit 0
fi

NDK="${ANDROID_NDK_ROOT:-${ANDROID_NDK:-}}"
[[ -n "$NDK" && -d "$NDK" ]] || { echo "ERROR: ANDROID_NDK_ROOT not set" >&2; exit 1; }

mkdir -p "$PREFIX" "$WORK"
TARBALL="$WORK/mlt-${MLT_VERSION}.tar.gz"
if [[ ! -f "$TARBALL" ]]; then
    echo "Downloading MLT v${MLT_VERSION}..."
    curl -fL --retry 4 -o "$TARBALL" "$MLT_URL"
fi

SRC_DIR="$WORK/mlt-${MLT_VERSION}"
rm -rf "$SRC_DIR"
tar -xf "$TARBALL" -C "$WORK"

python3 "$SCRIPT_DIR/patch_mlt.py" "$SRC_DIR"

BUILD_DIR="$WORK/mlt-build"
rm -rf "$BUILD_DIR"

export PKG_CONFIG_LIBDIR="$FFMPEG_PREFIX/lib/pkgconfig:$CRAFT_ROOT/lib/pkgconfig:$PREFIX/lib/pkgconfig"
export PKG_CONFIG_PATH="$PKG_CONFIG_LIBDIR"

cmake -G Ninja -S "$SRC_DIR" -B "$BUILD_DIR" \
    -DCMAKE_TOOLCHAIN_FILE="$NDK/build/cmake/android.toolchain.cmake" \
    -DANDROID_ABI=arm64-v8a \
    -DANDROID_PLATFORM="android-${API}" \
    -DANDROID_STL=c++_shared \
    -DCMAKE_BUILD_TYPE=Release \
    -DCMAKE_INSTALL_PREFIX="$PREFIX" \
    -DCMAKE_PREFIX_PATH="$CRAFT_ROOT;$FFMPEG_PREFIX;$PREFIX" \
    -DQT_HOST_PATH="${QT_HOST_PATH:-/opt/nativetooling}" \
    -DCMAKE_FIND_ROOT_PATH_MODE_LIBRARY=BOTH \
    -DCMAKE_FIND_ROOT_PATH_MODE_INCLUDE=BOTH \
    -DCMAKE_FIND_ROOT_PATH_MODE_PACKAGE=BOTH \
    -DCMAKE_CXX_FLAGS="-D_XOPEN_SOURCE=700 -O3" \
    -DCMAKE_C_FLAGS="-O3" \
    -DCMAKE_SHARED_LINKER_FLAGS="-Wl,-z,max-page-size=16384" \
    -DRELOCATABLE=ON \
    -DWINDOWS_DEPLOY=OFF \
    -DBUILD_TESTING=OFF \
    -DMOD_AVFORMAT=ON \
    -DMOD_CORE=ON \
    -DMOD_XML=ON \
    -DMOD_QT=OFF \
    -DMOD_QT6=ON \
    -DMOD_PLUS=ON \
    -DMOD_PLUSGPL=ON \
    -DMOD_NORMALIZE=ON \
    -DMOD_FREI0R=OFF \
    -DMOD_GDK=OFF \
    -DMOD_GLAXNIMATE_QT6=OFF \
    -DMOD_JACKRACK=OFF \
    -DMOD_MOVIT=OFF \
    -DMOD_OPENCV=OFF \
    -DMOD_OPENFX=OFF \
    -DMOD_RESAMPLE=OFF \
    -DMOD_RNNOISE=OFF \
    -DMOD_RTAUDIO=OFF \
    -DMOD_RUBBERBAND=OFF \
    -DMOD_SDL1=OFF \
    -DMOD_SDL2=OFF \
    -DMOD_SOX=OFF \
    -DMOD_SPATIALAUDIO=OFF \
    -DMOD_VIDSTAB=OFF \
    -DMOD_XINE=OFF \
    -DMOD_DECKLINK=OFF \
    -DUSE_LV2=OFF \
    -DUSE_VST2=OFF \
    -DMOD_MELT=ON

cmake --build "$BUILD_DIR" --parallel "$JOBS"
cmake --install "$BUILD_DIR"
echo "mlt-${MLT_VERSION}-mediacodec" > "$PREFIX/.kdenlive-mlt-stamp"
echo "Installed MLT ${MLT_VERSION} into $PREFIX"
