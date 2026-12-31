#!/usr/bin/env bash
# Cross-compile shared FFmpeg 7.1.1 for Android arm64-v8a with:
# - Hardware MediaCodec decode & encode
# - Built-in ffmpeg, ffprobe, and ffplay (linked against SDL2)
# - libfribidi + libass + freetype + harfbuzz (enables avfilter.subtitles, ass, drawtext)
set -Eeuo pipefail

ABI="${ABI:-arm64-v8a}"
API="${ANDROID_API:-28}"
PREFIX="${1:?Usage: build_ffmpeg_mediacodec.sh <install-prefix> [work-dir] [craft-root] [sdl2-prefix]}"
WORK="${2:-/tmp/kdenlive-ffmpeg-build}"
CRAFT_ROOT="${3:-}"
SDL2_PREFIX="${4:-}"
JOBS="$(nproc 2>/dev/null || echo 4)"

FFMPEG_VERSION="${FFMPEG_VERSION:-7.1.1}"
FFMPEG_SHA256="733984395e0dbbe5c046abda2dc49a5544e7e0e1e2366bba849222ae9e3a03b1"
FFMPEG_URL="https://ffmpeg.org/releases/ffmpeg-${FFMPEG_VERSION}.tar.xz"

FRIBIDI_VERSION="1.0.16"
FRIBIDI_URL="https://github.com/fribidi/fribidi/releases/download/v${FRIBIDI_VERSION}/fribidi-${FRIBIDI_VERSION}.tar.xz"
LIBASS_VERSION="0.17.3"
LIBASS_URL="https://github.com/libass/libass/releases/download/${LIBASS_VERSION}/libass-${LIBASS_VERSION}.tar.xz"

STAMP="ffmpeg-${FFMPEG_VERSION}-mediacodec-programs-libass-${ABI}"

if [[ -f "$PREFIX/lib/pkgconfig/libavcodec.pc" && -f "$PREFIX/bin/ffmpeg" ]] && grep -q "$STAMP" "$PREFIX/.kdenlive-ffmpeg-stamp" 2>/dev/null; then
    echo "FFmpeg ${STAMP} already installed in $PREFIX"
    exit 0
fi

NDK="${ANDROID_NDK_ROOT:-${ANDROID_NDK:-}}"
[[ -n "$NDK" && -d "$NDK" ]] || { echo "ERROR: ANDROID_NDK_ROOT not set" >&2; exit 1; }
TOOLCHAIN="$NDK/toolchains/llvm/prebuilt/linux-x86_64"
CC="$TOOLCHAIN/bin/aarch64-linux-android${API}-clang"
CXX="$TOOLCHAIN/bin/aarch64-linux-android${API}-clang++"
AR="$TOOLCHAIN/bin/llvm-ar"
RANLIB="$TOOLCHAIN/bin/llvm-ranlib"
STRIP="$TOOLCHAIN/bin/llvm-strip"
NM="$TOOLCHAIN/bin/llvm-nm"
[[ -x "$CC" ]] || { echo "ERROR: missing clang $CC" >&2; exit 1; }

mkdir -p "$PREFIX" "$WORK"

export PKG_CONFIG_LIBDIR="$PREFIX/lib/pkgconfig${SDL2_PREFIX:+:$SDL2_PREFIX/lib/pkgconfig}${CRAFT_ROOT:+:$CRAFT_ROOT/lib/pkgconfig}"
export PKG_CONFIG_PATH="$PKG_CONFIG_LIBDIR"
export PATH="$TOOLCHAIN/bin:$PATH"

