#!/usr/bin/env bash
# Cross-compile optional Okular document generator libraries for Android
# (arm64-v8a / x86_64), cached in a per-ABI prefix:
#   - Discount 3.0.2.0          (Markdown generator: libmarkdown.so)
#   - libzip 1.11.3             (EPUB backend dependency)
#   - ebook-tools 0.2.2         (EPUB generator: libepub.so)
#   - DjVuLibre 3.5.30          (DjVu generator: libdjvulibre.so)
#   - kdegraphics-mobipocket 3  (Mobipocket generator: libQMobipocket6.so)
#   - URW base-14 OTF fonts     (Poppler base-14 font fallback for Okular assets)
set -Eeuo pipefail

PREFIX="${1:?Usage: build_doc_deps.sh <install-prefix> <craft-root> <ecm-dir> [work-dir]}"
CRAFT_ROOT="${2:?Usage: build_doc_deps.sh <install-prefix> <craft-root> <ecm-dir> [work-dir]}"
ECM_DIR="${3:?Usage: build_doc_deps.sh <install-prefix> <craft-root> <ecm-dir> [work-dir]}"
WORK="${4:-/tmp/kdenlive-doc-deps-build}"
API="${ANDROID_API:-28}"
_SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=abi.sh
source "$_SCRIPT_DIR/abi.sh"
JOBS="$(nproc 2>/dev/null || echo 4)"
STAMP="$PREFIX/.doc-deps-stamp-${ABI}"

if [[ -f "$PREFIX/lib/libmarkdown.so" && -f "$PREFIX/lib/libepub.so" && \
      -f "$PREFIX/lib/libdjvulibre.so" && -f "$PREFIX/lib/libQMobipocket6.so" && \
      -f "$PREFIX/share/fonts/NimbusSans-Regular.otf" && -f "$STAMP" ]]; then
    echo "Okular document generator deps (${ABI}) already installed in $PREFIX"
    exit 0
fi

NDK="${ANDROID_NDK_ROOT:-${ANDROID_NDK:-}}"
[[ -n "$NDK" && -d "$NDK" ]] || { echo "ERROR: ANDROID_NDK_ROOT not set" >&2; exit 1; }
[[ -d "$CRAFT_ROOT/lib/cmake/Qt6" ]] || { echo "ERROR: Craft Qt6 prefix missing at $CRAFT_ROOT" >&2; exit 1; }

mkdir -p "$PREFIX" "$WORK" "$PREFIX/.stamps"
QT_CMAKE="$CRAFT_ROOT/bin/qt-cmake"
[[ -x "$QT_CMAKE" ]] || QT_CMAKE="cmake"
HOST_NDK_LIB="$NDK/toolchains/llvm/prebuilt/linux-x86_64/lib"

CMAKE_COMMON=(
    -G Ninja
    -DCMAKE_TOOLCHAIN_FILE="$NDK/build/cmake/android.toolchain.cmake"
    -DANDROID_ABI="$ABI"
    -DANDROID_PLATFORM="android-${API}"
    -DANDROID_STL=c++_shared
    -DCMAKE_BUILD_TYPE=Release
    -DCMAKE_INSTALL_PREFIX="$PREFIX"
    -DCMAKE_INSTALL_LIBDIR=lib
    -DCMAKE_IGNORE_PATH="$HOST_NDK_LIB"
    -DCMAKE_PREFIX_PATH="$PREFIX;$CRAFT_ROOT"
    -DCMAKE_FIND_ROOT_PATH_MODE_LIBRARY=BOTH
    -DCMAKE_FIND_ROOT_PATH_MODE_INCLUDE=BOTH
    -DCMAKE_FIND_ROOT_PATH_MODE_PACKAGE=BOTH
    -DCMAKE_POSITION_INDEPENDENT_CODE=ON
    -DCMAKE_SHARED_LINKER_FLAGS="-Wl,-z,max-page-size=16384"
    -DCMAKE_POLICY_VERSION_MINIMUM=3.5
)

fetch_tarball() {
    local url="$1" sha="$2" out="$3"
    if [[ ! -f "$out" ]] || ! printf '%s  %s\n' "$sha" "$out" | sha256sum -c --status; then
        echo "Downloading $(basename "$out")..."
        curl -fsSL --retry 4 -o "$out.tmp" "$url"
        printf '%s  %s\n' "$sha" "$out.tmp" | sha256sum -c --status || {
            echo "ERROR: SHA-256 mismatch for $out" >&2
            rm -f "$out.tmp"
            exit 1
        }
        mv -f "$out.tmp" "$out"
    fi
}

