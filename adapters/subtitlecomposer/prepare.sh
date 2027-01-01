#!/usr/bin/env bash
# Adapter hook for KDE Subtitle Composer on Android.
# Called by qt-common/build-qt-app.sh:
#   prepare.sh <app> <title> <source-dir> <mode>
# Stages the shared Plasma/Breeze bridge, the Android Gradle/Java/res package,
# and applies idempotent Subtitle Composer Android patches.
set -Eeuo pipefail

APP="${1:-subtitlecomposer}"
TITLE="${2:-Subtitle Composer}"
SRC="${3:-source/subtitlecomposer}"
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
rm -rf "$SRC_ABS/src/android"
mkdir -p "$SRC_ABS/src/android"
cp -f "$COMMON/plasma_android.h" "$SRC_ABS/src/android/plasma_android.h"
cp -f "$ADAPTER/android/cpp/subtitlecomposer_android_bridge.h" "$SRC_ABS/src/android/"
cp -f "$ADAPTER/android/cpp/subtitlecomposer_android_bridge.cpp" "$SRC_ABS/src/android/"

# 2. Stage Android Gradle/Manifest/res/Java package source
rm -rf "$SRC_ABS/android-subtitlecomposer"
mkdir -p "$SRC_ABS/android-subtitlecomposer"
cp -a "$ADAPTER/android/." "$SRC_ABS/android-subtitlecomposer/"
rm -rf "$SRC_ABS/android-subtitlecomposer/cpp"

# 3. Apply idempotent Android patches
python3 "$ADAPTER/patch_subtitlecomposer.py" "$SRC_ABS"

echo "Prepared Subtitle Composer Android package at $SRC_ABS/android-subtitlecomposer (abi=${ABI:-unknown})"
