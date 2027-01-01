#!/usr/bin/env bash
# Cross-compile Poppler 26.12.0 (Qt6 frontend) for Android (arm64-v8a / x86_64).
# Installed into a per-ABI cache prefix shared by Okular (and future PDF apps).
set -Eeuo pipefail

PREFIX="${1:?Usage: build_poppler.sh <install-prefix> <craft-root> [work-dir]}"
CRAFT_ROOT="${2:?Usage: build_poppler.sh <install-prefix> <craft-root> [work-dir]}"
WORK="${3:-/tmp/kdenlive-poppler-build}"
POPPLER_VERSION="${POPPLER_VERSION:-26.12.0}"
POPPLER_URL="${POPPLER_URL:-https://invent.kde.org/mirrors/poppler/-/archive/poppler-${POPPLER_VERSION}/poppler-poppler-${POPPLER_VERSION}.tar.bz2}"
POPPLER_SHA256="${POPPLER_SHA256:-cb4003fc0a9f906b822f88bb6c750f175efd6bc9cfe0ac7d2360019c6f17f79a}"
API="${ANDROID_API:-28}"
_SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=abi.sh
source "$_SCRIPT_DIR/abi.sh"
JOBS="$(nproc 2>/dev/null || echo 4)"
STAMP="$PREFIX/.poppler-stamp-${POPPLER_VERSION}-${ABI}"

if [[ -f "$PREFIX/lib/libpoppler.so" && -f "$PREFIX/lib/libpoppler-qt6.so" && \
      -f "$PREFIX/lib/cmake/Poppler/PopplerConfig.cmake" && -f "$STAMP" ]]; then
    echo "Poppler ${POPPLER_VERSION} (${ABI}) already installed in $PREFIX"
    exit 0
fi

NDK="${ANDROID_NDK_ROOT:-${ANDROID_NDK:-}}"
[[ -n "$NDK" && -d "$NDK" ]] || { echo "ERROR: ANDROID_NDK_ROOT not set" >&2; exit 1; }
[[ -d "$CRAFT_ROOT/lib/cmake/Qt6" ]] || { echo "ERROR: Craft Qt6 prefix missing at $CRAFT_ROOT" >&2; exit 1; }

mkdir -p "$PREFIX" "$WORK"
TARBALL="$WORK/poppler-${POPPLER_VERSION}.tar.bz2"
if [[ ! -f "$TARBALL" ]] || ! printf '%s  %s\n' "$POPPLER_SHA256" "$TARBALL" | sha256sum -c --status; then
    echo "Downloading Poppler ${POPPLER_VERSION}..."
    curl -fsSL --retry 4 -o "$TARBALL.tmp" "$POPPLER_URL"
    printf '%s  %s\n' "$POPPLER_SHA256" "$TARBALL.tmp" | sha256sum -c --status || {
        echo "ERROR: SHA-256 mismatch for Poppler ${POPPLER_VERSION}" >&2
        rm -f "$TARBALL.tmp"
        exit 1
    }
    mv -f "$TARBALL.tmp" "$TARBALL"
fi

SRC="$WORK/poppler-src-${POPPLER_VERSION}"
BLD="$WORK/poppler-build-${ABI}"
rm -rf "$SRC" "$BLD"
mkdir -p "$WORK/poppler-extract"
rm -rf "$WORK/poppler-extract/poppler-poppler-${POPPLER_VERSION}"
tar -xf "$TARBALL" -C "$WORK/poppler-extract"
mv "$WORK/poppler-extract/poppler-poppler-${POPPLER_VERSION}" "$SRC"

# Apply Android cross-build fixes:
#  - Poppler upstream MR 2470 (Object(std::unique_ptr<Array>) out-of-line) for Clang.
#  - Strip VERSION/SOVERSION so Android APKs get plain libpoppler.so / libpoppler-qt6.so.
python3 - "$SRC" <<'PY'
from pathlib import Path
import sys

src = Path(sys.argv[1])