# ------------------------------------------------------------------
# 1. Discount 3.0.2.0 (Markdown generator)
# ------------------------------------------------------------------
if [[ ! -f "$PREFIX/.stamps/discount-ok" || ! -f "$PREFIX/lib/libmarkdown.so" ]]; then
    echo "=== Building Discount 3.0.2.0 (${ABI}) ==="
    TARBALL="$WORK/discount-3.0.2.0.tar.gz"
    fetch_tarball \
        "https://github.com/Orc/discount/archive/refs/tags/v3.0.2.0.tar.gz" \
        "99f6db36d3fff6c99acd21d4c6096176d4ac8785eab319d0faf77ad995b8b7c5" \
        "$TARBALL"
    SRC="$WORK/discount-3.0.2.0"
    BLD="$WORK/discount-build-${ABI}"
    rm -rf "$SRC" "$BLD"
    tar -xf "$TARBALL" -C "$WORK"
    python3 - "$SRC" <<'PY'
from pathlib import Path
import re, sys

src = Path(sys.argv[1])

# Generate blocktags.h-equivalent C file from mktags.c on the host (avoids running
# the cross-compiled mktags binary at build time).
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
    cmake "${CMAKE_COMMON[@]}" \
        -S "$SRC/cmake" -B "$BLD" \
        -DBUILD_SHARED_LIBS=ON \
        -DDISCOUNT_ONLY_LIBRARY=ON \
        -DCMAKE_C_FLAGS="-Wno-error=implicit-function-declaration -Wno-error=int-conversion -Wno-error=incompatible-function-pointer-types"
    cmake --build "$BLD" --parallel "$JOBS"
    cmake --install "$BLD"
    [[ -f "$PREFIX/lib/libmarkdown.so" ]] || { echo "ERROR: libmarkdown.so missing" >&2; exit 1; }
    [[ -f "$PREFIX/lib/pkgconfig/libmarkdown.pc" ]] || { echo "ERROR: libmarkdown.pc missing" >&2; exit 1; }
    touch "$PREFIX/.stamps/discount-ok"
fi

# ------------------------------------------------------------------
# 2. libzip 1.11.3 (EPUB backend dependency)
# ------------------------------------------------------------------
if [[ ! -f "$PREFIX/.stamps/libzip-ok" || ! -f "$PREFIX/lib/libzip.so" ]]; then
    echo "=== Building libzip 1.11.3 (${ABI}) ==="
    TARBALL="$WORK/libzip-1.11.3.tar.gz"
    fetch_tarball \
        "https://github.com/nih-at/libzip/releases/download/v1.11.3/libzip-1.11.3.tar.gz" \
        "76653f135dde3036036c500e11861648ffbf9e1fc5b233ff473c60897d9db0ea" \
        "$TARBALL"
    SRC="$WORK/libzip-1.11.3"
    BLD="$WORK/libzip-build-${ABI}"
    rm -rf "$SRC" "$BLD"
    tar -xf "$TARBALL" -C "$WORK"
    cmake "${CMAKE_COMMON[@]}" \
        -S "$SRC" -B "$BLD" \
        -DBUILD_SHARED_LIBS=ON \
        -DSHARED_LIB_VERSIONNING=OFF \
        -DENABLE_COMMONCRYPTO=OFF \
        -DENABLE_GNUTLS=OFF \
        -DENABLE_MBEDTLS=OFF \
        -DENABLE_OPENSSL=OFF \
        -DENABLE_WINDOWS_CRYPTO=OFF \
        -DENABLE_BZIP2=OFF \
        -DENABLE_LZMA=OFF \
        -DENABLE_ZSTD=OFF \
        -DBUILD_TOOLS=OFF \
        -DBUILD_REGRESS=OFF \
        -DBUILD_OSSFUZZ=OFF \
        -DBUILD_EXAMPLES=OFF \
        -DBUILD_DOC=OFF
    cmake --build "$BLD" --parallel "$JOBS"
    cmake --install "$BLD"
    [[ -f "$PREFIX/lib/libzip.so" ]] || { echo "ERROR: libzip.so missing" >&2; ls -la "$PREFIX/lib" >&2 || true; exit 1; }
    [[ -f "$PREFIX/include/zip.h" ]] || { echo "ERROR: zip.h missing" >&2; exit 1; }
    touch "$PREFIX/.stamps/libzip-ok"
fi

