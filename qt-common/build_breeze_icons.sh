#!/usr/bin/env bash
# Host-build KDE Breeze Icons v6.33.0 into a single deduplicated, pure dark-mode
# binary .rcc bundle (zero duplicate light-mode #232629 paths colliding with #fcfcfc).
set -Eeuo pipefail

PREFIX="${1:?Usage: build_breeze_icons.sh <install-prefix> <ecm-dir> [work-dir]}"
ECM_DIR="${2:?}"
WORK="${3:-/tmp/kdenlive-breeze-build}"
KF_TAG="${KF_TAG:-v6.33.0}"
JOBS="$(nproc 2>/dev/null || echo 4)"
STAMP="$PREFIX/.breeze-dark-v2"

if [[ -f "$STAMP" && -f "$PREFIX/breeze-icons-dark.rcc" ]]; then
    echo "Breeze dark icons (.rcc v2, deduplicated) already installed in $PREFIX"
    exit 0
fi

mkdir -p "$PREFIX" "$WORK"
SRC="$WORK/breeze-icons-src"
BLD="$WORK/breeze-icons-build"
rm -rf "$SRC" "$BLD"
git clone --depth=1 --branch "$KF_TAG" https://invent.kde.org/frameworks/breeze-icons.git "$SRC"

QT_HOST_PATH="${QT_HOST_PATH:-/opt/nativetooling}"
KF6_HOST_TOOLING="${KF6_HOST_TOOLING:-/opt/nativetooling6}"

cmake -G Ninja -S "$SRC" -B "$BLD" \
    -DCMAKE_BUILD_TYPE=Release \
    -DCMAKE_INSTALL_PREFIX="$WORK/breeze-install" \
    -DCMAKE_PREFIX_PATH="$QT_HOST_PATH;$KF6_HOST_TOOLING" \
    -DECM_DIR="$ECM_DIR" \
    -DBINARY_ICONS_RESOURCE=ON \
    -DSKIP_INSTALL_ICONS=ON \
    -DWITH_ICONS_LIBRARY=OFF \
    -DWITH_ICON_GENERATION=OFF \
    -DBUILD_TESTING=OFF

cmake --build "$BLD" --parallel "$JOBS"

RCC_BIN="$(find "$QT_HOST_PATH" -name rcc -type f -executable 2>/dev/null | head -n 1 || command -v rcc)"
test -n "$RCC_BIN" || { echo "ERROR: Qt rcc tool not found" >&2; exit 1; }

# Generate upstream symbolic dark overrides, then build ONE clean merged directory
# (avoiding upstream's breeze-icons.qrc.dark.dummy which duplicates light + dark paths!).
mkdir -p "$BLD/breeze/icons" "$BLD/breeze/icons-dark" "$BLD/icons" "$BLD/dark-merged"
"$BLD/bin/generate-symbolic-dark" "$SRC/icons" "$BLD/breeze/icons" "$BLD/breeze/icons-dark"

cp -a "$SRC/icons/." "$BLD/dark-merged/"
cp -a "$BLD/breeze/icons-dark/." "$BLD/dark-merged/"

# Build proper Breeze Dark index.theme
if [[ -f "$SRC/icons/breeze-dark.theme.in" && -f "$SRC/icons/commonthemeinfo.theme.in" ]]; then
    cat "$SRC/icons/breeze-dark.theme.in" "$SRC/icons/commonthemeinfo.theme.in" > "$BLD/dark-merged/index.theme"
fi

# Recolor any remaining dark-charcoal .ColorScheme-Text declarations in merged SVGs to crisp Breeze Dark white.
python3 - "$BLD/dark-merged" <<'PY'
from pathlib import Path
import re, sys

