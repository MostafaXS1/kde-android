#!/usr/bin/env bash
# Cross-compile KDE KTextEditor v6.33.0 for Android (arm64-v8a / x86_64).
# KTextEditor is a Tier-4 KF6 framework not prebuilt in KDE Craft's Android binary cache,
# so we compile it once per ABI and cache the install prefix under .kdenlive-cache/<abi>/.
set -Eeuo pipefail

PREFIX="${1:?Usage: build_ktexteditor.sh <install-prefix> <craft-root> <ecm-dir> [work-dir] [kf6-extra-prefix]}"
CRAFT_ROOT="${2:?}"
ECM_DIR="${3:?}"
WORK="${4:-/tmp/ktexteditor-build}"
KF6_EXTRA_PREFIX="${5:-}"
KF_TAG="${KF_TAG:-v6.33.0}"
API="${ANDROID_API:-28}"
_SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=abi.sh
source "$_SCRIPT_DIR/abi.sh"
JOBS="$(nproc 2>/dev/null || echo 4)"

STAMP="$PREFIX/.stamps/ktexteditor-${KF_TAG}-${ABI}-v1"
KTE_SO=""
for cand in "$PREFIX/lib/libKF6TextEditor_${ABI}.so" "$PREFIX/lib/libKF6TextEditor.so"; do
    if [[ -f "$cand" ]]; then KTE_SO="$cand"; break; fi
done
if [[ -n "$KTE_SO" && -f "$PREFIX/lib/cmake/KF6TextEditor/KF6TextEditorConfig.cmake" ]]; then
    touch "$STAMP"
    echo "KTextEditor ${KF_TAG} (${ABI}) already installed in $PREFIX ($KTE_SO)"
    exit 0
fi

NDK="${ANDROID_NDK_ROOT:-${ANDROID_NDK:-}}"
[[ -n "$NDK" && -d "$NDK" ]] || { echo "ERROR: ANDROID_NDK_ROOT not set" >&2; exit 1; }
QT_HOST_PATH="${QT_HOST_PATH:-/opt/nativetooling}"
KF6_HOST_TOOLING="${KF6_HOST_TOOLING:-/opt/nativetooling6}"
HOST_NDK_LIB="$NDK/toolchains/llvm/prebuilt/linux-x86_64/lib"

mkdir -p "$PREFIX" "$WORK" "$PREFIX/.stamps"
SRC="$WORK/ktexteditor-src"
BLD="$WORK/ktexteditor-build"
rm -rf "$SRC" "$BLD"
echo "=== Cloning KTextEditor ${KF_TAG} ==="
git clone --depth=1 --branch "$KF_TAG" https://invent.kde.org/frameworks/ktexteditor.git "$SRC"
python3 "$_SCRIPT_DIR/patch_ktexteditor.py" "$SRC"

QT_CMAKE="$CRAFT_ROOT/bin/qt-cmake"
[[ -x "$QT_CMAKE" ]] || QT_CMAKE="cmake"

# KTextEditor requires ECM >= 6.33.0 (ECMInstalledLibraryCheck etc.)
ECM_VER_FILE="$ECM_DIR/ECMConfigVersion.cmake"
if [[ ! -f "$ECM_VER_FILE" ]] || ! grep -qE 'PACKAGE_VERSION "6\.(3[3-9]|[4-9][0-9])\.' "$ECM_VER_FILE"; then
    echo "Installing extra-cmake-modules v6.33.0 for KTextEditor..."
    rm -rf "$WORK/ecm-src" "$WORK/ecm-build" "$WORK/ecm-install"
    git clone --depth=1 --branch v6.33.0 https://invent.kde.org/frameworks/extra-cmake-modules.git "$WORK/ecm-src"
    cmake -G Ninja -S "$WORK/ecm-src" -B "$WORK/ecm-build" \
        -DCMAKE_INSTALL_PREFIX="$WORK/ecm-install" -DBUILD_TESTING=OFF \
        -DBUILD_QTHELP_DOCS=OFF -DBUILD_HTML_DOCS=OFF -DBUILD_MAN_DOCS=OFF
    cmake --install "$WORK/ecm-build"
    ECM_DIR="$WORK/ecm-install/share/ECM/cmake"
fi