# ------------------------------------------------------------------
# 3. ebook-tools 0.2.2 (EPUB generator)
# ------------------------------------------------------------------
if [[ ! -f "$PREFIX/.stamps/ebook-tools-ok" || ! -f "$PREFIX/lib/libepub.so" ]]; then
    echo "=== Building ebook-tools 0.2.2 (${ABI}) ==="
    TARBALL="$WORK/ebook-tools-0.2.2.tar.gz"
    fetch_tarball \
        "https://downloads.sourceforge.net/ebook-tools/ebook-tools-0.2.2.tar.gz" \
        "cbc35996e911144fa62925366ad6a6212d6af2588f1e39075954973bbee627ae" \
        "$TARBALL"
    SRC="$WORK/ebook-tools-0.2.2"
    BLD="$WORK/ebook-tools-build-${ABI}"
    rm -rf "$SRC" "$BLD"
    tar -xf "$TARBALL" -C "$WORK"
    python3 - "$SRC" <<'PY'
from pathlib import Path
import sys

src = Path(sys.argv[1])

top = src / "src/CMakeLists.txt"
t = top.read_text(encoding="utf-8")
if "add_subdirectory (tools)" in t:
    top.write_text(t.replace("add_subdirectory (tools)", "# Android: skip CLI tools\nif(NOT ANDROID)\n  add_subdirectory (tools)\nendif()", 1), encoding="utf-8")

lib = src / "src/libepub/CMakeLists.txt"
t = lib.read_text(encoding="utf-8")
old = "set_target_properties (epub PROPERTIES VERSION 0.2.1 SOVERSION 0)"
new = "# Android: unversioned libepub.so\n"
if old in t:
    t = t.replace(old, new, 1)
elif new not in t:
    raise SystemExit("ERROR: ebook-tools target properties anchor not found")
t = t.replace(
    "install ( TARGETS epub RUNTIME DESTINATION bin LIBRARY DESTINATION lib${LIB_SUFFIX} ARCHIVE DESTINATION lib${LIB_SUFFIX} )",
    "install ( TARGETS epub RUNTIME DESTINATION bin LIBRARY DESTINATION lib ARCHIVE DESTINATION lib )",
)
t = t.replace(
    "install ( FILES epub.h epub_shared.h epub_version.h DESTINATION include )",
    "install ( FILES epub.h epub_shared.h DESTINATION include )",
)
lib.write_text(t, encoding="utf-8")
PY

    XML2_LIB=""
    for cand in "$CRAFT_ROOT/lib/libxml2.so" "$CRAFT_ROOT/lib/libxml2_${ANDROID_ABI}.so"; do
        if [[ -f "$cand" ]]; then XML2_LIB="$cand"; break; fi
    done
    XML2_INC=""
    for cand in "$CRAFT_ROOT/include/libxml2" "$CRAFT_ROOT/include"; do
        if [[ -f "$cand/libxml/parser.h" ]]; then XML2_INC="$cand"; break; fi
    done
    [[ -n "$XML2_LIB" && -n "$XML2_INC" ]] || {
        echo "ERROR: Craft libxml2 not found in $CRAFT_ROOT (lib=$XML2_LIB inc=$XML2_INC)" >&2
        ls "$CRAFT_ROOT/lib"/libxml2* "$CRAFT_ROOT/include" >&2 || true
        exit 1
    }
    cmake "${CMAKE_COMMON[@]}" \
        -S "$SRC" -B "$BLD" \
        -DLIBZIP_INCLUDE_DIR="$PREFIX/include" \
        -DLIBZIP_LIBRARY="$PREFIX/lib/libzip.so" \
        -DLIBXML2_INCLUDE_DIR="$XML2_INC" \
        -DLIBXML2_LIBRARY="$XML2_LIB" \
        -DLIBXML2_LIBRARIES="$XML2_LIB" \
        -DCMAKE_C_FLAGS="-Wno-error=implicit-function-declaration -Wno-error=int-conversion -Wno-error=incompatible-function-pointer-types"
    cmake --build "$BLD" --parallel "$JOBS"
    cmake --install "$BLD"
    [[ -f "$PREFIX/lib/libepub.so" ]] || { echo "ERROR: libepub.so missing" >&2; ls -la "$PREFIX/lib" >&2 || true; exit 1; }
    [[ -f "$PREFIX/include/epub.h" ]] || { echo "ERROR: epub.h missing" >&2; exit 1; }
    touch "$PREFIX/.stamps/ebook-tools-ok"
fi

