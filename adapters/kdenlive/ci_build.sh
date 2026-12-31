#!/usr/bin/env bash
# Backward-compatible CI entry point delegating to the reusable Qt Android builder.
set -Eeuo pipefail
WS="${WS:-$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../.." && pwd)}"
exec bash "$WS/qt-common/build-qt-app.sh" kdenlive
