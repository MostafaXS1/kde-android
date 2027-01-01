#!/usr/bin/env bash
# Build and cache the shared Calligra Plan 4.0.1 core for one Android ABI.
#
# Produces a reusable per-ABI prefix containing:
#   - KDiagram / KChart6 + KGantt6 3.0.1 (required by Plan)
#   - Calligra Plan libs, part plugin, scheduler/filter plugins, XMLGUI .rc QRC,
#     templates/icons/reports data and consolidated headers for thin wrappers
#
# Usage: build_calligraplan_core.sh <prefix> <craft-root> <ecm-dir> <work-dir>
set -Eeuo pipefail

PREFIX="${1:?Usage: build_calligraplan_core.sh <prefix> <craft-root> <ecm-dir> <work-dir>}"
CRAFT_ROOT="${2:?}"
ECM_DIR="${3:?}"
WORK="${4:?}"
_SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=abi.sh
source "$_SCRIPT_DIR/abi.sh"

JOBS="${JOBS:-$(nproc 2>/dev/null || echo 4)}"
NDK="${ANDROID_NDK_ROOT:-${ANDROID_NDK:-}}"
API="${ANDROID_API:-28}"
QT_HOST_PATH="${QT_HOST_PATH:-/opt/nativetooling}"
KF6_HOST_TOOLING="${KF6_HOST_TOOLING:-/opt/nativetooling6}"
KF6_EXTRA_PREFIX="${KF6_EXTRA_PREFIX:-$(dirname "$PREFIX")/kf6-extra-${ABI_SLUG}}"
ANDROID_HOME="${ANDROID_HOME:-/opt/android-sdk}"

[[ -n "$NDK" && -d "$NDK" ]] || { echo "ERROR: ANDROID_NDK_ROOT not set" >&2; exit 1; }

if [[ -f "$PREFIX/.calligraplan-core-ok" ]]; then
    echo "Shared Calligra Plan core ($ABI) already cached at $PREFIX"
    exit 0
fi

echo "=== Building shared Calligra Plan core ($ABI) into $PREFIX ==="
df -h / /tmp 2>/dev/null || true
rm -rf "$PREFIX" "$WORK"
mkdir -p "$PREFIX/lib" "$PREFIX/include" "$PREFIX/share" "$PREFIX/lib/plugins" "$WORK"
cleanup() {
    rm -rf "$WORK"
}
trap cleanup EXIT

QT_CMAKE="$CRAFT_ROOT/bin/qt-cmake"
[[ -x "$QT_CMAKE" ]] || QT_CMAKE="cmake"

KCFG_ARGS=()
KCFG_TARGETS="$(find "$KF6_HOST_TOOLING" "$QT_HOST_PATH" "$CRAFT_ROOT" -maxdepth 6 -name 'KF6ConfigCompilerTargets.cmake' 2>/dev/null | head -n 1 || true)"
[[ -n "$KCFG_TARGETS" ]] && KCFG_ARGS+=(-D"KCONFIGCOMPILER_PATH=$KCFG_TARGETS")
KPKG_TARGETS="$(find "$KF6_HOST_TOOLING" "$QT_HOST_PATH" "$KF6_EXTRA_PREFIX" "$CRAFT_ROOT" -maxdepth 6 -name 'KF6PackageToolsTargets.cmake' 2>/dev/null | head -n 1 || true)"
[[ -n "$KPKG_TARGETS" ]] && KCFG_ARGS+=(-D"KPACKAGE_TARGETSFILE=$KPKG_TARGETS")

