#!/usr/bin/env bash
# Cross-compile shared FFmpeg for Android arm64-v8a with hardware MediaCodec
# decode & encode enabled (for Kdenlive + MLT).
set -Eeuo pipefail

ABI="${ABI:-arm64-v8a}"
API="${ANDROID_API:-28}"
PREFIX="${1:?Usage: build_ffmpeg_mediacodec.sh <install-prefix> [work-dir]}"
WORK="${2:-/tmp/kdenlive-ffmpeg-build}"
JOBS="$(nproc 2>/dev/null || echo 4)"

FFMPEG_VERSION="${FFMPEG_VERSION:-7.1.1}"
FFMPEG_SHA256="733984395e0dbbe5c046abda2dc49a5544e7e0e1e2366bba849222ae9e3a03b1"
FFMPEG_URL="https://ffmpeg.org/releases/ffmpeg-${FFMPEG_VERSION}.tar.xz"

if [[ -f "$PREFIX/lib/pkgconfig/libavcodec.pc" ]] && grep -q "mediacodec" "$PREFIX/.kdenlive-ffmpeg-stamp" 2>/dev/null; then
    echo "FFmpeg MediaCodec already installed in $PREFIX"
    exit 0
fi

NDK="${ANDROID_NDK_ROOT:-${ANDROID_NDK:-}}"
[[ -n "$NDK" && -d "$NDK" ]] || { echo "ERROR: ANDROID_NDK_ROOT not set" >&2; exit 1; }
TOOLCHAIN="$NDK/toolchains/llvm/prebuilt/linux-x86_64"
CC="$TOOLCHAIN/bin/aarch64-linux-android${API}-clang"
CXX="$TOOLCHAIN/bin/aarch64-linux-android${API}-clang++"
[[ -x "$CC" ]] || { echo "ERROR: missing clang $CC" >&2; exit 1; }

mkdir -p "$PREFIX" "$WORK"
TARBALL="$WORK/ffmpeg-${FFMPEG_VERSION}.tar.xz"
if [[ ! -f "$TARBALL" ]]; then
    echo "Downloading FFmpeg ${FFMPEG_VERSION}..."
    curl -fL --retry 4 -o "$TARBALL" "$FFMPEG_URL"
fi
echo "${FFMPEG_SHA256}  ${TARBALL}" | sha256sum -c -

SRC_DIR="$WORK/ffmpeg-${FFMPEG_VERSION}"
rm -rf "$SRC_DIR"
tar -xf "$TARBALL" -C "$WORK"

cd "$SRC_DIR"
# Build shared FFmpeg with MediaCodec JNI hwaccel + decoders + encoders + NEON.
./configure \
    --prefix="$PREFIX" \
    --enable-cross-compile \
    --target-os=android \
    --arch=aarch64 \
    --cpu=armv8-a \
    --cc="$CC" \
    --cxx="$CXX" \
    --ar="$TOOLCHAIN/bin/llvm-ar" \
    --ranlib="$TOOLCHAIN/bin/llvm-ranlib" \
    --strip="$TOOLCHAIN/bin/llvm-strip" \
    --nm="$TOOLCHAIN/bin/llvm-nm" \
    --sysroot="$TOOLCHAIN/sysroot" \
    --enable-pic \
    --enable-shared \
    --disable-static \
    --enable-gpl \
    --enable-version3 \
    --enable-neon \
    --enable-jni \
    --enable-mediacodec \
    --enable-hwaccel=h264_mediacodec,hevc_mediacodec,vp8_mediacodec,vp9_mediacodec,av1_mediacodec \
    --enable-decoder=h264_mediacodec,hevc_mediacodec,vp8_mediacodec,vp9_mediacodec,av1_mediacodec \
    --enable-encoder=h264_mediacodec,hevc_mediacodec \
    --enable-protocol=file,pipe,concat,subfile,http,https \
    --disable-programs \
    --disable-doc \
    --disable-avdevice \
    --disable-vulkan \
    --disable-debug \
    --disable-symver \
    --extra-cflags="-O3 -fPIC -DANDROID" \
    --extra-ldflags="-Wl,-z,max-page-size=16384"

make -j"$JOBS"
make install
echo "ffmpeg-${FFMPEG_VERSION}-mediacodec-${ABI}" > "$PREFIX/.kdenlive-ffmpeg-stamp"
echo "Installed MediaCodec FFmpeg into $PREFIX"
