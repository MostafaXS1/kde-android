#!/usr/bin/env bash
# Host-build KDE Breeze Icons v6.33.0 into binary .rcc bundles (light + dark)
# so Kdenlive renders full toolbar/timeline/monitor icons on Android with fast startup.
set -Eeuo pipefail

PREFIX="${1:?Usage: build_breeze_icons.sh <install-prefix> <ecm-dir> [work-dir]}"
ECM_DIR="${2:?}"
WORK="${3:-/tmp/kdenlive-breeze-build}"
KF_TAG="${KF_TAG:-v6.33.0}"
JOBS="$(nproc 2>/dev/null || echo 4)"

if [[ -f "$PREFIX/breeze-icons.rcc" && -f "$PREFIX/breeze-icons-dark.rcc" ]]; then
    echo "Breeze icons (.rcc light + dark) already installed in $PREFIX"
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
if [[ ! -f "$BLD/icons/breeze-icons.rcc" ]]; then
    echo "Generating Breeze light + dark .rcc directly via built host tools..."
    mkdir -p "$BLD/breeze/icons" "$BLD/breeze/icons-dark" "$BLD/icons"
    "$BLD/bin/generate-symbolic-dark" "$SRC/icons" "$BLD/breeze/icons" "$BLD/breeze/icons-dark"
    "$BLD/bin/qrcAlias" -o "$BLD/icons/breeze-icons.qrc" "$SRC/icons" "$BLD/breeze/icons"
    "$BLD/bin/qrcAlias" -o "$BLD/icons/breeze-icons.qrc.dark.dummy" "$SRC/icons" "$BLD/breeze/icons" "$BLD/breeze/icons-dark"
    "$RCC_BIN" --binary -o "$BLD/icons/breeze-icons.rcc" "$BLD/icons/breeze-icons.qrc"
fi

echo "=== breeze-icons.qrc header ==="
head -n 10 "$BLD/icons/breeze-icons.qrc" || true

cp -f "$BLD/icons/breeze-icons.rcc" "$PREFIX/breeze-icons.rcc"
# Build matching dark theme .rcc directly from the generated dark .qrc
if [[ -f "$BLD/icons/breeze-icons.qrc.dark.dummy" && -n "$RCC_BIN" ]]; then
    "$RCC_BIN" --binary -o "$PREFIX/breeze-icons-dark.rcc" "$BLD/icons/breeze-icons.qrc.dark.dummy"
else
    cp -f "$BLD/icons/breeze-icons.rcc" "$PREFIX/breeze-icons-dark.rcc"
fi
ls -lh "$PREFIX/"*.rcc
echo "Installed Breeze icons .rcc bundles into $PREFIX"
