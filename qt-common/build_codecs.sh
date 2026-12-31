#!/usr/bin/env bash
# Cross-compile shared FFmpeg 7.1.1 for Android (arm64-v8a or x86_64) with:
# - Hardware MediaCodec decode & encode (h264, hevc, vp8, vp9, av1, mpeg4)
# - Full cross-platform software codecs linked statically (-fPIC) into libavcodec:
#     libx264, libx265, libvpx (VP8/VP9), libsvtav1 (AV1), libmp3lame,
#     libogg, libvorbis, libopus, libtheora
# - Built-in ffmpeg, ffprobe, and ffplay (linked against SDL2)
# - libfribidi + libass + freetype + harfbuzz (enables avfilter.subtitles, ass, drawtext)
set -Eeuo pipefail

_SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=abi.sh
source "$_SCRIPT_DIR/abi.sh"
API="${ANDROID_API:-28}"
PREFIX="${1:?Usage: build_codecs.sh <install-prefix> [work-dir] [craft-root] [sdl2-prefix]}"
WORK="${2:-/tmp/qt-codecs-build}"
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

X264_URL="https://code.videolan.org/videolan/x264/-/archive/master/x264-master.tar.gz"
X265_URL="https://bitbucket.org/multicoreware/x265_git/get/Release_4.1.tar.gz"
VPX_VERSION="1.15.2"
VPX_URL="https://github.com/webmproject/libvpx/archive/refs/tags/v${VPX_VERSION}.tar.gz"
LAME_VERSION="3.100"
LAME_URL="https://downloads.sourceforge.net/project/lame/lame/${LAME_VERSION}/lame-${LAME_VERSION}.tar.gz"
OGG_VERSION="1.3.5"
OGG_URL="https://github.com/xiph/ogg/releases/download/v${OGG_VERSION}/libogg-${OGG_VERSION}.tar.xz"
VORBIS_VERSION="1.3.7"
VORBIS_URL="https://github.com/xiph/vorbis/releases/download/v${VORBIS_VERSION}/libvorbis-${VORBIS_VERSION}.tar.xz"
OPUS_VERSION="1.5.2"
OPUS_URL="https://ftp.osuosl.org/pub/xiph/releases/opus/opus-${OPUS_VERSION}.tar.gz"
THEORA_VERSION="1.1.1"
THEORA_URL="https://downloads.xiph.org/releases/theora/libtheora-${THEORA_VERSION}.tar.bz2"
SVTAV1_VERSION="2.3.0"
SVTAV1_URL="https://github.com/AOMediaCodec/SVT-AV1/archive/refs/tags/v${SVTAV1_VERSION}.tar.gz"

STAMP="ffmpeg-${FFMPEG_VERSION}-allcodecs-mediacodec-programs-libass-${ABI}"

if [[ -f "$PREFIX/lib/pkgconfig/libavcodec.pc" && -f "$PREFIX/bin/ffmpeg" ]] && grep -q "$STAMP" "$PREFIX/.kdenlive-ffmpeg-stamp" 2>/dev/null; then
    echo "FFmpeg ${STAMP} already installed in $PREFIX"
    exit 0
fi

NDK="${ANDROID_NDK_ROOT:-${ANDROID_NDK:-}}"
[[ -n "$NDK" && -d "$NDK" ]] || { echo "ERROR: ANDROID_NDK_ROOT not set" >&2; exit 1; }
TOOLCHAIN="$NDK/toolchains/llvm/prebuilt/linux-x86_64"
SYSROOT="$TOOLCHAIN/sysroot"
CC="$TOOLCHAIN/bin/${NDK_TARGET_TRIPLE}${API}-clang"
CXX="$TOOLCHAIN/bin/${NDK_TARGET_TRIPLE}${API}-clang++"
AR="$TOOLCHAIN/bin/llvm-ar"
RANLIB="$TOOLCHAIN/bin/llvm-ranlib"
STRIP="$TOOLCHAIN/bin/llvm-strip"
NM="$TOOLCHAIN/bin/llvm-nm"
CMAKE_TC="$NDK/build/cmake/android.toolchain.cmake"
[[ -x "$CC" ]] || { echo "ERROR: missing clang $CC" >&2; exit 1; }

mkdir -p "$PREFIX/lib/pkgconfig" "$WORK" "$PREFIX/.codec-stamps"

