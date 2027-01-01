#!/usr/bin/env bash
# Cross-compile OpenAL Soft 1.25.2 (arm64-v8a / x86_64, shared libopenal.so)
# using Android's native OpenSL ES audio backend.
set -Eeuo pipefail

PREFIX="${1:?Usage: build_openal.sh <install-prefix> [work-dir]}"
WORK="${2:-/tmp/kdenlive-openal-build}"
OPENAL_VERSION="${OPENAL_VERSION:-1.25.2}"
OPENAL_URL="${OPENAL_URL:-https://github.com/kcat/openal-soft/archive/refs/tags/${OPENAL_VERSION}.tar.gz}"
OPENAL_SHA256="${OPENAL_SHA256:-fb27e5839aa11f0e5b9d33756965291fad5d6909ab928ea1f796f4a1a6877894}"
API="${ANDROID_API:-28}"
_SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=abi.sh
source "$_SCRIPT_DIR/abi.sh"
JOBS="$(nproc 2>/dev/null || echo 4)"
STAMP="$PREFIX/.openal-stamp-${OPENAL_VERSION}-${ABI}"

if [[ -f "$PREFIX/lib/libopenal.so" && -f "$PREFIX/include/AL/al.h" && -f "$STAMP" ]]; then
    echo "OpenAL Soft ${OPENAL_VERSION} (${ABI}) already installed in $PREFIX"
    exit 0
fi

NDK="${ANDROID_NDK_ROOT:-${ANDROID_NDK:-}}"
[[ -n "$NDK" && -d "$NDK" ]] || { echo "ERROR: ANDROID_NDK_ROOT not set" >&2; exit 1; }

mkdir -p "$PREFIX" "$WORK"
TARBALL="$WORK/openal-soft-${OPENAL_VERSION}.tar.gz"
if [[ ! -f "$TARBALL" ]] || ! printf '%s  %s\n' "$OPENAL_SHA256" "$TARBALL" | sha256sum -c --status; then
    echo "Downloading OpenAL Soft ${OPENAL_VERSION}..."
    curl -fsSL --retry 4 -o "$TARBALL.tmp" "$OPENAL_URL"
    printf '%s  %s\n' "$OPENAL_SHA256" "$TARBALL.tmp" | sha256sum -c --status || {
        echo "ERROR: SHA-256 mismatch for OpenAL Soft ${OPENAL_VERSION}" >&2
        rm -f "$TARBALL.tmp"
        exit 1
    }
    mv -f "$TARBALL.tmp" "$TARBALL"
fi

SRC="$WORK/openal-soft-${OPENAL_VERSION}"
BLD="$WORK/openal-build-${ABI}"
rm -rf "$SRC" "$BLD"
tar -xf "$TARBALL" -C "$WORK"

# Android APKs cannot load versioned SONAMEs (libopenal.so.1 / libopenal.so.1.25.2).
# Drop VERSION/SOVERSION so the shared library is plain libopenal.so with SONAME libopenal.so.
python3 - "$SRC/CMakeLists.txt" <<'PY'
from pathlib import Path
import re
import sys

p = Path(sys.argv[1])
t = p.read_text(encoding="utf-8")
pat = re.compile(
    r"(OUTPUT_NAME \$\{LIBNAME\}\s*\n)")
if not re.search(r"^\s*VERSION \$\{OpenAL_VERSION\}\s*$", t, re.M) or not re.search(r"^\s*SOVERSION \$\{OpenAL_VERSION_MAJOR\}\s*$", t, re.M):
    raise SystemExit("ERROR: OpenAL Soft CMakeLists VERSION/SOVERSION anchor not found")
t = pat.sub(r"\1", t, count=1)
t = re.sub(r"^\s*VERSION \$\{OpenAL_VERSION\}\s*\n", "", t, count=1, flags=re.M)
t = re.sub(r"^\s*SOVERSION \$\{OpenAL_VERSION_MAJOR\}\s*\n", "", t, count=1, flags=re.M)
if re.search(r"^\s*VERSION \$\{OpenAL_VERSION\}\s*$", t, re.M) or re.search(r"^\s*SOVERSION \$\{OpenAL_VERSION_MAJOR\}\s*$", t, re.M):
    raise SystemExit("ERROR: Failed to strip OpenAL Soft VERSION/SOVERSION properties")
