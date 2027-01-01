#!/usr/bin/env bash
# Cross-compile Discount 3.0.2.0 (Markdown rendering library: libmarkdown.so) for Android.
# Used by LabPlot for Markdown notes/labels (shared logic with build_doc_deps.sh).
set -Eeuo pipefail

PREFIX="${1:?Usage: build_discount.sh <install-prefix> [work-dir]}"
WORK="${2:-/tmp/kdenlive-discount-build}"
VERSION="3.0.2.0"
URL="https://github.com/Orc/discount/archive/refs/tags/v${VERSION}.tar.gz"
SHA256="99f6db36d3fff6c99acd21d4c6096176d4ac8785eab319d0faf77ad995b8b7c5"
STAMP="$PREFIX/.stamp-discount-${VERSION}"
API="${ANDROID_API:-28}"
_SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=abi.sh
source "$_SCRIPT_DIR/abi.sh"
JOBS="$(nproc 2>/dev/null || echo 4)"

if [[ -f "$STAMP" && -f "$PREFIX/lib/libmarkdown.so" && -f "$PREFIX/include/mkdio.h" \
      && -f "$PREFIX/lib/pkgconfig/libmarkdown.pc" ]]; then
    echo "Discount ${VERSION} already installed in $PREFIX"
    exit 0
fi

NDK="${ANDROID_NDK_ROOT:-${ANDROID_NDK:-}}"
[[ -n "$NDK" && -d "$NDK" ]] || { echo "ERROR: ANDROID_NDK_ROOT not set" >&2; exit 1; }

mkdir -p "$PREFIX" "$WORK"
TARBALL="$WORK/discount-${VERSION}.tar.gz"
if [[ ! -f "$TARBALL" ]] || ! printf '%s  %s\n' "$SHA256" "$TARBALL" | sha256sum -c - >/dev/null 2>&1; then
    rm -f "$TARBALL"
    curl -fSL --retry 3 --retry-delay 5 "$URL" -o "$TARBALL"
fi
printf '%s  %s\n' "$SHA256" "$TARBALL" | sha256sum -c -

SRC="$WORK/discount-${VERSION}"
BLD="$WORK/discount-build-${ABI}"
rm -rf "$SRC" "$BLD"
tar -xf "$TARBALL" -C "$WORK"
python3 - "$SRC" <<'PY'
from pathlib import Path
import re, sys

src = Path(sys.argv[1])

# Generate host blocktags file (avoids running cross-compiled mktags at build time).
mktags = (src / "mktags.c").read_text(encoding="utf-8")
body = mktags[mktags.index("int\nmain(void)") :]
tags = []
for kind, name in re.findall(r'\b(KW|SC)\("([^"]+)"\)', body):
    tags.append((name, len(name), 1 if kind == "SC" else 0))
tags.sort(key=lambda t: (t[1], t[0].lower()))
lines = ["static struct kw blocktags[] = {\n"]
for name, size, sc in tags:
    lines.append(f'   {{ "{name}", {size}, {sc} }},\n')
lines.append("};\n\n")
lines.append(f"#define NR_blocktags {len(tags)}\n")
(src / "blocktags").write_text("".join(lines), encoding="utf-8")

cm = src / "cmake/CMakeLists.txt"
t = cm.read_text(encoding="utf-8")
old = '''add_executable(mktags
    "${_ROOT}/mktags.c")

set(BLOCKTAGS_FILE "${CMAKE_CURRENT_BINARY_DIR}/blocktags")
add_custom_command(OUTPUT "${BLOCKTAGS_FILE}"
    COMMAND mktags > ${BLOCKTAGS_FILE}
    WORKING_DIRECTORY "${_ROOT}")

target_include_directories(mktags
    PRIVATE
        $<BUILD_INTERFACE:${CMAKE_CURRENT_BINARY_DIR}>
)'''
new = '''set(BLOCKTAGS_FILE "${_ROOT}/blocktags")'''
if old in t:
    t = t.replace(old, new, 1)
    cm.write_text(t, encoding="utf-8")
    print("discount cmake/CMakeLists.txt: use host-generated blocktags")
elif new not in t:
    raise SystemExit("ERROR: discount CMakeLists mktags block not found")

cfg = src / "cmake/config.h.in"
ct = cfg.read_text(encoding="utf-8")
if "MAX_RECURSION" not in ct:
    ct = ct.rstrip() + "\n\n#define MAX_RECURSION 200\n"
    cfg.write_text(ct, encoding="utf-8")
    print("discount cmake/config.h.in: added MAX_RECURSION 200")
PY

cmake -G Ninja -S "$SRC/cmake" -B "$BLD" \
    -DCMAKE_TOOLCHAIN_FILE="$NDK/build/cmake/android.toolchain.cmake" \
    -DANDROID_ABI="$ABI" \
    -DANDROID_PLATFORM="android-${API}" \
    -DANDROID_STL=c++_shared \
    -DCMAKE_BUILD_TYPE=Release \
    -DCMAKE_INSTALL_PREFIX="$PREFIX" \
    -DCMAKE_IGNORE_PATH="$NDK/toolchains/llvm/prebuilt/linux-x86_64/lib" \
    -DCMAKE_POLICY_VERSION_MINIMUM=3.5 \
    -DCMAKE_POSITION_INDEPENDENT_CODE=ON \
    -DBUILD_SHARED_LIBS=ON \
    -DDISCOUNT_ONLY_LIBRARY=ON \
    -DCMAKE_C_FLAGS="-Wno-error=implicit-function-declaration -Wno-error=int-conversion -Wno-error=incompatible-function-pointer-types"
cmake --build "$BLD" --parallel "$JOBS"
cmake --install "$BLD"

for f in "$PREFIX/lib/libmarkdown.so" "$PREFIX/include/mkdio.h" "$PREFIX/lib/pkgconfig/libmarkdown.pc"; do
    [[ -f "$f" ]] || { echo "ERROR: Discount output missing: $f" >&2; exit 1; }
done

touch "$STAMP"
echo "Installed Discount ${VERSION} (${ABI}) into $PREFIX"