# ------------------------------------------------------------------
# 4. DjVuLibre 3.5.30 (DjVu generator)
# ------------------------------------------------------------------
if [[ ! -f "$PREFIX/.stamps/djvu-ok" || ! -f "$PREFIX/lib/libdjvulibre.so" ]]; then
    echo "=== Building DjVuLibre 3.5.30 (${ABI}) ==="
    TARBALL="$WORK/djvulibre-3.5.30.tar.gz"
    fetch_tarball \
        "https://downloads.sourceforge.net/djvu/djvulibre-3.5.30.tar.gz" \
        "ee5e457d4cfebe566f94b99e5e3d3cc7f5c79ddb741c2ac2ba2e456f00329644" \
        "$TARBALL"
    SRC="$WORK/djvulibre-3.5.30"
    BLD="$WORK/djvulibre-build-${ABI}"
    rm -rf "$SRC" "$BLD"
    tar -xf "$TARBALL" -C "$WORK" 2>/dev/null || tar -xf "$TARBALL" -C "$WORK"
    patch -p1 -d "$SRC" < "$_SCRIPT_DIR/patches/djvulibre-3.5.30-cmake.patch"
    python3 - "$SRC/CMakeLists.txt" <<'PY'
from pathlib import Path
import sys
p = Path(sys.argv[1])
t = p.read_text(encoding="utf-8")
old = "    add_definitions(-DHAVE_PTHREAD=1 -DUNIX=1 -DHAVE_STDINCLUDES=1 -DHAS_WCHAR=1)"
new = "    add_definitions(-DHAVE_PTHREAD=1 -DUNIX=1 -DHAVE_STDINCLUDES=1 -DHAS_WCHAR=1 -DHAVE_MBSTATE_T=1)"
if old in t and "-DHAVE_MBSTATE_T=1" not in t:
    p.write_text(t.replace(old, new, 1), encoding="utf-8")
    print("DjVuLibre CMakeLists.txt: enabled HAVE_MBSTATE_T for Android bionic")
elif "-DHAVE_MBSTATE_T=1" not in t:
    raise SystemExit("ERROR: DjVuLibre HAVE_PTHREAD anchor not found")
PY
    cmake "${CMAKE_COMMON[@]}" \
        -S "$SRC" -B "$BLD"
    cmake --build "$BLD" --parallel "$JOBS"
    cmake --install "$BLD"
    if [[ ! -f "$PREFIX/lib/pkgconfig/ddjvuapi.pc" ]]; then
        mkdir -p "$PREFIX/lib/pkgconfig"
        cat > "$PREFIX/lib/pkgconfig/ddjvuapi.pc" <<EOF
prefix=$PREFIX
exec_prefix=\${prefix}
libdir=\${prefix}/lib
includedir=\${prefix}/include

Name: ddjvuapi
Description: DjVu Decoding API
Version: 3.5.30
Libs: -L\${libdir} -ldjvulibre
Cflags: -I\${includedir}
EOF
    fi
    [[ -f "$PREFIX/lib/libdjvulibre.so" ]] || { echo "ERROR: libdjvulibre.so missing" >&2; ls -la "$PREFIX/lib" >&2 || true; exit 1; }
    [[ -f "$PREFIX/include/libdjvu/ddjvuapi.h" ]] || { echo "ERROR: include/libdjvu/ddjvuapi.h missing" >&2; exit 1; }
    touch "$PREFIX/.stamps/djvu-ok"
fi

# ------------------------------------------------------------------
# 5. kdegraphics-mobipocket 3.x (Mobipocket generator)
# ------------------------------------------------------------------
if [[ ! -f "$PREFIX/.stamps/mobipocket-ok" || ! -f "$PREFIX/lib/libQMobipocket6.so" ]]; then
    echo "=== Building kdegraphics-mobipocket (${ABI}) ==="
    SRC="$WORK/kdegraphics-mobipocket-src"
    BLD="$WORK/kdegraphics-mobipocket-build-${ABI}"
    rm -rf "$SRC" "$BLD"
    git clone --depth=1 https://invent.kde.org/graphics/kdegraphics-mobipocket.git "$SRC"
    python3 - "$SRC" <<'PY'
from pathlib import Path
import sys

src = Path(sys.argv[1])

top = src / "CMakeLists.txt"
t = top.read_text(encoding="utf-8")
if "add_subdirectory(tools)" in t:
    t = t.replace("add_subdirectory(tools)", "# Android: skip CLI tools\nif(NOT ANDROID)\n  add_subdirectory(tools)\nendif()", 1)
top.write_text(t, encoding="utf-8")

lib = src / "lib/CMakeLists.txt"
t = lib.read_text(encoding="utf-8")
old = """set_target_properties(qmobipocket PROPERTIES
    VERSION ${QMOBIPOCKET_VERSION}
    SOVERSION ${QMOBIPOCKET_SOVERSION}
    LIBRARY_OUTPUT_NAME QMobipocket6
    EXPORT_NAME QMobipocket6
    )"""