export PKG_CONFIG_LIBDIR="$PREFIX/lib/pkgconfig${SDL2_PREFIX:+:$SDL2_PREFIX/lib/pkgconfig}${CRAFT_ROOT:+:$CRAFT_ROOT/lib/pkgconfig}"
export PKG_CONFIG_PATH="$PKG_CONFIG_LIBDIR"
export PATH="$TOOLCHAIN/bin:$PATH"

fetch_unpack() {
    local name="$1" url="$2" dest="$3"
    local tar="$WORK/${name}.tar"
    if [[ ! -s "$tar" ]]; then
        echo "Downloading $name..."
        curl -fL --retry 4 -o "$tar" "$url"
    fi
    rm -rf "$dest" && mkdir -p "$dest"
    tar -xf "$tar" -C "$dest" --strip-components=1
}

update_config_sub() {
    local dir="$1"
    for cfg in /usr/share/misc/config.sub /usr/share/automake-*/config.sub; do
        if [[ -f "$cfg" ]]; then
            find "$dir" -name config.sub -exec cp -f "$cfg" {} \;
            break
        fi
    done
    for cfg in /usr/share/misc/config.guess /usr/share/automake-*/config.guess; do
        if [[ -f "$cfg" ]]; then
            find "$dir" -name config.guess -exec cp -f "$cfg" {} \;
            break
        fi
    done
}

# 1. Shared FriBidi (required by libass)
if [[ ! -f "$PREFIX/lib/libfribidi.so" ]]; then
    echo "=== Building FriBidi ${FRIBIDI_VERSION} ==="
    FB_SRC="$WORK/fribidi-src"
    fetch_unpack "fribidi-${FRIBIDI_VERSION}" "$FRIBIDI_URL" "$FB_SRC"
    (
        cd "$FB_SRC"
        CC="$CC" CC_FOR_BUILD=cc CXX="$CXX" AR="$AR" RANLIB="$RANLIB" STRIP="$STRIP" NM="$NM" \
        CFLAGS="-O3 -fPIC -DANDROID" LDFLAGS="-Wl,-z,max-page-size=16384" \
        ./configure --host="$NDK_TARGET_TRIPLE" --prefix="$PREFIX" \
            --enable-shared --disable-static --disable-docs --disable-debug
        sed -i 's|-version-info [^ ]*|-avoid-version|g' lib/Makefile
        make -j"$JOBS" SUBDIRS="gen.tab lib"
        make -j"$JOBS" install SUBDIRS="gen.tab lib"
        make install-data-am 2>/dev/null || true
    )
fi

# 2. Shared libass (enables avfilter.subtitles & ass filters)
EXTRA_FFMPEG_FLAGS=()
if pkg-config --exists freetype2 && pkg-config --exists fribidi; then
    if [[ ! -f "$PREFIX/lib/libass.so" ]]; then
        echo "=== Building libass ${LIBASS_VERSION} ==="
        ASS_SRC="$WORK/libass-src"
        fetch_unpack "libass-${LIBASS_VERSION}" "$LIBASS_URL" "$ASS_SRC"
        (
            cd "$ASS_SRC"
            ASS_FC="--disable-fontconfig"
            pkg-config --exists fontconfig && ASS_FC="--enable-fontconfig"
            CC="$CC" CXX="$CXX" AR="$AR" RANLIB="$RANLIB" STRIP="$STRIP" NM="$NM" \
            CFLAGS="-O3 -fPIC -DANDROID" \
            LDFLAGS="-Wl,-z,max-page-size=16384${CRAFT_ROOT:+ -L$CRAFT_ROOT/lib -Wl,-rpath-link,$CRAFT_ROOT/lib}" \
            ./configure --host="$NDK_TARGET_TRIPLE" --prefix="$PREFIX" \
                --enable-shared --disable-static --disable-asm \
                --disable-require-system-font-provider "$ASS_FC"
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
        )
    fi
    EXTRA_FFMPEG_FLAGS+=(--enable-libfreetype --enable-libfribidi --enable-libass)
    pkg-config --exists harfbuzz && EXTRA_FFMPEG_FLAGS+=(--enable-libharfbuzz)
    pkg-config --exists fontconfig && EXTRA_FFMPEG_FLAGS+=(--enable-fontconfig)
fi

# 3. Static -fPIC software codecs (linked cleanly into libavcodec.so — zero SONAME clutter!)

