#!/usr/bin/env bash
# Cross-compile extra pure-C/C++ media & effect libraries (static -fPIC) for Android arm64-v8a / x86_64:
# - fftw3 (float + double) -> unlocks MLT plus: audiospectrum, dance, lightshow
# - vid.stab v1.1.2        -> unlocks MLT vidstab (video stabilization)
# - rubberband v4.0.0      -> unlocks MLT rbpitch (pitch-shift audio effects)
# - pixman 0.44.2 + cairo 1.18.2 -> unlocks Frei0r Cairo plugins (cairoblend, cairoaffineblend,
#                                   cairogradient, cairoimagegrid, mirr0r, shake0scillate)
set -Eeuo pipefail

PREFIX="${1:?Usage: build_extra_media.sh <install-prefix> <craft-root> [work-dir]}"
CRAFT_ROOT="${2:?}"
WORK="${3:-/tmp/qt-extra-media-build}"
_SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=abi.sh
source "$_SCRIPT_DIR/abi.sh"
JOBS="$(nproc 2>/dev/null || echo 4)"

FFTW_VERSION="3.3.10"
FFTW_URL="https://www.fftw.org/fftw-${FFTW_VERSION}.tar.gz"
VIDSTAB_VERSION="1.1.2"
VIDSTAB_URL="https://github.com/georgmartius/vid.stab/archive/refs/tags/v${VIDSTAB_VERSION}.tar.gz"
RUBBERBAND_VERSION="4.0.0"
RUBBERBAND_URL="https://github.com/breakfastquay/rubberband/archive/refs/tags/v${RUBBERBAND_VERSION}.tar.gz"
PIXMAN_VERSION="0.44.2"
PIXMAN_URL="https://gitlab.freedesktop.org/pixman/pixman/-/archive/pixman-${PIXMAN_VERSION}/pixman-pixman-${PIXMAN_VERSION}.tar.gz"
CAIRO_VERSION="1.18.2"
CAIRO_URL="https://gitlab.freedesktop.org/cairo/cairo/-/archive/${CAIRO_VERSION}/cairo-${CAIRO_VERSION}.tar.gz"

STAMP="extra-media-fftw${FFTW_VERSION}-vidstab${VIDSTAB_VERSION}-rb${RUBBERBAND_VERSION}-cairo${CAIRO_VERSION}-${ABI}"
if [[ -f "$PREFIX/.extra-media-stamp" ]] && grep -q "$STAMP" "$PREFIX/.extra-media-stamp" 2>/dev/null; then
    echo "Extra media libs ${STAMP} already installed in $PREFIX"
    exit 0
fi

API="${ANDROID_API:-28}"
NDK="${ANDROID_NDK_ROOT:-${ANDROID_NDK:-}}"
[[ -n "$NDK" && -d "$NDK" ]] || { echo "ERROR: ANDROID_NDK_ROOT not set" >&2; exit 1; }
TOOLCHAIN="$NDK/toolchains/llvm/prebuilt/linux-x86_64"
CC="$TOOLCHAIN/bin/${NDK_TARGET_TRIPLE}${API}-clang"
CXX="$TOOLCHAIN/bin/${NDK_TARGET_TRIPLE}${API}-clang++"
AR="$TOOLCHAIN/bin/llvm-ar"
RANLIB="$TOOLCHAIN/bin/llvm-ranlib"
STRIP="$TOOLCHAIN/bin/llvm-strip"
CMAKE_TC="$NDK/build/cmake/android.toolchain.cmake"

mkdir -p "$PREFIX/lib/pkgconfig" "$PREFIX/include" "$WORK" "$PREFIX/.stamps"
export PKG_CONFIG_LIBDIR="$PREFIX/lib/pkgconfig:$CRAFT_ROOT/lib/pkgconfig"
export PKG_CONFIG_PATH="$PKG_CONFIG_LIBDIR"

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