# 1. Cross-compile FriBidi (required by libass)
if [[ ! -f "$PREFIX/lib/libfribidi.so" ]]; then
    echo "=== Building FriBidi ${FRIBIDI_VERSION} ==="
    FB_TAR="$WORK/fribidi-${FRIBIDI_VERSION}.tar.xz"
    [[ -f "$FB_TAR" ]] || curl -fL --retry 4 -o "$FB_TAR" "$FRIBIDI_URL"
    FB_SRC="$WORK/fribidi-${FRIBIDI_VERSION}"
    rm -rf "$FB_SRC"
    tar -xf "$FB_TAR" -C "$WORK"
    cd "$FB_SRC"
    CC="$CC" CC_FOR_BUILD=cc CXX="$CXX" AR="$AR" RANLIB="$RANLIB" STRIP="$STRIP" NM="$NM" \
    CFLAGS="-O3 -fPIC -DANDROID" LDFLAGS="-Wl,-z,max-page-size=16384" \
    ./configure \
        --host=aarch64-linux-android \
        --prefix="$PREFIX" \
        --enable-shared --disable-static \
        --disable-docs --disable-debug
    # Use GNU libtool's official -avoid-version flag for unversioned Android libfribidi.so.
    sed -i 's|-version-info [^ ]*|-avoid-version|g' lib/Makefile
    make -j"$JOBS" SUBDIRS="gen.tab lib"
    make -j"$JOBS" install SUBDIRS="gen.tab lib"
    make install-data-am 2>/dev/null || true
    # Ensure unversioned SONAME matches filename for Android APK extraction.
    ls -la "$PREFIX/lib"/libfribidi*
fi

# 2. Cross-compile libass (enables FFmpeg avfilter.subtitles & ass filters)
EXTRA_FFMPEG_FLAGS=()
echo "=== Probing Craft text/font libraries ==="
echo "PKG_CONFIG_LIBDIR=$PKG_CONFIG_LIBDIR"
pkg-config --modversion freetype2 harfbuzz fribidi 2>&1 || true
if pkg-config --exists freetype2 && pkg-config --exists fribidi; then
    if [[ ! -f "$PREFIX/lib/libass.so" ]]; then
        echo "=== Building libass ${LIBASS_VERSION} ==="
        ASS_TAR="$WORK/libass-${LIBASS_VERSION}.tar.xz"
        [[ -f "$ASS_TAR" ]] || curl -fL --retry 4 -o "$ASS_TAR" "$LIBASS_URL"
        ASS_SRC="$WORK/libass-${LIBASS_VERSION}"
        rm -rf "$ASS_SRC"
        tar -xf "$ASS_TAR" -C "$WORK"
        cd "$ASS_SRC"
        ASS_HB="--disable-harfbuzz"
        if pkg-config --exists harfbuzz; then
            ASS_HB="--enable-harfbuzz"
        fi
        ASS_FC="--disable-fontconfig"
        if pkg-config --exists fontconfig; then
            ASS_FC="--enable-fontconfig"
        fi
        CC="$CC" CXX="$CXX" AR="$AR" RANLIB="$RANLIB" STRIP="$STRIP" NM="$NM" \
        CFLAGS="-O3 -fPIC -DANDROID" \
        LDFLAGS="-Wl,-z,max-page-size=16384${CRAFT_ROOT:+ -L$CRAFT_ROOT/lib -Wl,-rpath-link,$CRAFT_ROOT/lib}" \
        ./configure \
            --host=aarch64-linux-android \
            --prefix="$PREFIX" \
            --enable-shared --disable-static \
            --disable-asm \
            --disable-require-system-font-provider \
            "$ASS_FC"
        python3 - Makefile <<'PY'
from pathlib import Path
import re, sys
p = Path(sys.argv[1])
t = p.read_text(encoding="utf-8")
t2, n = re.subn(
    r'^(libass_libass_la_LDFLAGS\s*=\s*-no-undefined\s+)-version-info\s+(?:\\\r?\n\s*)?\$\(LIBASS_LT_CURRENT\):\$\(LIBASS_LT_REVISION\):\$\(LIBASS_LT_AGE\)',
    r'\1-avoid-version',
    t,
    flags=re.M,
)
assert n == 1, f"expected 1 libass_libass_la_LDFLAGS match, got {n}"
p.write_text(t2, encoding="utf-8")
PY
        make -j"$JOBS"
        make install
        ls -la "$PREFIX/lib"/libass* "$PREFIX/lib"/libfribidi*
        "$TOOLCHAIN/bin/llvm-readelf" -d "$PREFIX/lib/libass.so" "$PREFIX/lib/libfribidi.so" | grep -E 'File:|SONAME' || true
    fi
    EXTRA_FFMPEG_FLAGS+=(--enable-libfreetype --enable-libfribidi --enable-libass)
    if pkg-config --exists harfbuzz; then
        EXTRA_FFMPEG_FLAGS+=(--enable-libharfbuzz)
    fi
    if pkg-config --exists fontconfig; then
        EXTRA_FFMPEG_FLAGS+=(--enable-fontconfig)
    fi
    echo "Enabled FFmpeg subtitle/text stack: ${EXTRA_FFMPEG_FLAGS[*]}"