# 3a. libx264
if [[ ! -f "$PREFIX/.codec-stamps/x264-ok" ]]; then
    echo "=== Building libx264 (static -fPIC, ${ABI}) ==="
    SRC="$WORK/x264-src"
    fetch_unpack "x264-master" "$X264_URL" "$SRC"
    X264_AS_ARGS=()
    X264_AS_BIN=""
    if [[ "$IS_ARM64" == "1" ]]; then
        X264_AS_BIN="$CC"
    elif command -v nasm >/dev/null 2>&1; then
        X264_AS_BIN="nasm"
    elif command -v yasm >/dev/null 2>&1; then
        X264_AS_BIN="yasm"
    else
        X264_AS_ARGS=(--disable-asm)
    fi
    (
        cd "$SRC"
        if [[ -n "$X264_AS_BIN" ]]; then
            CC="$CC" AS="$X264_AS_BIN" AR="$AR" RANLIB="$RANLIB" STRIP="$STRIP" \
            ./configure --prefix="$PREFIX" \
                --host="$NDK_TARGET_TRIPLE" \
                --cross-prefix="$TOOLCHAIN/bin/llvm-" \
                --sysroot="$SYSROOT" \
                --enable-static --enable-pic --disable-cli \
                --disable-opencl --disable-avs --disable-swscale \
                --disable-lavf --disable-ffms --disable-gpac --disable-lsmash \
                --extra-cflags="-O3 -fPIC"
        else
            env -u AS CC="$CC" AR="$AR" RANLIB="$RANLIB" STRIP="$STRIP" \
            ./configure --prefix="$PREFIX" \
                --host="$NDK_TARGET_TRIPLE" \
                --cross-prefix="$TOOLCHAIN/bin/llvm-" \
                --sysroot="$SYSROOT" \
                --enable-static --enable-pic --disable-cli \
                --disable-opencl --disable-avs --disable-swscale \
                --disable-lavf --disable-ffms --disable-gpac --disable-lsmash \
                "${X264_AS_ARGS[@]}" \
                --extra-cflags="-O3 -fPIC"
        fi
        make -j"$JOBS"
        make install
    )
    touch "$PREFIX/.codec-stamps/x264-ok"
fi
pkg-config --exists x264 && EXTRA_FFMPEG_FLAGS+=(--enable-libx264)

# 3b. libx265 (8-bit HEVC, static -fPIC)
if [[ ! -f "$PREFIX/.codec-stamps/x265-4.1-ok" ]]; then
    echo "=== Building libx265 4.1 (static -fPIC) ==="
    SRC="$WORK/x265-src"
    BLD="$WORK/x265-build"
    fetch_unpack "x265-4.1" "$X265_URL" "$SRC"
    rm -rf "$BLD"
    cmake -G Ninja -S "$SRC/source" -B "$BLD" \
        -DCMAKE_TOOLCHAIN_FILE="$CMAKE_TC" \
        -DANDROID_ABI="$ABI" -DANDROID_PLATFORM="android-${API}" -DANDROID_STL=c++_shared \
        -DCMAKE_BUILD_TYPE=Release -DCMAKE_INSTALL_PREFIX="$PREFIX" \
        -DCMAKE_POLICY_VERSION_MINIMUM=3.5 \
        -DENABLE_SHARED=OFF -DENABLE_CLI=OFF -DENABLE_PIC=ON -DENABLE_ASSEMBLY=OFF \
        -DCMAKE_C_FLAGS="-O3 -fPIC" -DCMAKE_CXX_FLAGS="-O3 -fPIC"
    cmake --build "$BLD" --parallel "$JOBS"
    cmake --install "$BLD"
    # Replace desktop C++/GCC libs with Android NDK libc++_shared (word-boundary safe).
    if [[ -f "$PREFIX/lib/pkgconfig/x265.pc" ]]; then
        sed -i -E 's/-lstdc\+\+/-lc++_shared/g; s/(^|[[:space:]])-l(gcc_s|gcc_eh|gcc|rt|numa)([[:space:]]|$)/\1\3/g' "$PREFIX/lib/pkgconfig/x265.pc"
    fi
    touch "$PREFIX/.codec-stamps/x265-4.1-ok"
fi
pkg-config --exists x265 && EXTRA_FFMPEG_FLAGS+=(--enable-libx265)