# 1. fftw3 (float + double, static -fPIC)
if [[ ! -f "$PREFIX/.stamps/fftw3-${FFTW_VERSION}-ok" ]]; then
    echo "=== Building fftw3 ${FFTW_VERSION} (float + double) ==="
    SRC="$WORK/fftw-src"
    fetch_unpack "fftw-${FFTW_VERSION}" "$FFTW_URL" "$SRC"
    for mode in float double; do
        BLD="$WORK/fftw-build-${mode}"
        rm -rf "$BLD"
        FLOAT_FLAG=OFF
        [[ "$mode" == "float" ]] && FLOAT_FLAG=ON
        cmake -G Ninja -S "$SRC" -B "$BLD" \
            -DCMAKE_TOOLCHAIN_FILE="$CMAKE_TC" \
            -DANDROID_ABI="$ABI" -DANDROID_PLATFORM="android-${API}" -DANDROID_STL=c++_shared \
            -DCMAKE_BUILD_TYPE=Release -DCMAKE_INSTALL_PREFIX="$PREFIX" \
            -DCMAKE_POLICY_VERSION_MINIMUM=3.5 \
            -DBUILD_SHARED_LIBS=OFF -DCMAKE_POSITION_INDEPENDENT_CODE=ON \
            -DBUILD_TESTS=OFF -DENABLE_OPENMP=OFF -DENABLE_THREADS=ON \
            -DENABLE_FLOAT="$FLOAT_FLAG" \
            -DCMAKE_C_FLAGS="-O3 -fPIC"
        cmake --build "$BLD" --parallel "$JOBS"
        cmake --install "$BLD"
    done
    touch "$PREFIX/.stamps/fftw3-${FFTW_VERSION}-ok"
fi

# 2. vid.stab v1.1.2 (static -fPIC)
if [[ ! -f "$PREFIX/.stamps/vidstab-${VIDSTAB_VERSION}-ok" ]]; then
    echo "=== Building vid.stab ${VIDSTAB_VERSION} (static -fPIC) ==="
    SRC="$WORK/vidstab-src"
    BLD="$WORK/vidstab-build"
    fetch_unpack "vidstab-${VIDSTAB_VERSION}" "$VIDSTAB_URL" "$SRC"
    rm -rf "$BLD"
    cmake -G Ninja -S "$SRC" -B "$BLD" \
        -DCMAKE_TOOLCHAIN_FILE="$CMAKE_TC" \
        -DANDROID_ABI="$ABI" -DANDROID_PLATFORM="android-${API}" -DANDROID_STL=c++_shared \
        -DCMAKE_BUILD_TYPE=Release -DCMAKE_INSTALL_PREFIX="$PREFIX" \
        -DCMAKE_POLICY_VERSION_MINIMUM=3.5 \
        -DBUILD_SHARED_LIBS=OFF -DCMAKE_POSITION_INDEPENDENT_CODE=ON \
        -DUSE_OMP=OFF -DSSE2_FOUND=OFF \
        -DCMAKE_C_FLAGS="-O3 -fPIC"
    cmake --build "$BLD" --parallel "$JOBS"
    cmake --install "$BLD"
    touch "$PREFIX/.stamps/vidstab-${VIDSTAB_VERSION}-ok"
fi

# 3. rubberband v4.0.0 (single-file amalgamation, zero external deps!)
if [[ ! -f "$PREFIX/.stamps/rubberband-${RUBBERBAND_VERSION}-ok" ]]; then
    echo "=== Building rubberband ${RUBBERBAND_VERSION} (static -fPIC) ==="
    SRC="$WORK/rubberband-src"
    fetch_unpack "rubberband-${RUBBERBAND_VERSION}" "$RUBBERBAND_URL" "$SRC"
    "$CXX" -O3 -fPIC -std=c++14 -I"$SRC" -I"$SRC/rubberband" -c "$SRC/single/RubberBandSingle.cpp" -o "$WORK/rubberband.o"
    rm -f "$PREFIX/lib/librubberband.a"
    "$AR" rcs "$PREFIX/lib/librubberband.a" "$WORK/rubberband.o"
    "$RANLIB" "$PREFIX/lib/librubberband.a"
    rm -rf "$PREFIX/include/rubberband"
    cp -a "$SRC/rubberband" "$PREFIX/include/rubberband"
    cat > "$PREFIX/lib/pkgconfig/rubberband.pc" <<EOF
prefix=$PREFIX
exec_prefix=\${prefix}
libdir=\${exec_prefix}/lib
includedir=\${prefix}/include

Name: rubberband
Description: Audio time-stretching and pitch-shifting library
Version: ${RUBBERBAND_VERSION}
Libs: -L\${libdir} -lrubberband -lc++_shared -lm
Cflags: -I\${includedir}
EOF
    touch "$PREFIX/.stamps/rubberband-${RUBBERBAND_VERSION}-ok"