root = Path(sys.argv[1])
rule_re = re.compile(r"(\.ColorScheme-Text\s*\{[^}]*?color\s*:\s*)(?:#232629|#31363b|#232627|#1b1e20|#2a2e32)(?=[\s;}])", re.I)
bg_re = re.compile(r"(\.ColorScheme-Background\s*\{[^}]*?color\s*:\s*)(?:#eff0f1|#fcfcfc|#ffffff)(?=[\s;}])", re.I)
patched = 0
total = 0
for svg in root.rglob("*.svg"):
    if svg.is_symlink():
        continue
    total += 1
    try:
        txt = svg.read_text(encoding="utf-8")
    except Exception:
        continue
    new = rule_re.sub(r"\1#fcfcfc", txt)
    new = bg_re.sub(r"\1#2a2e32", new)
    if new != txt:
        svg.write_text(new, encoding="utf-8")
        patched += 1
print(f"Breeze dark SVG pass: scanned={total} recolored={patched}")
PY

# Generate single-directory .qrc (zero duplicate resource paths!) and compile binary .rcc
"$BLD/bin/qrcAlias" -o "$BLD/icons/breeze-icons-dark.qrc" "$BLD/dark-merged"
"$RCC_BIN" --binary -o "$PREFIX/breeze-icons-dark.rcc" "$BLD/icons/breeze-icons-dark.qrc"

# Keep a copy of index.theme sanity check and assert ZERO duplicate entries + white key icons
python3 - "$PREFIX/breeze-icons-dark.rcc" <<'PY'
import struct, sys
from collections import Counter

data = open(sys.argv[1], "rb").read()
magic, ver, tree_off, data_off, names_off, _ = struct.unpack(">4sIIIII", data[:24])
assert magic == b"qres", f"Invalid RCC magic: {magic}"
node_sz = 22 if ver >= 2 else 14

def read_name(off):
    p = names_off + off
    ln = struct.unpack(">H", data[p:p+2])[0]
    return data[p+6:p+6+ln*2].decode("utf-16-be", errors="replace")

def read_node(idx):
    p = tree_off + idx * node_sz
    name_off, flags = struct.unpack(">IH", data[p:p+6])
    if flags & 0x02:
        cnt, first = struct.unpack(">II", data[p+6:p+14])
        return ("dir", read_name(name_off), cnt, first)
    terr, lang, doff = struct.unpack(">HHI", data[p+6:p+14])
    return ("file", read_name(name_off), flags, doff)

files = []
def walk(idx, path=""):
    n = read_node(idx)
    nm = "" if idx == 0 else n[1]
    cur = path + "/" + nm if nm else path
    if n[0] == "dir":
        for c in range(n[3], n[3]+n[2]):
            walk(c, cur)
    else:
        files.append((cur, n[2], n[3]))

walk(0)
cnt = Counter(p for p, _, _ in files)
dups = [k for k, v in cnt.items() if v > 1]
print(f"Verified breeze-icons-dark.rcc: entries={len(files)} unique={len(cnt)} dups={len(dups)}")
assert not dups, f"Found {len(dups)} duplicate icon paths, e.g. {dups[:5]}"
for want in ("/actions/22/document-new.svg", "/actions/22/document-open.svg",
             "/actions/22/document-save.svg", "/actions/22/edit-paste.svg",
             "/actions/22/media-playback-start.svg", "/actions/22/edit-cut.svg"):
    hits = [(p, fl, off) for (p, fl, off) in files if p == want]
    assert len(hits) == 1, f"Expected 1 entry for {want}, got {len(hits)}"
    _, fl, off = hits[0]
    if fl == 0:
        ln = struct.unpack(">I", data[data_off+off:data_off+off+4])[0]
        txt = data[data_off+off+4:data_off+off+4+ln].decode("utf-8", errors="ignore")
        assert "#232629" not in txt, f"{want} still contains #232629!"
        assert "#fcfcfc" in txt, f"{want} missing #fcfcfc!"
        print(f"  OK {want} (#fcfcfc)")
PY

# Remove stale light bundle so packaging never accidentally bundles it
rm -f "$PREFIX/breeze-icons.rcc"
touch "$STAMP"
ls -lh "$PREFIX/"*.rcc
echo "Installed deduplicated Breeze dark icons .rcc into $PREFIX"