# 3c. libvpx (VP8 & VP9, static -fPIC)
if [[ ! -f "$PREFIX/.codec-stamps/libvpx-${VPX_VERSION}-ok" ]]; then
    echo "=== Building libvpx ${VPX_VERSION} (static -fPIC, ${ABI}) ==="
    SRC="$WORK/libvpx-src"
    fetch_unpack "libvpx-${VPX_VERSION}" "$VPX_URL" "$SRC"
    VPX_EXTRA_ARGS=(--enable-vp8 --enable-vp9 --enable-vp9-highbitdepth)
    VPX_AS_BIN=""
    if [[ "$IS_ARM64" == "1" ]]; then
        VPX_AS_BIN="$CC"
        VPX_EXTRA_ARGS+=(--disable-neon-i8mm --disable-sve --disable-sve2)
    else
        VPX_EXTRA_ARGS+=(--disable-avx512)
        if command -v nasm >/dev/null 2>&1; then
            VPX_AS_BIN="nasm"
        elif command -v yasm >/dev/null 2>&1; then
            VPX_AS_BIN="yasm"
        else
            # No x86 assembler available: disable x86 SIMD safely
            VPX_AS_BIN="auto"
            VPX_EXTRA_ARGS+=(--disable-mmx --disable-sse --disable-sse2 --disable-sse3 --disable-ssse3 --disable-sse4_1 --disable-avx --disable-avx2 --disable-avx512)
        fi
    fi
    (
        cd "$SRC"
        CC="$CC" CXX="$CXX" AS="$VPX_AS_BIN" LD="$CXX" AR="$AR" NM="$NM" STRIP="$STRIP" RANLIB="$RANLIB" \
        CFLAGS="-O3 -fPIC" CXXFLAGS="-O3 -fPIC" \
        ./configure --target="$VPX_TARGET" --prefix="$PREFIX" \
            --enable-static --disable-shared --enable-pic \
            "${VPX_EXTRA_ARGS[@]}" \
            --disable-examples --disable-unit-tests --disable-docs --disable-tools \
            --disable-install-bins --disable-install-srcs
        make -j"$JOBS"
        make install
    )
    touch "$PREFIX/.codec-stamps/libvpx-${VPX_VERSION}-ok"
fi
pkg-config --exists vpx && EXTRA_FFMPEG_FLAGS+=(--enable-libvpx)

# 3d. libmp3lame (MP3, static -fPIC)
if [[ ! -f "$PREFIX/.codec-stamps/lame-${LAME_VERSION}-ok" ]]; then
    echo "=== Building libmp3lame ${LAME_VERSION} (static -fPIC) ==="
    SRC="$WORK/lame-src"
    fetch_unpack "lame-${LAME_VERSION}" "$LAME_URL" "$SRC"
    update_config_sub "$SRC"
    (
        cd "$SRC"
        CC="$CC" CXX="$CXX" AR="$AR" RANLIB="$RANLIB" STRIP="$STRIP" NM="$NM" \
        ac_cv_func_malloc_0_nonnull=yes \
        CFLAGS="-O3 -fPIC -Wno-incompatible-function-pointer-types" \
        ./configure --host="$GNU_HOST_TRIPLE" --prefix="$PREFIX" \
            --enable-static --disable-shared --with-pic \
            --disable-frontend --disable-decoder --disable-gtktest
        make -j"$JOBS"
        make install
    )
    touch "$PREFIX/.codec-stamps/lame-${LAME_VERSION}-ok"
fi
[[ -f "$PREFIX/lib/libmp3lame.a" ]] && EXTRA_FFMPEG_FLAGS+=(--enable-libmp3lame)

# 3e. libogg (static -fPIC)
if [[ ! -f "$PREFIX/.codec-stamps/ogg-${OGG_VERSION}-ok" ]]; then
    echo "=== Building libogg ${OGG_VERSION} (static -fPIC) ==="
    SRC="$WORK/ogg-src"
    BLD="$WORK/ogg-build"
    fetch_unpack "libogg-${OGG_VERSION}" "$OGG_URL" "$SRC"
    rm -rf "$BLD"
    cmake -G Ninja -S "$SRC" -B "$BLD" \
        -DCMAKE_TOOLCHAIN_FILE="$CMAKE_TC" \
        -DANDROID_ABI="$ABI" -DANDROID_PLATFORM="android-${API}" -DANDROID_STL=c++_shared \
        -DCMAKE_BUILD_TYPE=Release -DCMAKE_INSTALL_PREFIX="$PREFIX" \
        -DCMAKE_POLICY_VERSION_MINIMUM=3.5 \
        -DBUILD_SHARED_LIBS=OFF -DCMAKE_POSITION_INDEPENDENT_CODE=ON \
        -DBUILD_TESTING=OFF -DINSTALL_DOCS=OFF -DINSTALL_PKG_CONFIG_MODULE=ON
    cmake --build "$BLD" --parallel "$JOBS"
    cmake --install "$BLD"
    touch "$PREFIX/.codec-stamps/ogg-${OGG_VERSION}-ok"
