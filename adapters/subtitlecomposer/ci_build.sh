#!/usr/bin/env bash
# Backward-compatible CI entry point delegating to the reusable Qt Android builder.
set -Eeuo pipefail
WS="${WS:-$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../.." && pwd)}"
ABI="${ABI:-${ANDROID_ABI:-arm64-v8a}}"
exec env ANDROID_ABI="$ABI" bash "$WS/qt-common/build-qt-app.sh" subtitlecomposer
