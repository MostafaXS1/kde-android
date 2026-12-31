#!/usr/bin/env bash
# Cross-compile MLT v7.42.0 for Android arm64-v8a against MediaCodec FFmpeg + Qt6.
set -Eeuo pipefail

PREFIX="${1:?Usage: build_mlt.sh <install-prefix> <craft-root> <ffmpeg-prefix> [work-dir] [sdl2-prefix] [frei0r-prefix]}"
CRAFT_ROOT="${2:?}"
FFMPEG_PREFIX="${3:?}"
WORK="${4:-/tmp/kdenlive-mlt-build}"
SDL2_PREFIX="${5:-}"
FREI0R_PREFIX="${6:-}"
JOBS="$(nproc 2>/dev/null || echo 4)"
API="${ANDROID_API:-28}"

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
MLT_VERSION="${MLT_VERSION:-7.42.0}"
MLT_URL="https://github.com/mltframework/mlt/archive/refs/tags/v${MLT_VERSION}.tar.gz"
GLAX_SHA="56c4a3d97978668c41a2fdca8f3b33ed93b06ab1"

SDL2_ENABLED=OFF
SDL2_CMAKE_ARGS=()
MLT_STAMP="mlt-${MLT_VERSION}-mediacodec-noavdev"
if [[ -n "$SDL2_PREFIX" && -f "$SDL2_PREFIX/lib/libSDL2.so" ]]; then
    SDL2_ENABLED=ON
    SDL2_CMAKE_ARGS+=(-D"SDL2_DIR=$SDL2_PREFIX/lib/cmake/SDL2")
fi
FREI0R_ENABLED=OFF
if [[ -n "$FREI0R_PREFIX" && -f "$FREI0R_PREFIX/lib/pkgconfig/frei0r.pc" ]]; then
    FREI0R_ENABLED=ON
fi
GLAX_ENABLED=ON
MLT_STAMP="mlt-${MLT_VERSION}-mediacodec-sdl2${SDL2_ENABLED}-frei0r${FREI0R_ENABLED}-3100-glax${GLAX_ENABLED}-libass-frei0rcreatefix"
if [[ -f "$PREFIX/lib/cmake/Mlt7/Mlt7Config.cmake" ]] && grep -q "$MLT_STAMP" "$PREFIX/.kdenlive-mlt-stamp" 2>/dev/null; then
    echo "MLT ${MLT_STAMP} already installed in $PREFIX"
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

# Fetch Glaxnimate submodule pinned by MLT v7.42.0 (omitted from GitHub release tarball).
GLAX_DIR="$SRC_DIR/src/modules/glaxnimate/glaxnimate"
if [[ "$GLAX_ENABLED" == "ON" && ! -f "$GLAX_DIR/src/core/CMakeLists.txt" ]]; then
    echo "=== Cloning Glaxnimate core submodule @ $GLAX_SHA ==="
    rm -rf "$GLAX_DIR"
    git clone https://invent.kde.org/graphics/glaxnimate.git "$GLAX_DIR"
    git -C "$GLAX_DIR" checkout "$GLAX_SHA"
    git -C "$GLAX_DIR" submodule update --init --depth 1 cmake external/thorvg/thorvg
fi

BUILD_DIR="$WORK/mlt-build"
rm -rf "$BUILD_DIR"

export PKG_CONFIG_LIBDIR="$FFMPEG_PREFIX/lib/pkgconfig:${FREI0R_PREFIX:+$FREI0R_PREFIX/lib/pkgconfig:}${SDL2_PREFIX:+$SDL2_PREFIX/lib/pkgconfig:}$CRAFT_ROOT/lib/pkgconfig:$PREFIX/lib/pkgconfig"
export PKG_CONFIG_PATH="$PKG_CONFIG_LIBDIR"

