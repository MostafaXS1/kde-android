#!/usr/bin/env bash
# Cross-compile KDDockWidgets 2.4.1 (Qt6 widgets frontend) for Android arm64-v8a / x86_64
# with the missing Q_OS_ANDROID guard around QtGui/private/qtx11extras_p.h.
set -Eeuo pipefail

PREFIX="${1:?Usage: build_kddockwidgets.sh <install-prefix> <craft-root> [work-dir]}"
CRAFT_ROOT="${2:?}"
WORK="${3:-/tmp/kdenlive-kddw-build}"
JOBS="$(nproc 2>/dev/null || echo 4)"
API="${ANDROID_API:-28}"
_SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=abi.sh
source "$_SCRIPT_DIR/abi.sh"
KDDW_VERSION="${KDDW_VERSION:-2.4.1}"
KDDW_SHA256="5cd9495d9316cf6cc937bb328a7fd491c3248ef2469cfa42511f1039f6148aca"
KDDW_URL="https://github.com/KDAB/KDDockWidgets/releases/download/v${KDDW_VERSION}/kddockwidgets-${KDDW_VERSION}.tar.gz"

if [[ -f "$PREFIX/lib/cmake/KDDockWidgets-qt6/KDDockWidgets-qt6Config.cmake" ]]; then
    echo "KDDockWidgets ${KDDW_VERSION} (${ABI}) already installed in $PREFIX"
    exit 0
fi

NDK="${ANDROID_NDK_ROOT:-${ANDROID_NDK:-}}"
[[ -n "$NDK" && -d "$NDK" ]] || { echo "ERROR: ANDROID_NDK_ROOT not set" >&2; exit 1; }

mkdir -p "$PREFIX" "$WORK"
TARBALL="$WORK/kddockwidgets-${KDDW_VERSION}.tar.gz"
if [[ ! -f "$TARBALL" ]]; then
    echo "Downloading KDDockWidgets ${KDDW_VERSION}..."
    curl -fL --retry 4 -o "$TARBALL" "$KDDW_URL"
fi
echo "${KDDW_SHA256}  ${TARBALL}" | sha256sum -c -

SRC_DIR="$WORK/KDDockWidgets-${KDDW_VERSION}"
rm -rf "$SRC_DIR"
tar -xf "$TARBALL" -C "$WORK"

# Patch Linux-only X11 private header guards that break on Android (where Q_OS_LINUX is defined).
python3 - "$SRC_DIR" <<'PY'
from pathlib import Path
import sys

root = Path(sys.argv[1])
patched = 0
for p in root.rglob("*.cpp"):
    t = p.read_text(encoding="utf-8", errors="ignore")
    if "qtx11extras_p.h" in t or "QX11Info::isCompositingManagerRunning" in t:
        orig = t
        t = t.replace(
            "QT_VERSION >= QT_VERSION_CHECK(6, 0, 0) && defined(Q_OS_LINUX)",
            "QT_VERSION >= QT_VERSION_CHECK(6, 0, 0) && defined(Q_OS_LINUX) && !defined(Q_OS_ANDROID)",
        )
        t = t.replace(
            "QT_VERSION >= QT_VERSION_CHECK(6, 0, 0) && defined(Q_OS_LINUX) && !defined(Q_OS_ANDROID) && !defined(Q_OS_ANDROID)",
            "QT_VERSION >= QT_VERSION_CHECK(6, 0, 0) && defined(Q_OS_LINUX) && !defined(Q_OS_ANDROID)",
        )
        if t != orig:
            p.write_text(t, encoding="utf-8")
            print(f"Patched X11 guard in {p.relative_to(root)}")
            patched += 1
if not patched:
    raise SystemExit("ERROR: Expected to patch ClassicIndicatorsWindow.cpp X11 guard")
PY

BUILD_DIR="$WORK/kddw-build"
rm -rf "$BUILD_DIR"

cmake -G Ninja -S "$SRC_DIR" -B "$BUILD_DIR" \
    -DCMAKE_TOOLCHAIN_FILE="$NDK/build/cmake/android.toolchain.cmake" \
    -DANDROID_ABI="$ABI" \
    -DANDROID_PLATFORM="android-${API}" \
    -DANDROID_STL=c++_shared \
    -DCMAKE_BUILD_TYPE=Release \
    -DCMAKE_INSTALL_PREFIX="$PREFIX" \
    -DCMAKE_PREFIX_PATH="$CRAFT_ROOT;$PREFIX" \
    -DQT_HOST_PATH="${QT_HOST_PATH:-/opt/nativetooling}" \
    -DCMAKE_FIND_ROOT_PATH_MODE_LIBRARY=BOTH \
    -DCMAKE_FIND_ROOT_PATH_MODE_INCLUDE=BOTH \
    -DCMAKE_FIND_ROOT_PATH_MODE_PACKAGE=BOTH \
    -DKDDockWidgets_QT6=ON \
    -DKDDockWidgets_FRONTENDS=qtwidgets \
    -DKDDockWidgets_NO_SPDLOG=ON \
    -DKDDockWidgets_EXAMPLES=OFF \
    -DKDDockWidgets_TESTS=OFF \
    -DCMAKE_SHARED_LINKER_FLAGS="-Wl,-z,max-page-size=16384"

cmake --build "$BUILD_DIR" --parallel "$JOBS"
cmake --install "$BUILD_DIR"
echo "Installed KDDockWidgets ${KDDW_VERSION} into $PREFIX"
