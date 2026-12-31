#!/usr/bin/env bash
# Adapter hook for Kdenlive Android.
# Called by qt-common/build-qt-app.sh:
#   prepare.sh <app> <title> <source-dir> <mode>
set -Eeuo pipefail

APP="${1:-kdenlive}"
TITLE="${2:-Kdenlive}"
SRC="${3:-source/kdenlive}"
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
cp -f "$COMMON/plasma_android.h" "$SRC_ABS/src/plasma_android.h"
cp -f "$ADAPTER/android_render.h" "$SRC_ABS/src/android_render.h"
python3 "$ADAPTER/patch_kdenlive.py" "$SRC_ABS"

mkdir -p "$SRC_ABS/android-kdenlive"
cp -a "$ADAPTER/android/." "$SRC_ABS/android-kdenlive/"
echo "Staged Kdenlive Android package source at $SRC_ABS/android-kdenlive"
