#!/usr/bin/env bash
# Adapter hook for KDE Okular on Android.
# Called by qt-common/build-qt-app.sh:
#   prepare.sh <app> <title> <source-dir> <mode>
# Stages the shared Plasma/Breeze bridge, the Android Gradle/Java/res package,
# and applies idempotent Okular Android patches.
set -Eeuo pipefail

APP="${1:-okular}"
TITLE="${2:-Okular}"
SRC="${3:-source/okular}"
MODE="${4:-release}"
ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../.." && pwd)"
ADAPTER="$ROOT/adapters/$APP"
COMMON="$ROOT/qt-common"

if [[ "$SRC" = /* ]]; then
    SRC_ABS="$SRC"
else
    SRC_ABS="$ROOT/$SRC"
fi

if [[ -f "$COMMON/abi.sh" ]]; then
    # shellcheck source=../../qt-common/abi.sh
    source "$COMMON/abi.sh"
else
    ABI="${ANDROID_ABI:-arm64-v8a}"
fi

echo "Preparing $TITLE ($APP, mode=$MODE, abi=${ABI:-unknown}) from $SRC_ABS"

# 1. Stage shared Plasma/Breeze Android header and C++ bridge sources
rm -rf "$SRC_ABS/shell/android"
mkdir -p "$SRC_ABS/shell/android"
cp -f "$COMMON/plasma_android.h" "$SRC_ABS/shell/android/plasma_android.h"
cp -f "$ADAPTER/android/cpp/okular_android_bridge.h" "$SRC_ABS/shell/android/"
cp -f "$ADAPTER/android/cpp/okular_android_bridge.cpp" "$SRC_ABS/shell/android/"

# 2. Stage Android Gradle/Manifest/res/Java package source
rm -rf "$SRC_ABS/android-okular"
mkdir -p "$SRC_ABS/android-okular"
cp -a "$ADAPTER/android/." "$SRC_ABS/android-okular/"
rm -rf "$SRC_ABS/android-okular/cpp"

# 3. Apply idempotent Android patches
python3 "$ADAPTER/patch_okular.py" "$SRC_ABS"

echo "Prepared Okular Android package at $SRC_ABS/android-okular (abi=${ABI:-unknown})"