fi

# 4. pixman + cairo (unlocks Frei0r Cairo plugins: cairoblend, cairoaffineblend,
#    cairogradient, cairoimagegrid, mirr0r, shake0scillate)
if [[ ! -f "$PREFIX/.stamps/cairo-${CAIRO_VERSION}-ok" ]]; then
    if ! command -v meson >/dev/null 2>&1; then
        echo "Installing meson for pixman/cairo cross-build..."
        pip3 install --break-system-packages -q meson 2>/dev/null || pip3 install -q meson 2>/dev/null || \
            (apt-get update -qq && DEBIAN_FRONTEND=noninteractive apt-get install -y -qq --no-install-recommends meson) || true
    fi
    if command -v meson >/dev/null 2>&1; then
        CROSS_FILE="$WORK/android-${ABI}.meson"
        cat > "$CROSS_FILE" <<EOF
[binaries]
c = '$CC'
cpp = '$CXX'
ar = '$AR'
strip = '$STRIP'
pkg-config = 'pkg-config'

[properties]
pkg_config_libdir = '$PKG_CONFIG_LIBDIR'
needs_exe_wrapper = true

[host_machine]
system = 'android'
cpu_family = '${CMAKE_PROCESSOR}'
cpu = '${CMAKE_PROCESSOR}'
endian = 'little'
EOF
        if [[ ! -f "$PREFIX/.stamps/pixman-${PIXMAN_VERSION}-ok" ]]; then
            echo "=== Building pixman ${PIXMAN_VERSION} (static -fPIC) ==="
            PSRC="$WORK/pixman-src"
            PBLD="$WORK/pixman-build"
            fetch_unpack "pixman-${PIXMAN_VERSION}" "$PIXMAN_URL" "$PSRC"
            rm -rf "$PBLD"
            meson setup "$PBLD" "$PSRC" \
                --cross-file "$CROSS_FILE" \
                --prefix="$PREFIX" \
                --default-library=static \
                --buildtype=release \
                -Dc_args="-O3 -fPIC" \
                -Dtests=disabled -Ddemos=disabled -Dgtk=disabled -Dlibpng=disabled
            ninja -C "$PBLD" -j"$JOBS"
            ninja -C "$PBLD" install
            touch "$PREFIX/.stamps/pixman-${PIXMAN_VERSION}-ok"
        fi

        echo "=== Building cairo ${CAIRO_VERSION} (static -fPIC) ==="
        CSRC="$WORK/cairo-src"
        CBLD="$WORK/cairo-build"
        fetch_unpack "cairo-${CAIRO_VERSION}" "$CAIRO_URL" "$CSRC"
        rm -rf "$CBLD"
        FREETYPE_OPT=disabled
        pkg-config --exists freetype2 && FREETYPE_OPT=enabled
        PNG_OPT=disabled
        (pkg-config --exists libpng || pkg-config --exists libpng16) && PNG_OPT=enabled
        meson setup "$CBLD" "$CSRC" \
            --cross-file "$CROSS_FILE" \
            --prefix="$PREFIX" \
            --default-library=static \
            --buildtype=release \
            -Dc_args="-O3 -fPIC" \
            -Dfreetype="$FREETYPE_OPT" \
            -Dfontconfig=disabled \
            -Ddwrite=disabled \
            -Dpng="$PNG_OPT" \
            -Dzlib=enabled \
            -Dxcb=disabled \
            -Dxlib=disabled \
            -Dxlib-xcb=disabled \
            -Dquartz=disabled \
            -Dtee=disabled \
            -Dglib=disabled \
            -Dspectre=disabled \
            -Dsymbol-lookup=disabled \
            -Dtests=disabled \
            -Dgtk2-utils=disabled \
            -Dgtk_doc=false
        ninja -C "$CBLD" -j"$JOBS"
        ninja -C "$CBLD" install
        touch "$PREFIX/.stamps/cairo-${CAIRO_VERSION}-ok"
    else
        echo "WARNING: meson unavailable; skipping pixman/cairo" >&2
    fi
fi

echo "=== Installed extra media pkg-config files ==="
ls -la "$PREFIX/lib/pkgconfig/" || true
echo "$STAMP" > "$PREFIX/.extra-media-stamp"
echo "Installed ${STAMP} into $PREFIX"
