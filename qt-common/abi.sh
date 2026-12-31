#!/usr/bin/env bash
# Shared Android ABI parameterization for qt-common and adapter build scripts.
# Resolves ABI from $ABI or $ANDROID_ABI (default: arm64-v8a) and exports
# canonical variables for toolchain, Craft target, architecture, and paths.

_ABI_RAW="${ABI:-${ANDROID_ABI:-arm64-v8a}}"
case "${_ABI_RAW,,}" in
    arm64-v8a|arm64|arm64v8a|aarch64|arm)
        ABI="arm64-v8a"
        ABI_SLUG="arm64"
        IS_ARM64=1
        IS_X86_64=0
        NDK_ARCH="aarch64"
        NDK_TARGET_TRIPLE="aarch64-linux-android"
        GNU_HOST_TRIPLE="aarch64-unknown-linux-gnu"
        CMAKE_PROCESSOR="aarch64"
        CMAKE_SYSTEM_PROCESSOR="aarch64"
        CRAFT_TARGET="android-arm64-clang"
        CRAFT_ROOT_NAME="android-arm64-clang"
        CRAFT_ABI_NAME="android-clang-arm64"
        NEON_ENABLED="ON"
        FFMPEG_ARCH="aarch64"
        FFMPEG_CPU="armv8-a"
        VPX_TARGET="arm64-android-gcc"
        ;;
    x86_64|amd64|x86|x86-64|x8664|x64|amd)
        ABI="x86_64"
        ABI_SLUG="x86_64"
        IS_ARM64=0
        IS_X86_64=1
        NDK_ARCH="x86_64"
        NDK_TARGET_TRIPLE="x86_64-linux-android"
        GNU_HOST_TRIPLE="x86_64-unknown-linux-gnu"
        CMAKE_PROCESSOR="x86_64"
        CMAKE_SYSTEM_PROCESSOR="x86_64"
        CRAFT_TARGET="android-x86_64-clang"
        CRAFT_ROOT_NAME="android-x86_64-clang"
        CRAFT_ABI_NAME="android-clang-x86_64"
        NEON_ENABLED="OFF"
        FFMPEG_ARCH="x86_64"
        FFMPEG_CPU="x86-64"
        VPX_TARGET="x86_64-android-gcc"
        ;;
    *)
        echo "ERROR: Unsupported Android ABI: ${_ABI_RAW} (supported: arm64-v8a, x86_64)" >&2
        exit 1
        ;;
esac

export ABI ANDROID_ABI="$ABI" ABI_SLUG IS_ARM64 IS_X86_64 NDK_ARCH NDK_TARGET_TRIPLE \
    GNU_HOST_TRIPLE CMAKE_PROCESSOR CMAKE_SYSTEM_PROCESSOR CRAFT_TARGET CRAFT_ROOT_NAME \
    CRAFT_ABI_NAME NEON_ENABLED FFMPEG_ARCH FFMPEG_CPU VPX_TARGET