KCFG_TARGETS="$(find "$KF6_HOST_TOOLING" "$QT_HOST_PATH" "$CRAFT_ROOT" -maxdepth 6 -name 'KF6ConfigCompilerTargets.cmake' 2>/dev/null | head -n 1 || true)"
KCFG_ARGS=()
[[ -n "$KCFG_TARGETS" ]] && KCFG_ARGS+=(-D"KCONFIGCOMPILER_PATH=$KCFG_TARGETS")

KPKG_TARGETS="$(find "$KF6_HOST_TOOLING" "$QT_HOST_PATH" "$KF6_EXTRA_PREFIX" "$CRAFT_ROOT" -maxdepth 6 -name 'KF6PackageToolsTargets.cmake' 2>/dev/null | head -n 1 || true)"
[[ -n "$KPKG_TARGETS" ]] && KCFG_ARGS+=(-D"KPACKAGE_TARGETSFILE=$KPKG_TARGETS")

PREFIX_PATH="$CRAFT_ROOT"
if [[ -n "$KF6_EXTRA_PREFIX" && -d "$KF6_EXTRA_PREFIX" ]]; then
    PREFIX_PATH="$KF6_EXTRA_PREFIX;$PREFIX_PATH"
fi

export PKG_CONFIG_LIBDIR="$KF6_EXTRA_PREFIX/lib/pkgconfig:$CRAFT_ROOT/lib/pkgconfig:$PREFIX/lib/pkgconfig"
export PKG_CONFIG_PATH="$PKG_CONFIG_LIBDIR"

echo "=== Configuring KTextEditor ${KF_TAG} (${ABI}) ==="
"$QT_CMAKE" -G Ninja -S "$SRC" -B "$BLD" \
    -DCMAKE_TOOLCHAIN_FILE="$NDK/build/cmake/android.toolchain.cmake" \
    -DANDROID_ABI="$ABI" \
    -DANDROID_PLATFORM="android-${API}" \
    -DANDROID_STL=c++_shared \
    -DCMAKE_BUILD_TYPE=Release \
    -DCMAKE_INSTALL_PREFIX="$PREFIX" \
    -DCMAKE_IGNORE_PATH="$HOST_NDK_LIB" \
    -DCMAKE_PREFIX_PATH="$PREFIX_PATH" \
    -DCMAKE_FIND_ROOT_PATH_MODE_LIBRARY=BOTH \
    -DCMAKE_FIND_ROOT_PATH_MODE_INCLUDE=BOTH \
    -DCMAKE_FIND_ROOT_PATH_MODE_PACKAGE=BOTH \
    -DKF_IGNORE_PLATFORM_CHECK=ON \
    -DECM_DIR="$ECM_DIR" \
    -DQT_HOST_PATH="$QT_HOST_PATH" \
    -DKF6_HOST_TOOLING="$KF6_HOST_TOOLING" \
    "${KCFG_ARGS[@]}" \
    -DENABLE_PCH=OFF \
    -DENABLE_KAUTH=OFF \
    -DBUILD_TESTING=OFF \
    -DBUILD_QCH=OFF \
    -DBUILD_EXAMPLES=OFF \
    -DWARNINGS_AS_ERRORS=OFF \
    -DCMAKE_SHARED_LINKER_FLAGS="-Wl,-z,max-page-size=16384"

echo "=== Building KTextEditor ${KF_TAG} (${ABI}) ==="
cmake --build "$BLD" --parallel "$JOBS"
cmake --install "$BLD"

KTE_SO=""
for cand in "$PREFIX/lib/libKF6TextEditor_${ABI}.so" "$PREFIX/lib/libKF6TextEditor.so"; do
    if [[ -f "$cand" ]]; then KTE_SO="$cand"; break; fi
done
if [[ -z "$KTE_SO" ]]; then
    echo "ERROR: libKF6TextEditor*.so not found in $PREFIX/lib" >&2
    ls -la "$PREFIX/lib" >&2 || true
    exit 1
fi
test -f "$PREFIX/lib/cmake/KF6TextEditor/KF6TextEditorConfig.cmake"
touch "$STAMP"
echo "Installed KTextEditor ${KF_TAG} (${ABI}) into $PREFIX ($KTE_SO)"
