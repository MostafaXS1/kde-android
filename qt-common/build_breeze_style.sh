#!/usr/bin/env bash
# Cross-compile real KDE Breeze 6 QStyle plugin (breeze6) for Android arm64-v8a / x86_64.
# Gives literal 1:1 desktop Kdenlive menu, context menu, scrollbar, slider, checkbox,
# tab, button, and toolbar spacing/rendering (no QSS approximation needed).
set -Eeuo pipefail

PREFIX="${1:?Usage: build_breeze_style.sh <install-prefix> <craft-root> <ecm-dir> [work-dir] [kf6-extra-prefix]}"
CRAFT_ROOT="${2:?}"
ECM_DIR="${3:?}"
WORK="${4:-/tmp/qt-breeze-style-build}"
KF6_EXTRA_PREFIX="${5:-}"
API="${ANDROID_API:-28}"
_SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=abi.sh
source "$_SCRIPT_DIR/abi.sh"
JOBS="$(nproc 2>/dev/null || echo 4)"
BREEZE_URL="https://invent.kde.org/plasma/breeze/-/archive/master/breeze-master.tar.gz"
STAMP="breeze6-style-android-${ABI}-v1"

if [[ -f "$PREFIX/.breeze-style-stamp" ]] && grep -q "$STAMP" "$PREFIX/.breeze-style-stamp" 2>/dev/null \
   && find "$PREFIX" -name '*breeze6*.so' | grep -q .; then
    echo "Breeze6 QStyle plugin already installed in $PREFIX"
    exit 0
fi

NDK="${ANDROID_NDK_ROOT:-${ANDROID_NDK:-}}"
[[ -n "$NDK" && -d "$NDK" ]] || { echo "ERROR: ANDROID_NDK_ROOT not set" >&2; exit 1; }
QT_HOST_PATH="${QT_HOST_PATH:-/opt/nativetooling}"
KF6_HOST_TOOLING="${KF6_HOST_TOOLING:-/opt/nativetooling6}"

mkdir -p "$PREFIX" "$WORK"
TAR="$WORK/breeze-master.tar.gz"
if [[ ! -s "$TAR" ]]; then
    echo "Downloading KDE Breeze source..."
    curl -fL --retry 4 -o "$TAR" "$BREEZE_URL"
fi
SRC="$WORK/breeze-src"
BLD="$WORK/breeze-build"
rm -rf "$SRC" "$BLD" && mkdir -p "$SRC"
tar -xf "$TAR" -C "$SRC" --strip-components=1

KCFG_TARGETS="$(find "$KF6_HOST_TOOLING" "$QT_HOST_PATH" "$CRAFT_ROOT" -maxdepth 6 -name 'KF6ConfigCompilerTargets.cmake' 2>/dev/null | head -n 1 || true)"
KCFG_ARGS=()
[[ -n "$KCFG_TARGETS" ]] && KCFG_ARGS+=(-D"KCONFIGCOMPILER_PATH=$KCFG_TARGETS")

QT_CMAKE="$CRAFT_ROOT/bin/qt-cmake"
[[ -x "$QT_CMAKE" ]] || QT_CMAKE="cmake"

"$QT_CMAKE" -G Ninja -S "$SRC" -B "$BLD" \
    -DCMAKE_TOOLCHAIN_FILE="$NDK/build/cmake/android.toolchain.cmake" \
    -DANDROID_ABI="$ABI" \
    -DANDROID_PLATFORM="android-${API}" \
    -DANDROID_STL=c++_shared \
    -DCMAKE_BUILD_TYPE=Release \
    -DCMAKE_INSTALL_PREFIX="$PREFIX" \
    -DCMAKE_IGNORE_PATH="$NDK/toolchains/llvm/prebuilt/linux-x86_64/lib" \
    -DCMAKE_PREFIX_PATH="${KF6_EXTRA_PREFIX:+$KF6_EXTRA_PREFIX;}$CRAFT_ROOT" \
    -DCMAKE_FIND_ROOT_PATH_MODE_LIBRARY=BOTH \
    -DCMAKE_FIND_ROOT_PATH_MODE_INCLUDE=BOTH \
    -DCMAKE_FIND_ROOT_PATH_MODE_PACKAGE=BOTH \
    -DECM_DIR="$ECM_DIR" \
    "${KCFG_ARGS[@]}" \
    -DQT_HOST_PATH="$QT_HOST_PATH" \
    -DKF6_HOST_TOOLING="$KF6_HOST_TOOLING" \
    -DBUILD_QT5=OFF \
    -DBUILD_QT6=ON \
    -DBUILD_CURSOR=OFF \
    -DBUILD_TESTING=OFF \
    -DBUILD_WITH_QTQUICK=OFF \
    -DWITH_DECORATIONS=OFF \
    -DWITH_WALLPAPERS=OFF \
    -DCMAKE_SHARED_LINKER_FLAGS="-Wl,-z,max-page-size=16384"

cmake --build "$BLD" --parallel "$JOBS" --target breeze6
cmake --install "$BLD" || true
# Ensure the built breeze6 module is installed into PREFIX/plugins/styles even if optional subdirs fail install.
mkdir -p "$PREFIX/plugins/styles"
FOUND_BREEZE="$(find "$BLD" "$PREFIX" -name '*breeze6*.so' | head -n 1 || true)"
if [[ -z "$FOUND_BREEZE" ]]; then
    echo "ERROR: breeze6.so was not built!" >&2
    exit 1
fi
cp -f "$FOUND_BREEZE" "$PREFIX/plugins/styles/libplugins_styles_breeze6_${ABI}.so"
echo "$STAMP" > "$PREFIX/.breeze-style-stamp"
ls -lh "$PREFIX/plugins/styles/"
echo "Installed Breeze6 QStyle plugin into $PREFIX/plugins/styles/libplugins_styles_breeze6_${ABI}.so"
