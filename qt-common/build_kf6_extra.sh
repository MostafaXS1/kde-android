#!/usr/bin/env bash
# Cross-compile the 4 KF6 v6.33.0 frameworks that KDE Craft skips on Android
# (kfilemetadata, knotifyconfig, knewstuff, purpose) plus their small pure-KF6 deps.
set -Eeuo pipefail

PREFIX="${1:?Usage: build_kf6_extra.sh <install-prefix> <craft-root> <ecm-dir> [work-dir]}"
CRAFT_ROOT="${2:?}"
ECM_DIR="${3:?}"
WORK="${4:-/tmp/kdenlive-kf6-extra-build}"
KF_TAG="${KF_TAG:-v6.33.0}"
API="${ANDROID_API:-28}"
_SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=abi.sh
source "$_SCRIPT_DIR/abi.sh"
JOBS="$(nproc 2>/dev/null || echo 4)"

NDK="${ANDROID_NDK_ROOT:-${ANDROID_NDK:-}}"
[[ -n "$NDK" && -d "$NDK" ]] || { echo "ERROR: ANDROID_NDK_ROOT not set" >&2; exit 1; }

QT_HOST_PATH="${QT_HOST_PATH:-/opt/nativetooling}"
KF6_HOST_TOOLING="${KF6_HOST_TOOLING:-/opt/nativetooling6}"
HOST_NDK_LIB="$NDK/toolchains/llvm/prebuilt/linux-x86_64/lib"

echo "=== Host KF6 tooling probe ==="
ls -la "$KF6_HOST_TOOLING/bin" "$KF6_HOST_TOOLING/lib/cmake" 2>/dev/null || true
KCFG_TARGETS="$(find "$KF6_HOST_TOOLING" "$QT_HOST_PATH" "$CRAFT_ROOT" -maxdepth 6 -name 'KF6ConfigCompilerTargets.cmake' 2>/dev/null | head -n 1 || true)"
KCFG_ARGS=()
if [[ -n "$KCFG_TARGETS" ]]; then
    echo "Found KF6ConfigCompilerTargets.cmake: $KCFG_TARGETS"
    KCFG_ARGS+=(-D"KCONFIGCOMPILER_PATH=$KCFG_TARGETS")
fi

# Ordered dependency graph matching container KF6 6.33.0
PKGS=(
    attica
    kpackage
    syndication
    kitemmodels
    prison
    kirigami
    kcmutils
    kfilemetadata
    knotifyconfig
    knewstuff
    purpose
    kio
    kplotting
    kunitconversion
)

mkdir -p "$PREFIX" "$WORK" "$PREFIX/.stamps"

# Upstream KF6KCMUtils 6.33.0 installs a Config.cmake that looks for
# KF6KCMUtils/KF6KCMUtilsToolingTargets.cmake under ${CMAKE_CURRENT_LIST_DIR}
# (producing a nested KF6KCMUtils/KF6KCMUtils path) and then unconditionally
# includes the resulting *-NOTFOUND variable during cross-compilation.
# Patch existing cached prefixes (and any freshly installed one below) so
# find_package(KF6 COMPONENTS KCMUtils) works for Calligra/Plan builds.
fix_kcmutils_config() {
    local cfg="$PREFIX/lib/cmake/KF6KCMUtils/KF6KCMUtilsConfig.cmake"
    [[ -f "$cfg" ]] || return 0
    python3 - "$cfg" <<'PY'
from pathlib import Path
import re
import sys

p = Path(sys.argv[1])
t = p.read_text(encoding="utf-8")
marker = "# ANDROID_FIX_KCMUTILS_TOOLING"
if marker in t:
    raise SystemExit(0)
old = '''    find_file(KCMUTILS_TARGETSFILE KF6KCMUtils/KF6KCMUtilsToolingTargets.cmake
        PATHS ${KF6_HOST_TOOLING} ${CMAKE_CURRENT_LIST_DIR}
        NO_DEFAULT_PATH
        NO_CMAKE_FIND_ROOT_PATH)
    include("${KCMUTILS_TARGETSFILE}")'''
new = '''    # ANDROID_FIX_KCMUTILS_TOOLING
    find_file(KCMUTILS_TARGETSFILE KF6KCMUtilsToolingTargets.cmake
        PATHS ${KF6_HOST_TOOLING} ${CMAKE_CURRENT_LIST_DIR}
        NO_DEFAULT_PATH
        NO_CMAKE_FIND_ROOT_PATH)
    if(KCMUTILS_TARGETSFILE)
        include("${KCMUTILS_TARGETSFILE}")
    endif()'''
if old in t:
    t = t.replace(old, new, 1)
else:
    pat = re.compile(
        r'find_file\(KCMUTILS_TARGETSFILE\s+KF6KCMUtils/KF6KCMUtilsToolingTargets\.cmake.*?NO_CMAKE_FIND_ROOT_PATH\)\s*\n\s*include\("\$\{KCMUTILS_TARGETSFILE\}"\)',
        re.S,
    )
    t2, n = pat.subn(new, t, count=1)
    if n != 1:
        raise SystemExit(f"ERROR: KF6KCMUtilsConfig.cmake anchor not found in {p}")
    t = t2
p.write_text(t, encoding="utf-8")
print(f"[fix_kcmutils_config] patched {p}")
PY
}
fix_kcmutils_config