COMMON_CMAKE_ARGS=(
    -G Ninja
    -DCMAKE_TOOLCHAIN_FILE="$NDK/build/cmake/android.toolchain.cmake"
    -DANDROID_ABI="$ANDROID_ABI"
    -DANDROID_PLATFORM="android-${API}"
    -DANDROID_STL=c++_shared
    -DANDROID_SDK_ROOT="$ANDROID_HOME"
    -DCMAKE_BUILD_TYPE=Release
    -DCMAKE_INSTALL_PREFIX="$PREFIX"
    -DCMAKE_IGNORE_PATH="$NDK/toolchains/llvm/prebuilt/linux-x86_64/lib"
    -DCMAKE_PREFIX_PATH="$PREFIX;$KF6_EXTRA_PREFIX;$CRAFT_ROOT"
    -DCMAKE_FIND_ROOT_PATH_MODE_LIBRARY=BOTH
    -DCMAKE_FIND_ROOT_PATH_MODE_INCLUDE=BOTH
    -DCMAKE_FIND_ROOT_PATH_MODE_PACKAGE=BOTH
    -DECM_DIR="$ECM_DIR"
    -DQT_HOST_PATH="$QT_HOST_PATH"
    -DKF6_HOST_TOOLING="$KF6_HOST_TOOLING"
    -DCMAKE_POSITION_INDEPENDENT_CODE=ON
    -DBUILD_TESTING=OFF
    -DCMAKE_SHARED_LINKER_FLAGS="-Wl,-z,max-page-size=16384"
    -DKDE_INSTALL_LIBDIR=lib
    -DKDE_INSTALL_BINDIR=bin
    -DKDE_INSTALL_INCLUDEDIR=include
    -DKDE_INSTALL_DATADIR=share
    -DKDE_INSTALL_ICONDIR=share/icons
    -DKDE_INSTALL_FULL_ICONDIR="$PREFIX/share/icons"
    -DKDE_INSTALL_PLUGINDIR=lib/plugins
    -DKDE_INSTALL_KXMLGUIDIR=share/kxmlgui5
    -DKDE_INSTALL_KCFGDIR=share/config.kcfg
    -DKDE_INSTALL_CONFDIR=etc/xdg
    -DKDE_INSTALL_APPDIR=share/applications
    -DKDE_INSTALL_METAINFODIR=share/metainfo
    -DKDE_INSTALL_MIMEDIR=share/mime
    -DKDE_INSTALL_QMLDIR=qml
    -DKDE_INSTALL_CMAKEPACKAGEDIR=lib/cmake
    -DKDE_INSTALL_LOCALEDIR=share/locale
)
COMMON_CMAKE_ARGS+=("${KCFG_ARGS[@]}")

export PKG_CONFIG_LIBDIR="$CRAFT_ROOT/lib/pkgconfig:$KF6_EXTRA_PREFIX/lib/pkgconfig:$PREFIX/lib/pkgconfig"
export PKG_CONFIG_PATH="$PKG_CONFIG_LIBDIR"

# Repair KF6KCMUtils 6.33.0 cross-compile tooling include in restored cache.
if [[ -f "$KF6_EXTRA_PREFIX/lib/cmake/KF6KCMUtils/KF6KCMUtilsConfig.cmake" ]]; then
    python3 - "$KF6_EXTRA_PREFIX/lib/cmake/KF6KCMUtils/KF6KCMUtilsConfig.cmake" <<'PY'
from pathlib import Path
import re, sys
p = Path(sys.argv[1])
t = p.read_text(encoding="utf-8")
if "# ANDROID_FIX_KCMUTILS_TOOLING" not in t:
    pat = re.compile(
        r'find_file\(KCMUTILS_TARGETSFILE\s+KF6KCMUtils/KF6KCMUtilsToolingTargets\.cmake.*?NO_CMAKE_FIND_ROOT_PATH\)\s*\n\s*include\("\$\{KCMUTILS_TARGETSFILE\}"\)',
        re.S,
    )
    new = '''# ANDROID_FIX_KCMUTILS_TOOLING
    find_file(KCMUTILS_TARGETSFILE KF6KCMUtilsToolingTargets.cmake
        PATHS ${KF6_HOST_TOOLING} ${CMAKE_CURRENT_LIST_DIR}
        NO_DEFAULT_PATH
        NO_CMAKE_FIND_ROOT_PATH)
    if(KCMUTILS_TARGETSFILE)
        include("${KCMUTILS_TARGETSFILE}")
    endif()'''
    t2, n = pat.subn(new, t, count=1)
    if n == 1:
        p.write_text(t2, encoding="utf-8")
        print(f"patched {p}")
    else:
        print(f"WARNING: KF6KCMUtils config anchor not found in {p}", file=sys.stderr)
PY
fi

append_strip_versions_cmake() {
    local cmake_file="$1"
    python3 - "$cmake_file" <<'PY'
from pathlib import Path
import sys
p = Path(sys.argv[1])
text = p.read_text(encoding="utf-8")
marker = "# CALLIGRAPLAN_ANDROID_STRIP_VERSIONS_EXTERNAL"
if marker in text:
    raise SystemExit(0)
block = """

# CALLIGRAPLAN_ANDROID_STRIP_VERSIONS_EXTERNAL
function(calligraplan_android_strip_versions_ext _dir)
    get_property(_targets DIRECTORY "${_dir}" PROPERTY BUILDSYSTEM_TARGETS)
    foreach(_t IN LISTS _targets)
        get_target_property(_type "${_t}" TYPE)
        if(_type MATCHES "SHARED_LIBRARY|MODULE_LIBRARY")
            set_property(TARGET "${_t}" PROPERTY VERSION)
            set_property(TARGET "${_t}" PROPERTY SOVERSION)
        endif()
    endforeach()
    get_property(_subdirs DIRECTORY "${_dir}" PROPERTY SUBDIRECTORIES)
    foreach(_sub IN LISTS _subdirs)
        calligraplan_android_strip_versions_ext("${_sub}")
    endforeach()
endfunction()
cmake_language(DEFER CALL calligraplan_android_strip_versions_ext "${CMAKE_SOURCE_DIR}")
"""
p.write_text(text + block, encoding="utf-8")
PY
}