obj_h = src / "poppler/Object.h"
t = obj_h.read_text(encoding="utf-8")
old = "    explicit Object(std::unique_ptr<Array> arrayA) : type { objArray }, data { std::shared_ptr<Array>(std::move(arrayA)) } { }"
new = "    explicit Object(std::unique_ptr<Array> arrayA);"
if old in t:
    obj_h.write_text(t.replace(old, new, 1), encoding="utf-8")
    print("Poppler Object.h: deferred Array ctor out-of-line")
elif new not in t:
    raise SystemExit("ERROR: Poppler Object.h Array ctor anchor not found")

obj_cc = src / "poppler/Object.cc"
t = obj_cc.read_text(encoding="utf-8")
ctor = "Object::Object(std::unique_ptr<Array> arrayA) : type { objArray }, data { std::shared_ptr<Array>(std::move(arrayA)) } { }"
if ctor not in t:
    anchor = "static const char *objTypeNames[numObjTypes]"
    if anchor not in t:
        raise SystemExit("ERROR: Poppler Object.cc anchor not found")
    lines = t.splitlines(True)
    out = []
    inserted = False
    for ln in lines:
        out.append(ln)
        if not inserted and anchor in ln:
            out.append("\n")
            out.append(ctor + "\n")
            inserted = True
    obj_cc.write_text("".join(out), encoding="utf-8")
    print("Poppler Object.cc: added out-of-line Array ctor")

root_cmake = src / "CMakeLists.txt"
t = root_cmake.read_text(encoding="utf-8")
old_props = """set_target_properties(poppler PROPERTIES
                              VERSION ${POPPLER_SOVERSION_NUMBER}.0.0
                              SOVERSION ${POPPLER_SOVERSION_NUMBER})"""
if old_props in t:
    t = t.replace(old_props, "# Android: unversioned libpoppler.so", 1)
    root_cmake.write_text(t, encoding="utf-8")
    print("Poppler CMakeLists.txt: removed VERSION/SOVERSION from libpoppler")

qt_cmake = src / "qt6/src/CMakeLists.txt"
t = qt_cmake.read_text(encoding="utf-8")
old_qt = "set_target_properties(poppler-qt6 PROPERTIES VERSION 3.15.0 SOVERSION 3)"
if old_qt in t:
    t = t.replace(old_qt, "# Android: unversioned libpoppler-qt6.so", 1)
    qt_cmake.write_text(t, encoding="utf-8")
    print("Poppler qt6/src/CMakeLists.txt: removed VERSION/SOVERSION from libpoppler-qt6")
PY

# Detect optional dependencies present in the Craft prefix.
PO_CMAKE_ARGS=(
    -G Ninja
    -S "$SRC"
    -B "$BLD"
    -DCMAKE_TOOLCHAIN_FILE="$NDK/build/cmake/android.toolchain.cmake"
    -DANDROID_ABI="$ABI"
    -DANDROID_PLATFORM="android-${API}"
    -DANDROID_STL=c++_shared
    -DCMAKE_BUILD_TYPE=Release
    -DCMAKE_INSTALL_PREFIX="$PREFIX"
    -DCMAKE_INSTALL_LIBDIR=lib
    -DCMAKE_IGNORE_PATH="$NDK/toolchains/llvm/prebuilt/linux-x86_64/lib"
    -DCMAKE_PREFIX_PATH="$CRAFT_ROOT"
    -DCMAKE_FIND_ROOT_PATH_MODE_LIBRARY=BOTH
    -DCMAKE_FIND_ROOT_PATH_MODE_INCLUDE=BOTH
    -DCMAKE_FIND_ROOT_PATH_MODE_PACKAGE=BOTH
    -DCMAKE_SHARED_LINKER_FLAGS="-Wl,-z,max-page-size=16384"
    -DBUILD_SHARED_LIBS=ON
    -DFONT_CONFIGURATION=android
    -DENABLE_QT6=ON
    -DENABLE_QT5=OFF
    -DENABLE_CPP=OFF
    -DENABLE_GLIB=OFF
    -DENABLE_GOBJECT_INTROSPECTION=OFF
    -DENABLE_GTK_DOC=OFF
    -DENABLE_UTILS=OFF
    -DENABLE_BOOST=OFF
    -DENABLE_LIBCURL=OFF
    -DENABLE_NSS3=OFF
    -DENABLE_GPGME=OFF
    -DENABLE_LIBTIFF=OFF
    -DENABLE_BROTLI=OFF
    -DENABLE_LCMS=OFF
    -DENABLE_LIBOPENJPEG=OFF
    -DBUILD_GTK_TESTS=OFF
    -DBUILD_QT5_TESTS=OFF
    -DBUILD_QT6_TESTS=OFF
    -DBUILD_CPP_TESTS=OFF
    -DBUILD_MANUAL_TESTS=OFF
    -DRUN_GPERF_IF_PRESENT=OFF
)