ALL_OK=1
for pkg in "${PKGS[@]}"; do
    if [[ ! -f "$PREFIX/.stamps/${pkg}-${KF_TAG}" ]]; then
        ALL_OK=0
        break
    fi
done
if [[ "$ALL_OK" -eq 1 ]]; then
    echo "All extra KF6 ${KF_TAG} packages already installed in $PREFIX"
    exit 0
fi

QT_CMAKE="$CRAFT_ROOT/bin/qt-cmake"
[[ -x "$QT_CMAKE" ]] || QT_CMAKE="cmake"

export PKG_CONFIG_LIBDIR="$CRAFT_ROOT/lib/pkgconfig:$PREFIX/lib/pkgconfig"
export PKG_CONFIG_PATH="$PKG_CONFIG_LIBDIR"
export QML_IMPORT_PATH="$PREFIX/qml:$CRAFT_ROOT/qml"
export QML2_IMPORT_PATH="$QML_IMPORT_PATH"

for pkg in "${PKGS[@]}"; do
    STAMP="$PREFIX/.stamps/${pkg}-${KF_TAG}"
    if [[ -f "$STAMP" ]]; then
        echo "Skipping already-built $pkg ($KF_TAG)"
        continue
    fi
    echo "=== Building KF6 extra: $pkg ($KF_TAG) ==="
    SRC="$WORK/${pkg}-src"
    BLD="$WORK/${pkg}-build"
    rm -rf "$SRC" "$BLD"
    git clone --depth=1 --branch "$KF_TAG" "https://invent.kde.org/frameworks/${pkg}.git" "$SRC"

    # Extra per-package flags to avoid optional desktop-only dependencies
    EXTRA_FLAGS=()
    case "$pkg" in
        kfilemetadata)
            EXTRA_FLAGS+=(
                -DCMAKE_DISABLE_FIND_PACKAGE_FFmpeg=ON
                -DCMAKE_DISABLE_FIND_PACKAGE_Poppler=ON
                -DCMAKE_DISABLE_FIND_PACKAGE_Taglib=ON
                -DCMAKE_DISABLE_FIND_PACKAGE_LibExiv2=ON
                -DCMAKE_DISABLE_FIND_PACKAGE_EPub=ON
                -DCMAKE_DISABLE_FIND_PACKAGE_CatDoc=ON
                -DCMAKE_DISABLE_FIND_PACKAGE_Xattr=ON
                -DCMAKE_DISABLE_FIND_PACKAGE_QMobipocket6=ON
                -DCMAKE_DISABLE_FIND_PACKAGE_libappimage=ON
            )
            ;;
        kpackage)
            EXTRA_FLAGS+=(-DCMAKE_DISABLE_FIND_PACKAGE_KF6DocTools=ON)
            ;;
        knotifyconfig)
            EXTRA_FLAGS+=(-DCMAKE_DISABLE_FIND_PACKAGE_Canberra=ON)
            ;;
        prison)
            EXTRA_FLAGS+=(
                -DKDE_INSTALL_QMLDIR=qml
                -DWITH_ZXING=OFF
                -DWITH_MULTIMEDIA=OFF
            )
            ;;
        kirigami|kitemmodels|kcmutils|knewstuff|purpose)
            EXTRA_FLAGS+=(-DKDE_INSTALL_QMLDIR=qml -DCMAKE_DISABLE_FIND_PACKAGE_KF6DocTools=ON)
            ;;
        kio)
            # Upstream KIO v6.33.0 skips filewidgets on Android even though KIOFileWidgets
            # has no X11/Wayland/DBus deps; enable it so Kdenlive keeps KUrlRequester/KFileWidget.
            python3 - "$SRC/src/CMakeLists.txt" <<'PY'
