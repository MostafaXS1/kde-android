#!/usr/bin/env bash
# Cross-compile SDL2 2.32.2 (arm64-v8a / x86_64, shared) for MLT's sdl2_audio consumer
# using Android's native AAudio/OpenSL ES audio backend (modeled on Krita Android).
set -Eeuo pipefail

PREFIX="${1:?Usage: build_sdl2_audio.sh <install-prefix> [work-dir]}"
WORK="${2:-/tmp/kdenlive-sdl2-build}"
SDL_VERSION="${SDL_VERSION:-2.32.2}"
SDL_URL="https://github.com/libsdl-org/SDL/releases/download/release-${SDL_VERSION}/SDL2-${SDL_VERSION}.tar.gz"
API="${ANDROID_API:-28}"
_SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=abi.sh
source "$_SCRIPT_DIR/abi.sh"
JOBS="$(nproc 2>/dev/null || echo 4)"

if [[ -f "$PREFIX/lib/libSDL2.so" && -f "$PREFIX/java/org/libsdl/app/SDLAudioManager.java" ]]; then
    echo "SDL2 ${SDL_VERSION} (${ABI}) already installed in $PREFIX"
    exit 0
fi

NDK="${ANDROID_NDK_ROOT:-${ANDROID_NDK:-}}"
[[ -n "$NDK" && -d "$NDK" ]] || { echo "ERROR: ANDROID_NDK_ROOT not set" >&2; exit 1; }

mkdir -p "$PREFIX" "$WORK"
TARBALL="$WORK/SDL2-${SDL_VERSION}.tar.gz"
if [[ ! -f "$TARBALL" ]]; then
    echo "Downloading SDL2 ${SDL_VERSION}..."
    curl -fL --retry 4 -o "$TARBALL" "$SDL_URL"
fi

SRC="$WORK/SDL2-${SDL_VERSION}"
BLD="$WORK/sdl2-build"
rm -rf "$SRC" "$BLD"
tar -xf "$TARBALL" -C "$WORK"

# Clear pending ClassNotFoundException in JNI_OnLoad when SDLActivity/Controller Java
# classes aren't bundled (we only use standalone SDLAudioManager, matching Krita).
python3 - "$SRC/src/core/android/SDL_android.c" <<'PY'
from pathlib import Path
import sys
p = Path(sys.argv[1])
t = p.read_text(encoding="utf-8")
old = """    jclass clazz = (*env)->FindClass(env, classname);
    if (!clazz || (*env)->RegisterNatives(env, clazz, methods, nb) < 0) {
        __android_log_print(ANDROID_LOG_ERROR, "SDL", "Failed to register methods of %s", classname);
        return;
    }"""
new = """    jclass clazz = (*env)->FindClass(env, classname);
    if (!clazz || (*env)->RegisterNatives(env, clazz, methods, nb) < 0) {
        (*env)->ExceptionClear(env);
        __android_log_print(ANDROID_LOG_WARN, "SDL", "Skipping optional JNI class %s", classname);
        return;
    }"""
if old not in t:
    raise SystemExit("ERROR: SDL_android.c register_methods anchor not found")
p.write_text(t.replace(old, new, 1), encoding="utf-8")
print("SDL_android.c: ExceptionClear patched for standalone SDLAudioManager")
PY

cmake -G Ninja -S "$SRC" -B "$BLD" \
    -DCMAKE_TOOLCHAIN_FILE="$NDK/build/cmake/android.toolchain.cmake" \
    -DANDROID_ABI="$ABI" \
    -DANDROID_PLATFORM="android-${API}" \
    -DANDROID_STL=c++_shared \
    -DCMAKE_BUILD_TYPE=Release \
    -DCMAKE_INSTALL_PREFIX="$PREFIX" \
    -DCMAKE_SHARED_LINKER_FLAGS="-Wl,-z,max-page-size=16384" \
    -DSDL_SHARED=ON \
    -DSDL_STATIC=OFF \
    -DSDL_TEST=OFF \
    -DSDL_AUDIO=ON

cmake --build "$BLD" --parallel "$JOBS"
cmake --install "$BLD"

mkdir -p "$PREFIX/java/org/libsdl/app"
cp -f "$SRC/android-project/app/src/main/java/org/libsdl/app/SDLAudioManager.java" \
      "$PREFIX/java/org/libsdl/app/SDLAudioManager.java"

ls -lh "$PREFIX/lib/libSDL2.so" "$PREFIX/java/org/libsdl/app/SDLAudioManager.java"
echo "Installed SDL2 ${SDL_VERSION} into $PREFIX"