if [[ -f "$CRAFT_ROOT/include/jpeglib.h" ]]; then
    PO_CMAKE_ARGS+=(-DENABLE_LIBJPEG=ON)
    echo "Poppler: libjpeg found in Craft prefix (DCT/JPEG decoding enabled)"
else
    PO_CMAKE_ARGS+=(-DENABLE_LIBJPEG=OFF)
    echo "WARNING: jpeglib.h not found in $CRAFT_ROOT/include; building Poppler without JPEG DCT decoding" >&2
fi

QT_CMAKE="$CRAFT_ROOT/bin/qt-cmake"
if [[ -x "$QT_CMAKE" ]]; then
    "$QT_CMAKE" "${PO_CMAKE_ARGS[@]}"
else
    cmake "${PO_CMAKE_ARGS[@]}"
fi

cmake --build "$BLD" --parallel "$JOBS"
cmake --install "$BLD"

# Some Poppler versions/CMake configs emit versioned shared objects even after stripping
# target properties; fail fast if unversioned libraries are missing.
if [[ ! -f "$PREFIX/lib/libpoppler.so" || ! -f "$PREFIX/lib/libpoppler-qt6.so" ]]; then
    echo "ERROR: Expected unversioned libpoppler.so and libpoppler-qt6.so in $PREFIX/lib" >&2
    ls -la "$PREFIX/lib" >&2 || true
    exit 1
fi

# Poppler 26.12 installs pkg-config files but no CMake package config yet; Okular's
# find_package(Poppler 25.03.0 COMPONENTS Qt6) expects Poppler::Qt6. Generate a small
# CMake config matching that interface.
mkdir -p "$PREFIX/lib/cmake/Poppler"
cat > "$PREFIX/lib/cmake/Poppler/PopplerConfig.cmake" <<EOF
# Generated for Android cross-build of Poppler ${POPPLER_VERSION}
if(NOT TARGET Poppler::Qt6)
    add_library(Poppler::Qt6 SHARED IMPORTED)
    set_target_properties(Poppler::Qt6 PROPERTIES
        IMPORTED_LOCATION "${PREFIX}/lib/libpoppler-qt6.so"
        INTERFACE_INCLUDE_DIRECTORIES "${PREFIX}/include/poppler/qt6"
        INTERFACE_LINK_LIBRARIES "Qt6::Core;Qt6::Gui"
    )
endif()
set(Poppler_VERSION "${POPPLER_VERSION}")
set(Poppler_Qt6_FOUND TRUE)
set(Poppler_FOUND TRUE)
EOF
cat > "$PREFIX/lib/cmake/Poppler/PopplerConfigVersion.cmake" <<EOF
set(PACKAGE_VERSION "${POPPLER_VERSION}")
if(PACKAGE_VERSION VERSION_LESS PACKAGE_FIND_VERSION)
    set(PACKAGE_VERSION_COMPATIBLE FALSE)
else()
    set(PACKAGE_VERSION_COMPATIBLE TRUE)
    if(PACKAGE_FIND_VERSION STREQUAL PACKAGE_VERSION)
        set(PACKAGE_VERSION_EXACT TRUE)
    endif()
endif()
EOF

chmod 755 "$PREFIX/lib/libpoppler.so" "$PREFIX/lib/libpoppler-qt6.so"
touch "$STAMP"
ls -lh "$PREFIX/lib/libpoppler.so" "$PREFIX/lib/libpoppler-qt6.so" "$PREFIX/include/poppler/qt6/poppler-qt6.h"
echo "Installed Poppler ${POPPLER_VERSION} Qt6 (${ABI}) into $PREFIX"