sanitize_external_cmake() {
    local cmake_file="$1"
    python3 - "$cmake_file" <<'PY'
from pathlib import Path
import sys
p = Path(sys.argv[1])
s = p.read_text(encoding="utf-8")
marker = "# ANDROID_SKIP_EXTERNAL_TOOLING"
if marker not in s:
    lines = []
    for ln in s.splitlines(True):
        st = ln.strip()
        if (st.startswith("ecm_install_po_files_as_qm(")
                or st.startswith("kde_clang_format(")
                or st.startswith("kde_configure_git_pre_commit_hook(")):
            lines.append("# ANDROID_SKIP_EXTERNAL_TOOLING " + ln)
        else:
            lines.append(ln)
    p.write_text("".join(lines), encoding="utf-8")
PY
}

# ------------------------------------------------------------------
# 1. Clone Calligra Plan 4.0.1 source
# ------------------------------------------------------------------
SRC="$WORK/calligraplan-src"
echo "=== Cloning Calligra Plan 4.0.1 ==="
git clone --depth=1 https://invent.kde.org/office/calligraplan.git "$SRC"
python3 "$_SCRIPT_DIR/patch_calligraplan_core.py" "$SRC"

# ------------------------------------------------------------------
# 2. Build host rng2cpp (needed to generate ODF writer headers)
# ------------------------------------------------------------------
echo "=== Building host plan rng2cpp ==="
RNG_SRC="$WORK/rng2cpp-host-src"
RNG_BLD="$WORK/rng2cpp-host-build"
mkdir -p "$RNG_SRC" "$RNG_BLD"
cat > "$RNG_SRC/CMakeLists.txt" <<'EOF'
cmake_minimum_required(VERSION 3.16)
project(rng2cpp_host LANGUAGES CXX)
set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
find_package(Qt6 REQUIRED COMPONENTS Core Xml)
add_executable(rng2cpp rng2cpp.cpp)
target_link_libraries(rng2cpp PRIVATE Qt6::Core Qt6::Xml)
EOF
cp -f "$SRC/devtools/rng2cpp/rng2cpp.cpp" "$RNG_SRC/rng2cpp.cpp"

HOST_RNG2CPP=""
host_build_rng() {
    local prefix_arg="$1"
    rm -rf "$RNG_BLD"
    env -u CC -u CXX -u CFLAGS -u CXXFLAGS -u PKG_CONFIG_LIBDIR -u PKG_CONFIG_PATH \
        cmake -G Ninja -S "$RNG_SRC" -B "$RNG_BLD" \
        -DCMAKE_BUILD_TYPE=Release \
        -DCMAKE_PREFIX_PATH="$prefix_arg" || return 1
    cmake --build "$RNG_BLD" --parallel "$JOBS" || return 1
    [[ -x "$RNG_BLD/rng2cpp" ]] || return 1
    HOST_RNG2CPP="$RNG_BLD/rng2cpp"
    return 0
}
if find "$QT_HOST_PATH" -maxdepth 7 -name 'Qt6XmlConfig.cmake' 2>/dev/null | grep -q .; then
    host_build_rng "$QT_HOST_PATH;$KF6_HOST_TOOLING" || true
fi
if [[ -z "$HOST_RNG2CPP" ]] && find "/usr" -maxdepth 7 -name 'Qt6XmlConfig.cmake' 2>/dev/null | grep -q .; then
    host_build_rng "/usr" || true
fi
if [[ -z "$HOST_RNG2CPP" ]] && command -v apt-get >/dev/null 2>&1; then
    echo "Host Qt6Xml not found; installing qt6-base-dev for host rng2cpp fallback..."
    apt-get update -qq || true
    DEBIAN_FRONTEND=noninteractive apt-get install -y -qq --no-install-recommends qt6-base-dev || true
    host_build_rng "/usr" || true
fi
if [[ -z "$HOST_RNG2CPP" || ! -x "$HOST_RNG2CPP" ]]; then
    echo "ERROR: Could not build host rng2cpp (Qt6 Core+Xml host tooling not found)" >&2
    exit 1
fi
echo "Host rng2cpp: $HOST_RNG2CPP"

