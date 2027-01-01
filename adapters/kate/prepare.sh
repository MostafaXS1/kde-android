#!/usr/bin/env bash
# Adapter hook for KDE Kate on Android.
# Called by qt-common/build-qt-app.sh:
#   prepare.sh <app> <title> <source-dir> <mode>
# Stages Android package source, applies Kate patches, fetches pinned Termux PRoot
# runtime binaries for the target ABI, and compiles the Termux bridge shim.
set -Eeuo pipefail

APP="${1:-kate}"
TITLE="${2:-Kate}"
SRC="${3:-source/kate}"
MODE="${4:-release}"
ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../.." && pwd)"
ADAPTER="$ROOT/adapters/$APP"
COMMON="$ROOT/qt-common"

if [[ "$SRC" = /* ]]; then
    SRC_ABS="$SRC"
else
    SRC_ABS="$ROOT/$SRC"
fi

# shellcheck source=../../qt-common/abi.sh
source "$COMMON/abi.sh"
API="${ANDROID_API:-28}"
NDK="${ANDROID_NDK_ROOT:-${ANDROID_NDK:-}}"

echo "Preparing $TITLE ($APP, mode=$MODE, abi=$ABI) from $SRC_ABS"

# 1. Stage shared Plasma/Breeze Android header and C++ bridge sources
cp -f "$COMMON/plasma_android.h" "$SRC_ABS/apps/lib/plasma_android.h"
rm -rf "$SRC_ABS/apps/lib/android"
mkdir -p "$SRC_ABS/apps/lib/android"
cp -f "$ADAPTER/android/cpp/kate_android_bridge.h" "$SRC_ABS/apps/lib/android/"
cp -f "$ADAPTER/android/cpp/kate_android_bridge.cpp" "$SRC_ABS/apps/lib/android/"
cp -f "$ADAPTER/android/cpp/kate_linux_setup_dialog.h" "$SRC_ABS/apps/lib/android/"
cp -f "$ADAPTER/android/cpp/kate_linux_setup_dialog.cpp" "$SRC_ABS/apps/lib/android/"

# 2. Stage Android Gradle/Manifest/res/Java package source
rm -rf "$SRC_ABS/android-kate"
mkdir -p "$SRC_ABS/android-kate"
cp -a "$ADAPTER/android/." "$SRC_ABS/android-kate/"
rm -rf "$SRC_ABS/android-kate/cpp"

# 3. Apply idempotent Kate Android patches
python3 "$ADAPTER/patch_kate.py" "$SRC_ABS"

# 4. Fetch and extract pinned Termux PRoot runtime for the target ABI
LIBS_DIR="$SRC_ABS/android-kate/libs/$ABI"
mkdir -p "$LIBS_DIR"
PROOT_CACHE="${PROOT_CACHE:-/tmp/kate-proot-runtime-$ABI}"
mkdir -p "$PROOT_CACHE"

if [[ "$IS_ARM64" == "1" ]]; then
    TMUX_ARCH="aarch64"
    SHA_PROOT="5436ecca1fa271ec1dfb8e48dd5df9bd2a6eba4e29c7f5066a07bddc7906beb3"
    SHA_TALLOC="9e1a28ccd53d96cf3f45ee51275f006f642cada4ee551dc38a1a96d4978d753d"
    SHA_SHMEM="0da3a24d558b93c92bcf8d611e0826a99ff96e396b148e6cdf33b47c47c57ff6"
    SHA_XZ="a072317e6bfcd3924c4d308c74913fc09662cbdc3c4772fe8aaf2e6b67cfc354"
    SHA_LZMA="941f2d822b81dd649ff921d14c024f7823ae55d9ddb085292634a9eb430b0de7"
else
    TMUX_ARCH="x86_64"
    SHA_PROOT="0a50677953d87827cd24dc7c049496dc5fdd823656096cac74630b2a7ca32f93"
    SHA_TALLOC="55769ac31bb6ff4ac4ef3df9e12d4d78a48ac788047d3b45581bdcf577c93fff"
    SHA_SHMEM="ffa9e4c87467b158b148d0ff92dda796aa038276c2075af3269cdcdb06f25797"
    SHA_XZ="959100d064193cf80e9590bf93e60b9647c33eb96575a8ffc9098cdba15fdd3c"
    SHA_LZMA="20dc2c751cea414312fb1e06c9835e0c31f7ad7a57643745d78fe133878c49f7"
fi

fetch_deb() {
    local name="$1" url="$2" sha="$3"
    local deb="$PROOT_CACHE/${name}_${TMUX_ARCH}.deb"
    if [[ ! -f "$deb" ]] || ! printf '%s  %s\n' "$sha" "$deb" | sha256sum -c --status; then
        echo "Downloading Termux $name ($TMUX_ARCH) for PRoot runtime..."
        curl -fsSL --retry 4 -o "$deb.tmp" "$url" || {
            echo "ERROR: Could not download Termux $name from $url" >&2
            exit 1
        }
        printf '%s  %s\n' "$sha" "$deb.tmp" | sha256sum -c --status || {
            echo "ERROR: SHA-256 mismatch for Termux $name ($TMUX_ARCH)" >&2
            rm -f "$deb.tmp"
            exit 1
        }
        mv -f "$deb.tmp" "$deb"
    fi
}

TERMUX_POOL="https://packages.termux.dev/apt/termux-main/pool/main"
fetch_deb proot "$TERMUX_POOL/p/proot/proot_5.1.107.107_${TMUX_ARCH}.deb" "$SHA_PROOT"
fetch_deb libtalloc "$TERMUX_POOL/libt/libtalloc/libtalloc_2.6.0_${TMUX_ARCH}.deb" "$SHA_TALLOC"
fetch_deb libandroid-shmem "$TERMUX_POOL/liba/libandroid-shmem/libandroid-shmem_0.7_${TMUX_ARCH}.deb" "$SHA_SHMEM"
fetch_deb xz-utils "$TERMUX_POOL/x/xz-utils/xz-utils_5.8.5_${TMUX_ARCH}.deb" "$SHA_XZ"
fetch_deb liblzma "$TERMUX_POOL/libl/liblzma/liblzma_5.8.5_${TMUX_ARCH}.deb" "$SHA_LZMA"

PROOT_EXTRACT="$PROOT_CACHE/extract-$ABI"
mkdir -p "$PROOT_EXTRACT"
extract_deb() {
    local name="$1"
    local out="$PROOT_EXTRACT/$name"
    if [[ ! -d "$out/data" ]]; then
        rm -rf "$out"
        mkdir -p "$out"
        if command -v dpkg-deb >/dev/null 2>&1; then
            dpkg-deb -x "$PROOT_CACHE/${name}_${TMUX_ARCH}.deb" "$out"
        else
            (cd "$out" && ar x "$PROOT_CACHE/${name}_${TMUX_ARCH}.deb" data.tar.xz && tar -xJf data.tar.xz)
        fi
    fi
}
for pkg in proot libtalloc libandroid-shmem xz-utils liblzma; do
    extract_deb "$pkg"
done

TALLOC_SO="$(find -L "$PROOT_EXTRACT/libtalloc/data/data/com.termux/files/usr/lib" -maxdepth 1 -type f -name 'libtalloc.so.2*' | head -n 1 || true)"
LZMA_SO="$(find -L "$PROOT_EXTRACT/liblzma/data/data/com.termux/files/usr/lib" -maxdepth 1 -type f -name 'liblzma.so.5*' | head -n 1 || true)"
[[ -n "$TALLOC_SO" && -f "$TALLOC_SO" ]] || { echo "ERROR: libtalloc.so.2* not found in Termux deb" >&2; exit 1; }
[[ -n "$LZMA_SO" && -f "$LZMA_SO" ]] || { echo "ERROR: liblzma.so.5* not found in Termux deb" >&2; exit 1; }

cp -f "$PROOT_EXTRACT/proot/data/data/com.termux/files/usr/bin/proot" "$LIBS_DIR/libproot.so"
cp -f "$PROOT_EXTRACT/proot/data/data/com.termux/files/usr/libexec/proot/loader" "$LIBS_DIR/libproot_loader.so"
cp -f "$TALLOC_SO" "$LIBS_DIR/libproot_talloc.so"
cp -f "$PROOT_EXTRACT/libandroid-shmem/data/data/com.termux/files/usr/lib/libandroid-shmem.so" "$LIBS_DIR/libproot_shmem.so"
cp -f "$PROOT_EXTRACT/xz-utils/data/data/com.termux/files/usr/bin/xz" "$LIBS_DIR/libxz.so"
cp -f "$LZMA_SO" "$LIBS_DIR/libproot_lzma.so"
chmod 755 "$LIBS_DIR/libproot.so" "$LIBS_DIR/libproot_loader.so" "$LIBS_DIR/libproot_talloc.so" \
          "$LIBS_DIR/libproot_shmem.so" "$LIBS_DIR/libxz.so" "$LIBS_DIR/libproot_lzma.so"

# 5. Compile Termux process bridge shim for target ABI
if [[ -n "$NDK" && -d "$NDK" ]]; then
    NDK_CC="$(find "$NDK/toolchains/llvm/prebuilt" -path "*/bin/${NDK_TARGET_TRIPLE}${API}-clang" -type f 2>/dev/null | head -n 1 || true)"
    if [[ -z "$NDK_CC" ]]; then
        # Fallback: use generic clang with explicit target triple
        NDK_CC="$(find "$NDK/toolchains/llvm/prebuilt" -path '*/bin/clang' -type f 2>/dev/null | head -n 1 || true)"
    fi
    [[ -n "$NDK_CC" && -x "$NDK_CC" ]] || { echo "ERROR: NDK clang not found for $ABI" >&2; exit 1; }
    echo "Compiling kate_termux_shim.c with $NDK_CC -> $LIBS_DIR/libkate_termux_exec.so"
    "$NDK_CC" --target="${NDK_TARGET_TRIPLE}${API}" -O2 -Wall -Wextra -fPIE -pie \
        -o "$LIBS_DIR/libkate_termux_exec.so" "$ADAPTER/android/cpp/kate_termux_shim.c"
    chmod 755 "$LIBS_DIR/libkate_termux_exec.so"
else
    echo "ERROR: ANDROID_NDK_ROOT not set; cannot compile Termux bridge shim" >&2
    exit 1
fi

ls -lh "$LIBS_DIR"
echo "Prepared Kate Android package at $SRC_ABS/android-kate (abi=$ABI)"