new = """# Android: unversioned libQMobipocket6.so
set_target_properties(qmobipocket PROPERTIES
    LIBRARY_OUTPUT_NAME QMobipocket6
    EXPORT_NAME QMobipocket6
    )"""
if old in t:
    t = t.replace(old, new, 1)
elif "VERSION ${QMOBIPOCKET_VERSION}" in t:
    t = t.replace("    VERSION ${QMOBIPOCKET_VERSION}\n", "").replace("    SOVERSION ${QMOBIPOCKET_SOVERSION}\n", "")
t = t.replace("""if(${ECM_VERSION} VERSION_GREATER_EQUAL 6.30)
include(ECMInstalledLibraryCheck)""", """if(FALSE)
include(ECMInstalledLibraryCheck)""")
t = t.replace("""ecm_installed_library_check_version_preprocessor_macros(qmobipocket)
endif()""", """ecm_installed_library_check_version_preprocessor_macros(qmobipocket)
endif()""")
lib.write_text(t, encoding="utf-8")
PY
    "$QT_CMAKE" "${CMAKE_COMMON[@]}" \
        -S "$SRC" -B "$BLD" \
        -DECM_DIR="$ECM_DIR" \
        -DBUILD_SHARED_LIBS=ON \
        -DBUILD_TESTING=OFF \
        -DBUILD_QCH=OFF \
        -DQT_HOST_PATH="${QT_HOST_PATH:-/opt/nativetooling}"
    cmake --build "$BLD" --parallel "$JOBS"
    cmake --install "$BLD"
    [[ -f "$PREFIX/lib/libQMobipocket6.so" ]] || { echo "ERROR: libQMobipocket6.so missing" >&2; ls -la "$PREFIX/lib" >&2 || true; exit 1; }
    [[ -f "$PREFIX/lib/cmake/QMobipocket6/QMobipocket6Config.cmake" ]] || {
        echo "ERROR: QMobipocket6Config.cmake missing" >&2
        find "$PREFIX" -name '*QMobipocket*' >&2 || true
        exit 1
    }
    touch "$PREFIX/.stamps/mobipocket-ok"
fi

# ------------------------------------------------------------------
# 6. URW base-35 OTF fonts (Poppler base-14 fallback fonts for Android)
# ------------------------------------------------------------------
if [[ ! -f "$PREFIX/.stamps/urw-fonts-ok" || ! -f "$PREFIX/share/fonts/NimbusSans-Regular.otf" ]]; then
    echo "=== Installing URW base-14 OTF fonts (${ABI}-independent data) ==="
    TARBALL="$WORK/urw-base35-fonts-20200910.tar.gz"
    fetch_tarball \
        "https://github.com/ArtifexSoftware/urw-base35-fonts/archive/refs/tags/20200910.tar.gz" \
        "e0d9b7f11885fdfdc4987f06b2aa0565ad2a4af52b22e5ebf79e1a98abd0ae2f" \
        "$TARBALL"
    SRC="$WORK/urw-base35-fonts-20200910"
    rm -rf "$SRC" "$PREFIX/share/fonts"
    tar -xf "$TARBALL" -C "$WORK"
    mkdir -p "$PREFIX/share/fonts"
    for f in \
        NimbusMonoPS-Regular.otf NimbusMonoPS-Bold.otf \
        NimbusMonoPS-BoldItalic.otf NimbusMonoPS-Italic.otf \
        NimbusSans-Regular.otf NimbusSans-Bold.otf \
        NimbusSans-BoldItalic.otf NimbusSans-Italic.otf \
        StandardSymbolsPS.otf D050000L.otf \
        NimbusRoman-Bold.otf NimbusRoman-BoldItalic.otf \
        NimbusRoman-Italic.otf NimbusRoman-Regular.otf; do
        cp -f "$SRC/fonts/$f" "$PREFIX/share/fonts/"
    done
    cp -f "$SRC/fonts/LICENSE" "$SRC/fonts/COPYING" "$PREFIX/share/fonts/" 2>/dev/null || true
    touch "$PREFIX/.stamps/urw-fonts-ok"
fi

touch "$STAMP"
echo "Installed Okular document generator deps (${ABI}) into $PREFIX:"
ls -lh "$PREFIX/lib/libmarkdown.so" "$PREFIX/lib/libzip.so" "$PREFIX/lib/libepub.so" \
       "$PREFIX/lib/libdjvulibre.so" "$PREFIX/lib/libQMobipocket6.so"
ls -1 "$PREFIX/share/fonts"/*.otf | wc -l