# ------------------------------------------------------------------
# 3. KDiagram / KChart6 + KGantt6 3.0.1 (required by Plan)
# ------------------------------------------------------------------
echo "=== Building KDiagram (KChart6 + KGantt6) ($ABI) ==="
KDGM_SRC="$WORK/kdiagram-src"
KDGM_BLD="$WORK/kdiagram-build"
git clone --depth=1 https://invent.kde.org/graphics/kdiagram.git "$KDGM_SRC"
append_strip_versions_cmake "$KDGM_SRC/CMakeLists.txt"
sanitize_external_cmake "$KDGM_SRC/CMakeLists.txt"
"$QT_CMAKE" "${COMMON_CMAKE_ARGS[@]}" \
    -DBUILD_QCH=OFF \
    -DCMAKE_DISABLE_FIND_PACKAGE_KF6DocTools=ON \
    -S "$KDGM_SRC" -B "$KDGM_BLD"
cmake --build "$KDGM_BLD" --parallel "$JOBS"
cmake --install "$KDGM_BLD"

# ------------------------------------------------------------------
# 4. Calligra Plan 4.0.1 core / part / plugins / templates / icons
# ------------------------------------------------------------------
echo "=== Configuring Calligra Plan 4.0.1 ($ABI) ==="
PLAN_BLD="$WORK/calligraplan-build"
"$QT_CMAKE" "${COMMON_CMAKE_ARGS[@]}" \
    -DPACKAGERS_BUILD=OFF \
    -DCALLIGRAPLAN_ANDROID_RNG2CPP_HOST="$HOST_RNG2CPP" \
    -DCMAKE_DISABLE_FIND_PACKAGE_KF6DocTools=ON \
    -DCMAKE_DISABLE_FIND_PACKAGE_Qca-qt6=ON \
    -DCMAKE_DISABLE_FIND_PACKAGE_KF6Wallet=ON \
    -DCMAKE_DISABLE_FIND_PACKAGE_KF6CalendarCore=ON \
    -DCMAKE_DISABLE_FIND_PACKAGE_KF6Holidays=ON \
    -DCMAKE_DISABLE_FIND_PACKAGE_PlasmaActivities=ON \
    -DCMAKE_DISABLE_FIND_PACKAGE_Java=ON \
    -DCMAKE_DISABLE_FIND_PACKAGE_KF6AkonadiContact=ON \
    -DCMAKE_DISABLE_FIND_PACKAGE_KF6Contacts=ON \
    -DCMAKE_DISABLE_FIND_PACKAGE_KF6NewStuff=ON \
    -DCMAKE_DISABLE_FIND_PACKAGE_SharedMimeInfo=ON \
    -DCMAKE_DISABLE_FIND_PACKAGE_KReport=ON \
    -DCMAKE_DISABLE_FIND_PACKAGE_KPropertyWidgets=ON \
    -DCMAKE_DISABLE_FIND_PACKAGE_Qt6DBus=ON \
    -S "$SRC" -B "$PLAN_BLD"

echo "=== Building Calligra Plan 4.0.1 ($ABI) ==="
cmake --build "$PLAN_BLD" --parallel "$JOBS"
echo "=== Installing Calligra Plan 4.0.1 ($ABI) ==="
cmake --install "$PLAN_BLD"

# ------------------------------------------------------------------
# 5. Consolidate headers for thin per-app Android launcher wrappers
# ------------------------------------------------------------------
echo "=== Consolidating Calligra Plan headers for Android wrappers ==="
HDR_DST="$PREFIX/include/android"
mkdir -p "$HDR_DST"
while IFS= read -r -d '' h; do
    rel="${h#"$SRC/src/"}"
    mkdir -p "$HDR_DST/$(dirname "$rel")"
    cp -f "$h" "$HDR_DST/$rel"
done < <(find "$SRC/src" -type f \( -name '*.h' -o -name '*.hpp' \) -print0)
while IFS= read -r -d '' h; do
    rel="${h#"$PLAN_BLD/src/"}"
    mkdir -p "$HDR_DST/$(dirname "$rel")"
    cp -f "$h" "$HDR_DST/$rel"
done < <(find "$PLAN_BLD/src" -path '*/CMakeFiles' -prune -o -type f -name '*.h' -print0)

echo "=== Shared Calligra Plan core summary ($ABI) ==="
du -sh "$PREFIX" || true
find "$PREFIX/lib" -maxdepth 1 -type f -name '*.so*' -printf '%f\n' | sort | head -80 || true
echo "Plugins:"
find "$PREFIX" -type f -name '*.so' -path '*/plugins/*' -printf '%P\n' | sort | head -120 || true
date -u +%FT%TZ > "$PREFIX/.calligraplan-core-ok"
echo "SUCCESS: Shared Calligra Plan core ($ABI) cached at $PREFIX"