fi

# 3f. libvorbis (static -fPIC)
if [[ ! -f "$PREFIX/.codec-stamps/vorbis-${VORBIS_VERSION}-ok" ]]; then
    echo "=== Building libvorbis ${VORBIS_VERSION} (static -fPIC) ==="
    SRC="$WORK/vorbis-src"
    BLD="$WORK/vorbis-build"
    fetch_unpack "libvorbis-${VORBIS_VERSION}" "$VORBIS_URL" "$SRC"
    rm -rf "$BLD"
    cmake -G Ninja -S "$SRC" -B "$BLD" \
        -DCMAKE_TOOLCHAIN_FILE="$CMAKE_TC" \
        -DANDROID_ABI="$ABI" -DANDROID_PLATFORM="android-${API}" -DANDROID_STL=c++_shared \
        -DCMAKE_BUILD_TYPE=Release -DCMAKE_INSTALL_PREFIX="$PREFIX" \
        -DCMAKE_POLICY_VERSION_MINIMUM=3.5 \
        -DCMAKE_PREFIX_PATH="$PREFIX" \
        -DCMAKE_FIND_ROOT_PATH_MODE_LIBRARY=BOTH \
        -DCMAKE_FIND_ROOT_PATH_MODE_INCLUDE=BOTH \
        -DCMAKE_FIND_ROOT_PATH_MODE_PACKAGE=BOTH \
        -DOGG_INCLUDE_DIR="$PREFIX/include" \
        -DOGG_LIBRARY="$PREFIX/lib/libogg.a" \
        -DBUILD_SHARED_LIBS=OFF -DCMAKE_POSITION_INDEPENDENT_CODE=ON \
        -DBUILD_TESTING=OFF
    cmake --build "$BLD" --parallel "$JOBS"
    cmake --install "$BLD"
    touch "$PREFIX/.codec-stamps/vorbis-${VORBIS_VERSION}-ok"
fi
pkg-config --exists vorbis vorbisenc && EXTRA_FFMPEG_FLAGS+=(--enable-libvorbis)

# 3g. libopus (static -fPIC)
if [[ ! -f "$PREFIX/.codec-stamps/opus-${OPUS_VERSION}-ok" ]]; then
    echo "=== Building libopus ${OPUS_VERSION} (static -fPIC) ==="
    SRC="$WORK/opus-src"
    BLD="$WORK/opus-build"
    fetch_unpack "opus-${OPUS_VERSION}" "$OPUS_URL" "$SRC"
    rm -rf "$BLD"
    cmake -G Ninja -S "$SRC" -B "$BLD" \
        -DCMAKE_TOOLCHAIN_FILE="$CMAKE_TC" \
        -DANDROID_ABI="$ABI" -DANDROID_PLATFORM="android-${API}" -DANDROID_STL=c++_shared \
        -DCMAKE_BUILD_TYPE=Release -DCMAKE_INSTALL_PREFIX="$PREFIX" \
        -DBUILD_SHARED_LIBS=OFF -DCMAKE_POSITION_INDEPENDENT_CODE=ON \
        -DOPUS_BUILD_TESTING=OFF -DOPUS_BUILD_PROGRAMS=OFF \
        -DOPUS_ENABLE_FLOAT_API=ON -DOPUS_INSTALL_PKG_CONFIG_MODULE=ON
    cmake --build "$BLD" --parallel "$JOBS"
    cmake --install "$BLD"
    touch "$PREFIX/.codec-stamps/opus-${OPUS_VERSION}-ok"
fi
pkg-config --exists opus && EXTRA_FFMPEG_FLAGS+=(--enable-libopus)