old_dep = "add_dependencies(${IMPL_TARGET} ${HRTF_DATA_TARGETS})"
new_dep = "if(HRTF_DATA_TARGETS)\n    add_dependencies(${IMPL_TARGET} ${HRTF_DATA_TARGETS})\nendif()"
if old_dep not in t:
    raise SystemExit("ERROR: OpenAL Soft CMakeLists HRTF_DATA_TARGETS anchor not found")
t = t.replace(old_dep, new_dep, 1)
p.write_text(t, encoding="utf-8")
print("OpenAL Soft CMakeLists.txt: removed VERSION/SOVERSION + guarded empty HRTF_DATA_TARGETS")
PY

cmake -G Ninja -S "$SRC" -B "$BLD" \
    -DCMAKE_TOOLCHAIN_FILE="$NDK/build/cmake/android.toolchain.cmake" \
    -DANDROID_ABI="$ABI" \
    -DANDROID_PLATFORM="android-${API}" \
    -DANDROID_STL=c++_shared \
    -DCMAKE_BUILD_TYPE=Release \
    -DCMAKE_INSTALL_PREFIX="$PREFIX" \
    -DCMAKE_INSTALL_LIBDIR=lib \
    -DCMAKE_POSITION_INDEPENDENT_CODE=ON \
    -DCMAKE_SHARED_LINKER_FLAGS="-Wl,-z,max-page-size=16384" \
    -DBUILD_SHARED_LIBS=ON \
    -DALSOFT_DLOPEN=OFF \
    -DALSOFT_ENABLE_MODULES=OFF \
    -DALSOFT_BACKEND_OPENSL=ON \
    -DALSOFT_REQUIRE_OPENSL=ON \
    -DALSOFT_BACKEND_OBOE=OFF \
    -DALSOFT_REQUIRE_OBOE=OFF \
    -DALSOFT_BACKEND_PIPEWIRE=OFF \
    -DALSOFT_BACKEND_PULSEAUDIO=OFF \
    -DALSOFT_BACKEND_ALSA=OFF \
    -DALSOFT_BACKEND_OSS=OFF \
    -DALSOFT_BACKEND_SOLARIS=OFF \
    -DALSOFT_BACKEND_SNDIO=OFF \
    -DALSOFT_BACKEND_JACK=OFF \
    -DALSOFT_BACKEND_COREAUDIO=OFF \
    -DALSOFT_BACKEND_PORTAUDIO=OFF \
    -DALSOFT_BACKEND_SDL2=OFF \
    -DALSOFT_BACKEND_SDL3=OFF \
    -DALSOFT_BACKEND_WAVE=OFF \
    -DALSOFT_UTILS=OFF \
    -DALSOFT_NO_CONFIG_UTIL=ON \
    -DALSOFT_EXAMPLES=OFF \
    -DALSOFT_TESTS=OFF \
    -DALSOFT_INSTALL_CONFIG=OFF \
    -DALSOFT_INSTALL_HRTF_DATA=OFF \
    -DALSOFT_INSTALL_AMBDEC_PRESETS=OFF \
    -DALSOFT_INSTALL_EXAMPLES=OFF \
    -DALSOFT_INSTALL_UTILS=OFF \
    -DALSOFT_EMBED_HRTF_DATA=OFF \
    -DALSOFT_UPDATE_BUILD_VERSION=OFF

cmake --build "$BLD" --parallel "$JOBS"
cmake --install "$BLD"

if [[ ! -f "$PREFIX/lib/libopenal.so" ]]; then
    echo "ERROR: Expected unversioned $PREFIX/lib/libopenal.so not produced" >&2
    ls -la "$PREFIX/lib" >&2 || true
    exit 1
fi
chmod 755 "$PREFIX/lib/libopenal.so"
touch "$STAMP"
ls -lh "$PREFIX/lib/libopenal.so" "$PREFIX/include/AL/al.h"
echo "Installed OpenAL Soft ${OPENAL_VERSION} (${ABI}, OpenSL ES) into $PREFIX"
