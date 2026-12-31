#!/usr/bin/env bash
# Reusable Qt/KF6 Android APK builder entry point.
# Usage:
#   ./build.sh <app> [--abi arm64-v8a]
# Example:
#   ./build.sh kdenlive
#
# Runs qt-common/build-qt-app.sh using the declarative manifest at adapters/<app>/app.conf.
set -Eeuo pipefail

ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
APP="${1:-kdenlive}"
shift || true

ABI="arm64-v8a"
while [[ $# -gt 0 ]]; do
    case "$1" in
        --abi)
            ABI="${2:?--abi requires a value}"
            shift 2
            ;;
        -h|--help)
            echo "Usage: ./build.sh <app> [--abi arm64-v8a]"
            echo "Available adapters:"
            find "$ROOT/adapters" -mindepth 2 -maxdepth 2 -name app.conf -printf '  %h\n' | sed "s|$ROOT/adapters/||" | sort
            exit 0
            ;;
        *)
            echo "Unknown argument: $1" >&2
            exit 2
            ;;
    esac
done

export WS="$ROOT"
export ANDROID_ABI="$ABI"
exec bash "$ROOT/qt-common/build-qt-app.sh" "$APP"