from pathlib import Path
import sys
p = Path(sys.argv[1])
t = p.read_text(encoding="utf-8")
old = "        if (NOT ANDROID)\n            add_subdirectory(filewidgets)\n            add_subdirectory(urifilters)\n        endif()"
new = "        add_subdirectory(filewidgets)\n        if (NOT ANDROID)\n            add_subdirectory(urifilters)\n        endif()"
if old in t:
    p.write_text(t.replace(old, new, 1), encoding="utf-8")
    print("kio src/CMakeLists.txt: enabled KIOFileWidgets for Android")
else:
    raise SystemExit("ERROR: kio src/CMakeLists.txt filewidgets anchor not found")
PY
            EXTRA_FLAGS+=(
                -DKIOCORE_ONLY=OFF
                -DKIOGUI_ONLY=OFF
                -DENABLE_PCH=OFF
                -DCMAKE_DISABLE_FIND_PACKAGE_KF6DocTools=ON
                -DCMAKE_DISABLE_FIND_PACKAGE_KF6Crash=ON
                -DCMAKE_DISABLE_FIND_PACKAGE_KF6KDED=ON
                -DCMAKE_DISABLE_FIND_PACKAGE_ACL=ON
            )
            ;;
        kplotting|kunitconversion)
            EXTRA_FLAGS+=(-DCMAKE_DISABLE_FIND_PACKAGE_KF6DocTools=ON)
            ;;
    esac

    PKG_KCFG_ARGS=("${KCFG_ARGS[@]}")
    KPKG_TARGETS="$(find "$KF6_HOST_TOOLING" "$QT_HOST_PATH" "$PREFIX" "$CRAFT_ROOT" -maxdepth 6 -name 'KF6PackageToolsTargets.cmake' 2>/dev/null | head -n 1 || true)"
    if [[ -n "$KPKG_TARGETS" ]]; then
        echo "Found KF6PackageToolsTargets.cmake: $KPKG_TARGETS"
        PKG_KCFG_ARGS+=(-D"KPACKAGE_TARGETSFILE=$KPKG_TARGETS")
    fi

    "$QT_CMAKE" -G Ninja -S "$SRC" -B "$BLD" \
        -DCMAKE_TOOLCHAIN_FILE="$NDK/build/cmake/android.toolchain.cmake" \
        -DANDROID_ABI="$ABI" \
        -DANDROID_PLATFORM="android-${API}" \
        -DANDROID_STL=c++_shared \
        -DCMAKE_BUILD_TYPE=Release \
        -DCMAKE_INSTALL_PREFIX="$PREFIX" \
        -DCMAKE_IGNORE_PATH="$HOST_NDK_LIB" \
        -DCMAKE_PREFIX_PATH="$PREFIX;$CRAFT_ROOT" \
        -DCMAKE_FIND_ROOT_PATH_MODE_LIBRARY=BOTH \
        -DCMAKE_FIND_ROOT_PATH_MODE_INCLUDE=BOTH \
        -DCMAKE_FIND_ROOT_PATH_MODE_PACKAGE=BOTH \
        -DKF_IGNORE_PLATFORM_CHECK=ON \
        -DECM_DIR="$ECM_DIR" \
        -DQT_HOST_PATH="$QT_HOST_PATH" \
        -DKF6_HOST_TOOLING="$KF6_HOST_TOOLING" \
        -DQML_IMPORT_PATH="$PREFIX/qml;$CRAFT_ROOT/qml" \
        "${PKG_KCFG_ARGS[@]}" \
        -DBUILD_TESTING=OFF \
        -DBUILD_QCH=OFF \
        -DBUILD_EXAMPLES=OFF \
        -DBUILD_DESIGNERPLUGIN=OFF \
        -DWITH_DBUS=OFF \
        -DUSE_DBUS=OFF \
        -DENABLE_TESTING=OFF \
        -DCMAKE_SHARED_LINKER_FLAGS="-Wl,-z,max-page-size=16384" \
        "${EXTRA_FLAGS[@]}"

    cmake --build "$BLD" --parallel "$JOBS"
    cmake --install "$BLD"
    if [[ "$pkg" == "kcmutils" ]]; then
        fix_kcmutils_config
    fi
    touch "$STAMP"
    echo "Installed $pkg ($KF_TAG)"
done

echo "All extra KF6 ${KF_TAG} packages installed into $PREFIX"