else
    echo "WARNING: freetype2/fribidi pkg-config missing; checking $CRAFT_ROOT/lib/pkgconfig" >&2
    ls -la "${CRAFT_ROOT:-/none}/lib/pkgconfig" 2>/dev/null | head -n 40 || true
fi

# 3. Enable ffplay when SDL2 pkg-config is available
if [[ -n "$SDL2_PREFIX" ]] && pkg-config --exists sdl2; then
    EXTRA_FFMPEG_FLAGS+=(--enable-ffplay)
    echo "Enabled built-in ffplay via SDL2 ($(pkg-config --modversion sdl2))"
else
    echo "NOTE: SDL2 pkg-config missing; disabling ffplay" >&2
    EXTRA_FFMPEG_FLAGS+=(--disable-ffplay)
fi

TARBALL="$WORK/ffmpeg-${FFMPEG_VERSION}.tar.xz"
if [[ ! -f "$TARBALL" ]]; then
    echo "Downloading FFmpeg ${FFMPEG_VERSION}..."
    curl -fL --retry 4 -o "$TARBALL" "$FFMPEG_URL"
fi
echo "${FFMPEG_SHA256}  ${TARBALL}" | sha256sum -c -

SRC_DIR="$WORK/ffmpeg-${FFMPEG_VERSION}"
rm -rf "$SRC_DIR"
tar -xf "$TARBALL" -C "$WORK"

cd "$SRC_DIR"
# Build shared FFmpeg with MediaCodec JNI hwaccel + decoders + encoders + built-in programs + libass.
./configure \
    --prefix="$PREFIX" \
    --enable-cross-compile \
    --target-os=android \
    --arch=aarch64 \
    --cpu=armv8-a \
    --cc="$CC" \
    --cxx="$CXX" \
    --ar="$AR" \
    --ranlib="$RANLIB" \
    --strip="$STRIP" \
    --nm="$NM" \
    --pkg-config=pkg-config \
    --sysroot="$TOOLCHAIN/sysroot" \
    --enable-pic \
    --enable-shared \
    --disable-static \
    --enable-gpl \
    --enable-version3 \
    --enable-neon \
    --enable-jni \
    --enable-mediacodec \
    --enable-hwaccel=h264_mediacodec,hevc_mediacodec,vp8_mediacodec,vp9_mediacodec,av1_mediacodec \
    --enable-decoder=h264_mediacodec,hevc_mediacodec,vp8_mediacodec,vp9_mediacodec,av1_mediacodec \
    --enable-encoder=h264_mediacodec,hevc_mediacodec \
    --enable-protocol=file,pipe,concat,subfile,http,https \
    --enable-ffmpeg \
    --enable-ffprobe \
    "${EXTRA_FFMPEG_FLAGS[@]}" \
    --disable-doc \
    --disable-avdevice \
    --disable-vulkan \
    --disable-xlib \
    --disable-alsa \
    --disable-debug \
    --disable-symver \
    --extra-cflags="-O3 -fPIC -DANDROID -DSDL_MAIN_HANDLED" \
    --extra-ldflags="-Wl,-z,max-page-size=16384${CRAFT_ROOT:+ -L$CRAFT_ROOT/lib -Wl,-rpath-link,$CRAFT_ROOT/lib}${SDL2_PREFIX:+ -L$SDL2_PREFIX/lib -Wl,-rpath-link,$SDL2_PREFIX/lib}"

make -j"$JOBS"
make install
echo "$STAMP" > "$PREFIX/.kdenlive-ffmpeg-stamp"
ls -lh "$PREFIX/bin/" "$PREFIX/lib/libass.so" "$PREFIX/lib/libfribidi.so" 2>/dev/null || ls -lh "$PREFIX/bin/"
echo "Installed ${STAMP} into $PREFIX"