# 3h. libtheora (static -fPIC)
if [[ ! -f "$PREFIX/.codec-stamps/theora-${THEORA_VERSION}-ok" ]]; then
    echo "=== Building libtheora ${THEORA_VERSION} (static -fPIC) ==="
    SRC="$WORK/theora-src"
    fetch_unpack "libtheora-${THEORA_VERSION}" "$THEORA_URL" "$SRC"
    update_config_sub "$SRC"
    (
        cd "$SRC"
        CC="$CC" CXX="$CXX" AR="$AR" RANLIB="$RANLIB" STRIP="$STRIP" NM="$NM" \
        OGG_CFLAGS="-I$PREFIX/include" OGG_LIBS="-L$PREFIX/lib -logg" \
        VORBIS_CFLAGS="-I$PREFIX/include" VORBIS_LIBS="-L$PREFIX/lib -lvorbis -lm" \
        VORBISENC_CFLAGS="-I$PREFIX/include" VORBISENC_LIBS="-L$PREFIX/lib -lvorbisenc -lvorbis -lm" \
        CFLAGS="-O3 -fPIC -I$PREFIX/include -Wno-implicit-function-declaration -Wno-incompatible-function-pointer-types -Wno-int-conversion -Wno-deprecated-non-prototype" \
        LDFLAGS="-L$PREFIX/lib" \
        ./configure --host="$GNU_HOST_TRIPLE" --prefix="$PREFIX" \
            --enable-static --disable-shared --with-pic \
            --disable-examples --disable-oggtest --disable-vorbistest \
            --disable-sdltest --disable-asm --disable-spec \
            --with-ogg="$PREFIX" --with-vorbis="$PREFIX"
        make -j"$JOBS"
        make install
    )
    touch "$PREFIX/.codec-stamps/theora-${THEORA_VERSION}-ok"
fi
pkg-config --exists theoraenc theoradec && EXTRA_FFMPEG_FLAGS+=(--enable-libtheora)

# 3i. SVT-AV1 (libsvtav1 encoder, static -fPIC)
if [[ ! -f "$PREFIX/.codec-stamps/svtav1-${SVTAV1_VERSION}-ok" ]]; then
    echo "=== Building SVT-AV1 ${SVTAV1_VERSION} (static -fPIC, ${ABI}) ==="
    SRC="$WORK/svtav1-src"
    BLD="$WORK/svtav1-build"
    fetch_unpack "svtav1-${SVTAV1_VERSION}" "$SVTAV1_URL" "$SRC"
    rm -rf "$BLD"
    if [[ "$IS_ARM64" == "1" ]]; then
        SVT_ARCH_ARGS=(-DENABLE_NEON=ON -DENABLE_NEON_DOTPROD=OFF -DENABLE_NEON_I8MM=OFF -DENABLE_SVE=OFF -DENABLE_SVE2=OFF)
    else
        SVT_ARCH_ARGS=(-DENABLE_NEON=OFF -DENABLE_NEON_DOTPROD=OFF -DENABLE_NEON_I8MM=OFF -DENABLE_SVE=OFF -DENABLE_SVE2=OFF -DENABLE_AVX512=OFF)
    fi
    cmake -G Ninja -S "$SRC" -B "$BLD" \
        -DCMAKE_TOOLCHAIN_FILE="$CMAKE_TC" \
        -DANDROID_ABI="$ABI" -DANDROID_PLATFORM="android-${API}" -DANDROID_STL=c++_shared \
        -DCMAKE_BUILD_TYPE=Release -DCMAKE_INSTALL_PREFIX="$PREFIX" \
        -DBUILD_SHARED_LIBS=OFF -DCMAKE_POSITION_INDEPENDENT_CODE=ON \
        -DBUILD_APPS=OFF -DBUILD_TESTING=OFF \
        "${SVT_ARCH_ARGS[@]}" -DCOMPILE_AS_CPP=OFF
    cmake --build "$BLD" --parallel "$JOBS"
    cmake --install "$BLD"
    touch "$PREFIX/.codec-stamps/svtav1-${SVTAV1_VERSION}-ok"
fi
pkg-config --exists SvtAv1Enc && EXTRA_FFMPEG_FLAGS+=(--enable-libsvtav1)

# 4. Enable ffplay when SDL2 pkg-config is available
if [[ -n "$SDL2_PREFIX" ]] && pkg-config --exists sdl2; then
    EXTRA_FFMPEG_FLAGS+=(--enable-ffplay)
    echo "Enabled built-in ffplay via SDL2 ($(pkg-config --modversion sdl2))"