HOST_NDK_LIB="$NDK/toolchains/llvm/prebuilt/linux-x86_64/lib"
echo "=== Craft libxml2 probe ==="
ls -la "$CRAFT_ROOT"/lib/*xml* "$CRAFT_ROOT"/lib/pkgconfig/*xml* "$CRAFT_ROOT"/lib/cmake/libxml2/* 2>/dev/null || true
cat "$CRAFT_ROOT/lib/pkgconfig/libxml-2.0.pc" 2>/dev/null || true
LIBXML2_TARGET="$(find "$CRAFT_ROOT/lib" "$CRAFT_ROOT/lib64" -maxdepth 2 \( -name 'libxml2*.so' -o -name 'libxml2*.so.*' -o -name 'libxml2*.a' \) 2>/dev/null | sort | head -n 1 || true)"
if [[ -n "$LIBXML2_TARGET" ]]; then
    echo "Pinning MLT xml module to $LIBXML2_TARGET"
    sed -i "s|PkgConfig::xml|\"$LIBXML2_TARGET\"|g" "$SRC_DIR/src/modules/xml/CMakeLists.txt"
    echo "target_include_directories(mltxml PRIVATE \"$CRAFT_ROOT/include/libxml2\")" >> "$SRC_DIR/src/modules/xml/CMakeLists.txt"
else
    echo "WARNING: No libxml2 library found under $CRAFT_ROOT/lib*; checking cmake config" >&2
fi
EXTRA_XML_ARGS=()
[[ -n "$LIBXML2_TARGET" ]] && EXTRA_XML_ARGS+=(-D"pkgcfg_lib_xml_xml2:FILEPATH=$LIBXML2_TARGET")

cmake -G Ninja -S "$SRC_DIR" -B "$BUILD_DIR" \
    -DCMAKE_TOOLCHAIN_FILE="$NDK/build/cmake/android.toolchain.cmake" \
    -DANDROID_ABI=arm64-v8a \
    -DANDROID_PLATFORM="android-${API}" \
    -DANDROID_STL=c++_shared \
    -DCMAKE_BUILD_TYPE=Release \
    -DCMAKE_INSTALL_PREFIX="$PREFIX" \
    -DCMAKE_IGNORE_PATH="$HOST_NDK_LIB;$HOST_NDK_LIB/clang" \
    "${EXTRA_XML_ARGS[@]}" \
    -DCMAKE_PREFIX_PATH="$FFMPEG_PREFIX;${SDL2_PREFIX:+$SDL2_PREFIX;}$CRAFT_ROOT;$PREFIX" \
    "${SDL2_CMAKE_ARGS[@]}" \
    -DCMAKE_INCLUDE_PATH="$FFMPEG_PREFIX/include" \
    -DCMAKE_LIBRARY_PATH="$FFMPEG_PREFIX/lib" \
    -DFFMPEG_INCLUDE_DIRS="$FFMPEG_PREFIX/include" \
    -DFFMPEG_LIBRARIES="$FFMPEG_PREFIX/lib/libavformat.so;$FFMPEG_PREFIX/lib/libavcodec.so;$FFMPEG_PREFIX/lib/libswresample.so;$FFMPEG_PREFIX/lib/libavutil.so;$FFMPEG_PREFIX/lib/libavfilter.so;$FFMPEG_PREFIX/lib/libswscale.so" \
    -DAVCODEC_INCLUDE_DIRS="$FFMPEG_PREFIX/include" \
    -DAVCODEC_LIBRARIES="$FFMPEG_PREFIX/lib/libavcodec.so" \
    -DAVFILTER_INCLUDE_DIRS="$FFMPEG_PREFIX/include" \
    -DAVFILTER_LIBRARIES="$FFMPEG_PREFIX/lib/libavfilter.so" \
    -DAVFORMAT_INCLUDE_DIRS="$FFMPEG_PREFIX/include" \
    -DAVFORMAT_LIBRARIES="$FFMPEG_PREFIX/lib/libavformat.so" \
    -DAVUTIL_INCLUDE_DIRS="$FFMPEG_PREFIX/include" \
    -DAVUTIL_LIBRARIES="$FFMPEG_PREFIX/lib/libavutil.so" \
    -DSWRESAMPLE_INCLUDE_DIRS="$FFMPEG_PREFIX/include" \
    -DSWRESAMPLE_LIBRARIES="$FFMPEG_PREFIX/lib/libswresample.so" \
    -DSWSCALE_INCLUDE_DIRS="$FFMPEG_PREFIX/include" \
    -DSWSCALE_LIBRARIES="$FFMPEG_PREFIX/lib/libswscale.so" \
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
    -DUSE_AVDEVICE=OFF \
    -DMOD_AVFORMAT=ON \
    -DMOD_CORE=ON \
    -DMOD_XML=ON \
    -DMOD_QT=OFF \
    -DMOD_QT6=ON \
    -DMOD_PLUS=ON \
    -DMOD_PLUSGPL=ON \
    -DMOD_NORMALIZE=ON \
    -DMOD_VORBIS=OFF \
    -DMOD_PLACEBO=OFF \
    -DMOD_NDI=OFF \
    -DMOD_FREI0R="$FREI0R_ENABLED" \
    -DMOD_GDK=OFF \
    -DMOD_GLAXNIMATE_QT6="$GLAX_ENABLED" \
    -DGLAXNIMATE_VIDEO_ENABLED=OFF \
    -DGLAXNIMATE_CAIRO_ENABLED=OFF \
    -DGLAXNIMATE_CORE_KDE=OFF \
    -DMOD_JACKRACK=OFF \
    -DMOD_MOVIT=OFF \
    -DMOD_OPENCV=OFF \
    -DMOD_OPENFX=OFF \
    -DMOD_RESAMPLE=OFF \
    -DMOD_RNNOISE=OFF \
    -DMOD_RTAUDIO=OFF \
    -DMOD_RUBBERBAND=OFF \
    -DMOD_SDL1=OFF \
    -DMOD_SDL2="$SDL2_ENABLED" \
    -DMOD_SOX=OFF \
    -DMOD_SPATIALAUDIO=OFF \
    -DMOD_VIDSTAB=OFF \
    -DMOD_XINE=OFF \
    -DMOD_DECKLINK=OFF \
    -DUSE_LV2=OFF \
    -DUSE_VST2=OFF \
    -DMOD_MELT=ON

# Verify MLT linked all 6 active components against our MediaCodec FFmpeg
# (FindFFmpeg probes unused optional libavdevice/libpostproc into FFMPEG_LIBRARIES
# even when USE_AVDEVICE=OFF, so check the per-component FILEPATH entries).
echo "=== MLT resolved FFmpeg libraries ==="
CORE_FFMPEG_RE='^(AVCODEC|AVFILTER|AVFORMAT|AVUTIL|SWRESAMPLE|SWSCALE)_(INCLUDE_DIRS|LIBRARIES):'
grep -E "$CORE_FFMPEG_RE" "$BUILD_DIR/CMakeCache.txt" | sort || true
for comp in AVCODEC AVFILTER AVFORMAT AVUTIL SWRESAMPLE SWSCALE; do
    val="$(grep -E "^${comp}_LIBRARIES:(FILEPATH|UNINITIALIZED|STRING)=" "$BUILD_DIR/CMakeCache.txt" | head -n 1 | cut -d= -f2- || true)"
    if [[ "$val" != "$FFMPEG_PREFIX/"* ]]; then
        echo "ERROR: ${comp}_LIBRARIES resolved to '$val' instead of under $FFMPEG_PREFIX!" >&2
        exit 1
    fi
done
FF_LIBS_VAL="$(grep -E "^FFMPEG_LIBRARIES:(STRING|UNINITIALIZED)=" "$BUILD_DIR/CMakeCache.txt" | head -n 1 | cut -d= -f2- || true)"
if [[ "$FF_LIBS_VAL" == *"libavdevice"* || "$FF_LIBS_VAL" == *"libpostproc"* ]]; then
    echo "ERROR: FFMPEG_LIBRARIES leaked libavdevice/libpostproc: $FF_LIBS_VAL" >&2
    exit 1
fi

cmake --build "$BUILD_DIR" --parallel "$JOBS"
cmake --install "$BUILD_DIR"
echo "$MLT_STAMP" > "$PREFIX/.kdenlive-mlt-stamp"
echo "Installed ${MLT_STAMP} into $PREFIX"
