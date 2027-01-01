#!/usr/bin/env bash
# Adapter hook for Glaxnimate Android.
# Called by qt-common/build-qt-app.sh:
#   prepare.sh <app> <title> <source-dir> <mode>
set -Eeuo pipefail

APP="${1:-glaxnimate}"
TITLE="${2:-Glaxnimate}"
SRC="${3:-source/glaxnimate}"
MODE="${4:-release}"
ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../.." && pwd)"
ADAPTER="$ROOT/adapters/$APP"
COMMON="$ROOT/qt-common"

if [[ "$SRC" = /* ]]; then
    SRC_ABS="$SRC"
else
    SRC_ABS="$ROOT/$SRC"
fi

echo "Preparing $TITLE ($APP, mode=$MODE) from $SRC_ABS"
# Initialize required submodules (CMake helper module, Qt-Color-Widgets, bundled ThorVG).
# Python-only submodules (pybind11, python-lottie) are skipped since Python scripting is off.
git -C "$SRC_ABS" submodule update --init --recursive cmake external/Qt-Color-Widgets external/thorvg/thorvg
cp -f "$COMMON/plasma_android.h" "$SRC_ABS/src/plasma_android.h"
python3 "$ADAPTER/patch_glaxnimate.py" "$SRC_ABS"

rm -rf "$SRC_ABS/android-glaxnimate"
mkdir -p "$SRC_ABS/android-glaxnimate"
cp -a "$ADAPTER/android/." "$SRC_ABS/android-glaxnimate/"
echo "Staged Glaxnimate Android package source at $SRC_ABS/android-glaxnimate"