else
    EXTRA_FFMPEG_FLAGS+=(--disable-ffplay)
fi

# Sanitize cached x265.pc (also cleans any leftover token from earlier sed pass).
if [[ -f "$PREFIX/lib/pkgconfig/x265.pc" ]]; then
    echo "=== x265.pc (before sanitize) ==="
    cat "$PREFIX/lib/pkgconfig/x265.pc"
    python3 - "$PREFIX/lib/pkgconfig/x265.pc" <<'PY'
import re, sys
from pathlib import Path
p = Path(sys.argv[1])
txt = p.read_text(encoding="utf-8")
txt = re.sub(r'(?m)^Libs\.private:.*$', 'Libs.private: -lc++_shared -lm -ldl', txt)
p.write_text(txt, encoding="utf-8")
PY
    echo "=== x265.pc (after sanitize) ==="
    cat "$PREFIX/lib/pkgconfig/x265.pc"
    echo "pkg-config --static --libs x265 => $(pkg-config --static --libs x265 || true)"
fi

echo "=== Final FFmpeg extra codec/feature flags: ${EXTRA_FFMPEG_FLAGS[*]} ==="

TARBALL="$WORK/ffmpeg-${FFMPEG_VERSION}.tar.xz"
if [[ ! -f "$TARBALL" ]]; then
    echo "Downloading FFmpeg ${FFMPEG_VERSION}..."
    curl -fL --retry 4 -o "$TARBALL" "$FFMPEG_URL"
fi
echo "${FFMPEG_SHA256}  ${TARBALL}" | sha256sum -c -

SRC_DIR="$WORK/ffmpeg-${FFMPEG_VERSION}"
rm -rf "$SRC_DIR"
tar -xf "$TARBALL" -C "$WORK"

(
    cd "$SRC_DIR"
    FFMPEG_ARCH_ARGS=()
    if [[ "$IS_ARM64" == "1" ]]; then
        FFMPEG_ARCH_ARGS=(--arch="$FFMPEG_ARCH" --cpu="$FFMPEG_CPU" --enable-neon)
    else
        FFMPEG_ARCH_ARGS=(--arch="$FFMPEG_ARCH" --cpu="$FFMPEG_CPU")
        if command -v nasm >/dev/null 2>&1 || command -v yasm >/dev/null 2>&1; then
            FFMPEG_ARCH_ARGS+=(--enable-x86asm)
        else
            FFMPEG_ARCH_ARGS+=(--disable-x86asm --disable-inline-asm)
        fi
    fi
    if ! ./configure \
        --prefix="$PREFIX" \
        --enable-cross-compile \
        --target-os=android \
        "${FFMPEG_ARCH_ARGS[@]}" \
        --cc="$CC" \
        --cxx="$CXX" \
        --ar="$AR" \
        --ranlib="$RANLIB" \
        --strip="$STRIP" \
        --nm="$NM" \
        --pkg-config=pkg-config \
        --pkg-config-flags="--static" \
        --sysroot="$SYSROOT" \
        --enable-pic \
        --enable-shared \
        --disable-static \
        --enable-gpl \
        --enable-version3 \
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
        --extra-cflags="-O3 -fPIC -DANDROID -DSDL_MAIN_HANDLED -I$PREFIX/include" \
        --extra-ldflags="-Wl,-z,max-page-size=16384 -Wl,-Bsymbolic -L$PREFIX/lib${CRAFT_ROOT:+ -L$CRAFT_ROOT/lib -Wl,-rpath-link,$CRAFT_ROOT/lib}${SDL2_PREFIX:+ -L$SDL2_PREFIX/lib -Wl,-rpath-link,$SDL2_PREFIX/lib}" \
        --extra-libs="-lc++_shared -lm -ldl"; then
        echo "=== ffbuild/config.log tail ===" >&2
        tail -n 100 ffbuild/config.log >&2 || true
        exit 1
    fi

    make -j"$JOBS"
    make install
)

echo "$STAMP" > "$PREFIX/.kdenlive-ffmpeg-stamp"
ls -lh "$PREFIX/bin/" "$PREFIX/lib/libass.so" "$PREFIX/lib/libfribidi.so" "$PREFIX/lib/libavcodec.so" 2>/dev/null || true
echo "Installed ${STAMP} into $PREFIX"
