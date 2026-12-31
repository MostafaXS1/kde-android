#!/usr/bin/env bash
# Full reproducible Kdenlive Android arm64-v8a build executed inside
# invent-registry.kde.org/sysadmin/ci-images/android-qt611-ci:latest
set -Eeuo pipefail

WS="${WS:-/ws}"
ADAPTER="$WS/adapters/kdenlive"
CACHE_DIR="${CACHE_DIR:-$WS/.kdenlive-cache}"
WORK_DIR="${WORK_DIR:-/tmp/kdenlive-work}"
OUT_DIR="$WS/output"
LOG_DIR="$WS/logs"
JOBS="$(nproc 2>/dev/null || echo 4)"

mkdir -p "$CACHE_DIR" "$WORK_DIR" "$OUT_DIR" "$LOG_DIR"
git config --global --add safe.directory '*'

echo "=== Container environment probe ==="
df -h
ls -la /home/user /opt || true
ls -la /home/user/android-arm64-clang 2>/dev/null || true
ls -la /opt/nativetooling /opt/nativetooling6 2>/dev/null || true
echo "QT_HOST_PATH=${QT_HOST_PATH:-<unset>} ANDROID_NDK_ROOT=${ANDROID_NDK_ROOT:-<unset>} ANDROID_HOME=${ANDROID_HOME:-<unset>}"
echo "JAVA_HOME=${JAVA_HOME:-<unset>} CMAKE=$(command -v cmake || true) NINJA=$(command -v ninja || true)"

# Source KDE container environment if present
if [[ -f /var/lib/ci-files/setup-environment.sh ]]; then
    # shellcheck disable=SC1091
    source /var/lib/ci-files/setup-environment.sh
fi
export ANDROID_NDK_ROOT="${ANDROID_NDK_ROOT:-${ANDROID_NDK:-/opt/android-sdk/ndk/30.0.16248370}}"
export ANDROID_HOME="${ANDROID_HOME:-/opt/android-sdk}"
export ANDROID_SDK_ROOT="${ANDROID_SDK_ROOT:-$ANDROID_HOME}"
export QT_HOST_PATH="${QT_HOST_PATH:-/opt/nativetooling}"
export PATH="/opt/cmake/bin:$ANDROID_HOME/cmdline-tools/latest/bin:$ANDROID_HOME/platform-tools:$PATH"
API="${ANDROID_API:-28}"
echo "Resolved ANDROID_NDK_ROOT=$ANDROID_NDK_ROOT API=$API"

# Locate prebuilt Craft root in android-qt611-ci
CRAFT_ROOT=""
for cand in /home/user/android-arm64-clang /root/android-arm64-clang /home/user/CraftRoot/android-arm64-clang; do
    if [[ -d "$cand/lib/cmake/Qt6" ]]; then
        CRAFT_ROOT="$cand"
        break
    fi
done
if [[ -z "$CRAFT_ROOT" ]]; then
    # Fallback search
    FOUND="$(find /home /root /opt -maxdepth 5 -path '*/lib/cmake/Qt6/Qt6Config.cmake' 2>/dev/null | head -n 1 || true)"
    if [[ -n "$FOUND" ]]; then
        CRAFT_ROOT="$(dirname "$(dirname "$(dirname "$(dirname "$FOUND")")")")"
    fi
fi
echo "CRAFT_ROOT=${CRAFT_ROOT:-<not-found>}"
[[ -n "$CRAFT_ROOT" && -d "$CRAFT_ROOT" ]] || { echo "ERROR: Could not locate Qt6 Android prefix in container" >&2; exit 1; }

# ------------------------------------------------------------------
# Stage 1: Build/reuse KF6 + KDDockWidgets + Imath + OTIO via Craft
# (runs before FFmpeg so FFmpeg/libass reuse Craft's freetype + harfbuzz)
# ------------------------------------------------------------------
DEPS_PREFIX="$CACHE_DIR/kde-deps-arm64"
mkdir -p "$DEPS_PREFIX"
echo "=== Stage 1: Kdenlive KF6 & Qt6 Dependencies ==="

# Inspect what KF6/Qt6/media packages already exist in CRAFT_ROOT
echo "Preinstalled cmake configs:"
ls "$CRAFT_ROOT/lib/cmake" 2>/dev/null | sort || true

if [[ -f "$DEPS_PREFIX/.kdenlive-deps-ok" && -d "$DEPS_PREFIX/prefix/lib/cmake/KF6CoreAddons" && -d "$DEPS_PREFIX/prefix/metatypes" ]]; then
    echo "Restoring cached KF6/Qt6 deps prefix into $CRAFT_ROOT..."
    # Overlay onto the container's CRAFT_ROOT so mkspecs/libexec/jar/metatypes and hardcoded
    # /home/user/android-arm64-clang paths in CMake configs remain valid.
    cp -a --remove-destination "$DEPS_PREFIX/prefix/." "$CRAFT_ROOT/"
else
    CRAFT_WORK="$WORK_DIR/craft-stage"
    mkdir -p "$CRAFT_WORK" "$WORK_DIR/craft-downloads"
    cd "$CRAFT_WORK"
    [[ -d craftmaster ]] || git clone --depth=1 https://invent.kde.org/packaging/craftmaster.git
    [[ -d craft-ci ]] || git clone --depth=1 https://invent.kde.org/sysadmin/craft-ci.git

    # Use the container's own CraftRoot (/home/user/android-arm64-clang) so Craft's
    # installed-package database recognizes ALL prebuilt Qt6 + base libraries instead
    # of rebuilding Qt6 from source!
    CRAFT_INI="$CRAFT_WORK/local-craft.ini"
    cat > "$CRAFT_INI" <<EOF
[GeneralSettings]
ContinuousIntegration/ClearBuildFolder = True
Packager/RepositoryUrl = https://files.kde.org/craft/Qt6/
General/KFHostToolingVersion = 6

[Variables]
Root = /home/user

[Paths]
DownloadDir = $WORK_DIR/craft-downloads

[BlueprintSettings]
libs/qt.qtMajorVersion = 6
libs/qt5.ignored = True
libs/qt6/qtdoc.ignored = True
/.buildTests = False
kde/frameworks/tier1/kconfig.useDBus = False
kde/frameworks/tier2/kcrash.ignored = True
kde/frameworks/tier3/kio.useDBus = False
libs/ffmpeg.ignored = True

[android-arm64-clang-BlueprintSettings]
libs/qt6/qtsvg.featureArguments = -feature-qgraphicssvgitem
EOF

    # Ensure the container's craft symlink/checkout is ready without crashing on FileExistsError
    echo "--- Refreshing Craft core metadata ---"
    python3 craftmaster/CraftMaster.py \
        --config craft-ci/qt6/CraftConfig.ini \
        --config-override "$CRAFT_INI" \
        --target android-arm64-clang \
        -c -i craft || true

    # Note: remove unused default DownloadDir dependency
    mkdir -p /mnt/craft-android

    CRAFT_PKGS=(
        kde/frameworks/tier1/breeze-icons
        kde/frameworks/tier1/karchive
        kde/frameworks/tier1/kcodecs
        kde/frameworks/tier1/kconfig
        kde/frameworks/tier1/kcoreaddons
        kde/frameworks/tier1/kguiaddons
        kde/frameworks/tier1/ki18n
        kde/frameworks/tier1/kitemviews
        kde/frameworks/tier1/kplotting
        kde/frameworks/tier1/kwidgetsaddons
        kde/frameworks/tier2/kcompletion
        kde/frameworks/tier2/kjobwidgets
        kde/frameworks/tier2/kfilemetadata
        kde/frameworks/tier2/kcolorscheme
        kde/frameworks/tier3/kbookmarks
        kde/frameworks/tier3/kconfigwidgets
        kde/frameworks/tier3/kiconthemes
        kde/frameworks/tier3/kio
        kde/frameworks/tier3/knewstuff
        kde/frameworks/tier3/knotifications
        kde/frameworks/tier3/knotifyconfig
        kde/frameworks/tier3/kservice
        kde/frameworks/tier3/ktextwidgets
        kde/frameworks/tier3/kxmlgui
        kde/frameworks/tier3/purpose
        libs/imath
        libs/rapidjson
        libs/opentimelineio
    )

    echo "--- Craft installing Kdenlive dependencies (single dependency pass) ---"
    python3 craftmaster/CraftMaster.py \
        --config craft-ci/qt6/CraftConfig.ini \
        --config-override "$CRAFT_INI" \
        --target android-arm64-clang \
        -c -i "${CRAFT_PKGS[@]}" || {
            echo "Batch Craft install hit an error; installing individually to isolate exact failure..."
            FAILED_PKGS=()
            for pkg in "${CRAFT_PKGS[@]}"; do
                echo "=== Craft pkg: $pkg ==="
                if ! python3 craftmaster/CraftMaster.py \
                    --config craft-ci/qt6/CraftConfig.ini \
                    --config-override "$CRAFT_INI" \
                    --target android-arm64-clang \
                    -c -i "$pkg"; then
                    FAILED_PKGS+=("$pkg")
                fi
            done
            if [[ "${#FAILED_PKGS[@]}" -gt 0 ]]; then
                echo "FAILED_PKGS: ${FAILED_PKGS[*]}" >&2
                exit 1
            fi
        }

    CRAFT_ROOT="/home/user/android-arm64-clang"
    # Save installed prefix (without build/downloads/craft-clone bloat) for future cached CI runs
    rm -rf "$DEPS_PREFIX/prefix"
    mkdir -p "$DEPS_PREFIX/prefix"
    cp -a "$CRAFT_ROOT/lib" "$CRAFT_ROOT/include" "$CRAFT_ROOT/share" "$CRAFT_ROOT/bin" \
          "$CRAFT_ROOT/plugins" "$CRAFT_ROOT/qml" "$CRAFT_ROOT/mkspecs" "$CRAFT_ROOT/libexec" \
          "$CRAFT_ROOT/jar" "$CRAFT_ROOT/metatypes" "$CRAFT_ROOT/modules" "$DEPS_PREFIX/prefix/" 2>/dev/null || true
    touch "$DEPS_PREFIX/.kdenlive-deps-ok"
fi
echo "Using final CRAFT_ROOT=$CRAFT_ROOT"

# ------------------------------------------------------------------
# Stage 2b: Build/reuse KDDockWidgets 2.4.1 (with Android X11 guard patch)
# ------------------------------------------------------------------
KDDW_PREFIX="$CACHE_DIR/kddw-arm64"
echo "=== Stage 2b: KDDockWidgets 2.4.1 ==="
bash "$ADAPTER/build_kddockwidgets.sh" "$KDDW_PREFIX" "$CRAFT_ROOT" "$WORK_DIR/kddw"

# ------------------------------------------------------------------
# Stage 2e: Build/reuse SDL2 2.32.2 (AAudio/OpenSL ES + ffplay)
# ------------------------------------------------------------------
SDL2_PREFIX="$CACHE_DIR/sdl2-arm64"
echo "=== Stage 2e: SDL2 2.32.2 Android audio/video ==="
bash "$ADAPTER/build_sdl2_audio.sh" "$SDL2_PREFIX" "$WORK_DIR/sdl2"

# ------------------------------------------------------------------
# Stage 2f: Build/reuse Frei0r v3.10.0 pure-C/C++ plugins
# ------------------------------------------------------------------
FREI0R_PREFIX="$CACHE_DIR/frei0r-arm64"
echo "=== Stage 2f: Frei0r v3.10.0 plugins ==="
bash "$ADAPTER/build_frei0r.sh" "$FREI0R_PREFIX" "$WORK_DIR/frei0r"

# ------------------------------------------------------------------
# Stage 2g: Build/reuse MediaCodec FFmpeg 7.1.1 + ffmpeg/ffprobe/ffplay + libass/fribidi
# ------------------------------------------------------------------
FFMPEG_PREFIX="$CACHE_DIR/ffmpeg-mediacodec-arm64"
echo "=== Stage 2g: FFmpeg MediaCodec + ffmpeg/ffprobe/ffplay + libass ==="
bash "$ADAPTER/build_ffmpeg_mediacodec.sh" "$FFMPEG_PREFIX" "$WORK_DIR/ffmpeg" "$CRAFT_ROOT" "$SDL2_PREFIX"

# ------------------------------------------------------------------
# Stage 3: Build/reuse patched MLT v7.42.0 (MediaCodec + SDL2 + Frei0r + Glaxnimate)
# ------------------------------------------------------------------
MLT_PREFIX="$CACHE_DIR/mlt-arm64"
echo "=== Stage 3: MLT v7.42.0 (MediaCodec + SDL2 + Frei0r + Glaxnimate) ==="
bash "$ADAPTER/build_mlt.sh" "$MLT_PREFIX" "$CRAFT_ROOT" "$FFMPEG_PREFIX" "$WORK_DIR/mlt" "$SDL2_PREFIX" "$FREI0R_PREFIX"

# ------------------------------------------------------------------
# Stage 4: Fetch, patch, build & package Kdenlive APK
# ------------------------------------------------------------------
KDENLIVE_SRC="$WORK_DIR/kdenlive-src"
KDENLIVE_BUILD="$WORK_DIR/kdenlive-build"
KDENLIVE_INSTALL="$WORK_DIR/kdenlive-install"
rm -rf "$KDENLIVE_SRC" "$KDENLIVE_BUILD" "$KDENLIVE_INSTALL"

echo "=== Stage 4: Clone & Patch Kdenlive ==="
git clone --depth=1 https://invent.kde.org/multimedia/kdenlive.git "$KDENLIVE_SRC"
bash "$ADAPTER/prepare.sh" kdenlive Kdenlive "$KDENLIVE_SRC" release

# Convert splash-background.webp -> PNG so Splash.qml never depends on runtime WebP decoding.
if [[ -f "$KDENLIVE_SRC/data/pics/splash-background.webp" ]]; then
    SPLASH_PNG="$KDENLIVE_SRC/data/pics/splash-background.png"
    if ! command -v dwebp >/dev/null 2>&1 && ! command -v convert >/dev/null 2>&1 && command -v apt-get >/dev/null 2>&1; then
        apt-get update -qq && DEBIAN_FRONTEND=noninteractive apt-get install -y -qq --no-install-recommends webp || true
    fi
    if command -v dwebp >/dev/null 2>&1; then
        dwebp "$KDENLIVE_SRC/data/pics/splash-background.webp" -o "$SPLASH_PNG" || true
    elif command -v convert >/dev/null 2>&1; then
        convert "$KDENLIVE_SRC/data/pics/splash-background.webp" "$SPLASH_PNG" || true
    elif python3 -c "from PIL import Image; Image.open('$KDENLIVE_SRC/data/pics/splash-background.webp').save('$SPLASH_PNG')" 2>/dev/null; then
        true
    elif command -v ffmpeg >/dev/null 2>&1; then
        ffmpeg -y -i "$KDENLIVE_SRC/data/pics/splash-background.webp" "$SPLASH_PNG" || true
    fi
    if [[ -s "$SPLASH_PNG" ]]; then
        sed -i 's|splash-background\.webp|splash-background.png|g' "$KDENLIVE_SRC/src/icons.qrc" "$KDENLIVE_SRC/src/dialogs/Splash.qml"
        echo "Converted splash-background.webp -> splash-background.png"
    else
        echo "WARNING: No host WebP decoder found for splash-background.webp" >&2
    fi
fi

# Ensure Qt6 Android keystore exists (secret-backed if supplied, else ephemeral CI key)
KEYSTORE="$WORK_DIR/kdenlive-ci.jks"
if [[ -n "${KDENLIVE_KEYSTORE_BASE64:-}" ]]; then
    echo "$KDENLIVE_KEYSTORE_BASE64" | base64 -d > "$KEYSTORE"
    KEY_PASS="${KDENLIVE_KEYSTORE_PASSWORD:-android}"
    KEY_ALIAS="${KDENLIVE_KEY_ALIAS:-kdenliveandroid}"
else
    KEY_PASS="android"
    KEY_ALIAS="kdenliveandroid"
    keytool -genkeypair -v -keystore "$KEYSTORE" -storepass "$KEY_PASS" -keypass "$KEY_PASS" \
        -alias "$KEY_ALIAS" -keyalg RSA -keysize 2048 -validity 3650 \
        -dname "CN=Kdenlive Android CI,O=Android-Anything,C=US"
fi
export KDENLIVE_KEYSTORE="$KEYSTORE"
export KDENLIVE_KEYSTORE_PASSWORD="$KEY_PASS"
export KDENLIVE_KEY_ALIAS="$KEY_ALIAS"
export KDENLIVE_KEY_PASSWORD="$KEY_PASS"
export KDENLIVE_INSTALL_PREFIX="$KDENLIVE_INSTALL"
export MLT_INSTALL_PREFIX="$MLT_PREFIX"
export FFMPEG_INSTALL_PREFIX="$FFMPEG_PREFIX"
export KDDW_INSTALL_PREFIX="$KDDW_PREFIX"
export KF6_EXTRA_PREFIX="$CACHE_DIR/kf6-extra-arm64"
export SDL2_INSTALL_PREFIX="$SDL2_PREFIX"
export FREI0R_INSTALL_PREFIX="$FREI0R_PREFIX"
export BREEZE_PREFIX="$CACHE_DIR/breeze-icons"
export ANDROID_ABI="arm64-v8a"

QT_CMAKE="$CRAFT_ROOT/bin/qt-cmake"
[[ -x "$QT_CMAKE" ]] || QT_CMAKE="cmake"

ECM_FOUND="$(find "$CRAFT_ROOT" /opt/nativetooling /opt/nativetooling6 /usr/share -maxdepth 5 -name 'ECMConfig.cmake' 2>/dev/null | head -n 1 || true)"
ECM_ARGS=()
ECM_DIR=""
if [[ -n "$ECM_FOUND" ]]; then
    ECM_DIR="$(dirname "$ECM_FOUND")"
    echo "Found ECMConfig.cmake at $ECM_FOUND (ver: $(grep -m1 'set(PACKAGE_VERSION' "$ECM_DIR/ECMConfigVersion.cmake" 2>/dev/null || echo unknown))"
    ECM_ARGS+=(-D"ECM_DIR=$ECM_DIR")
fi
# If container ECM is missing or older than Kdenlive's requested 6.21.0, build latest ECM (pure cmake, ~2s)
if [[ -z "$ECM_FOUND" ]] || ! grep -qE 'PACKAGE_VERSION "6\.(2[1-9]|[3-9][0-9])\.' "$ECM_DIR/ECMConfigVersion.cmake" 2>/dev/null; then
    echo "Installing extra-cmake-modules (v6.33.0) into $WORK_DIR/ecm-install..."
    rm -rf "$WORK_DIR/ecm-src" "$WORK_DIR/ecm-build" "$WORK_DIR/ecm-install"
    git clone --depth=1 --branch v6.33.0 https://invent.kde.org/frameworks/extra-cmake-modules.git "$WORK_DIR/ecm-src"
    cmake -G Ninja -S "$WORK_DIR/ecm-src" -B "$WORK_DIR/ecm-build" \
        -DCMAKE_INSTALL_PREFIX="$WORK_DIR/ecm-install" -DBUILD_TESTING=OFF -DBUILD_QTHELP_DOCS=OFF -DBUILD_HTML_DOCS=OFF -DBUILD_MAN_DOCS=OFF
    cmake --install "$WORK_DIR/ecm-build"
    ECM_DIR="$WORK_DIR/ecm-install/share/ECM/cmake"
    ECM_ARGS=(-D"ECM_DIR=$ECM_DIR")
fi

# Resolve host kconfig_compiler_kf6 targets file so KF6ConfigConfig.cmake does not fail
KCFG_TARGETS="$(find /opt/nativetooling6 /opt/nativetooling "$CRAFT_ROOT" -maxdepth 6 -name 'KF6ConfigCompilerTargets.cmake' 2>/dev/null | head -n 1 || true)"
KCFG_ARGS=()
if [[ -n "$KCFG_TARGETS" ]]; then
    echo "Found KF6ConfigCompilerTargets.cmake: $KCFG_TARGETS"
    KCFG_ARGS+=(-D"KCONFIGCOMPILER_PATH=$KCFG_TARGETS")
else
    echo "WARNING: KF6ConfigCompilerTargets.cmake not found; checking /opt/nativetooling6" >&2
    find /opt/nativetooling6 -maxdepth 5 2>/dev/null | head -n 40 || true
fi

# Stage 2d: Host-build Breeze Icons v6.33.0 binary .rcc bundles (light + dark)
echo "=== Stage 2d: Breeze Icons v6.33.0 (.rcc) ==="
bash "$ADAPTER/build_breeze_icons.sh" "$BREEZE_PREFIX" "$ECM_DIR" "$WORK_DIR/breeze"

# Stage 2c: Build/reuse the 4 KF6 v6.33.0 frameworks skipped by Craft on Android
echo "=== Stage 2c: Extra KF6 v6.33.0 (kfilemetadata, knotifyconfig, knewstuff, purpose) ==="
bash "$ADAPTER/build_kf6_extra.sh" "$KF6_EXTRA_PREFIX" "$CRAFT_ROOT" "$ECM_DIR" "$WORK_DIR/kf6-extra"

KPKG_TARGETS="$(find /opt/nativetooling6 /opt/nativetooling "$KF6_EXTRA_PREFIX" "$CRAFT_ROOT" -maxdepth 6 -name 'KF6PackageToolsTargets.cmake' 2>/dev/null | head -n 1 || true)"
if [[ -n "$KPKG_TARGETS" ]]; then
    echo "Found KF6PackageToolsTargets.cmake: $KPKG_TARGETS"
    KCFG_ARGS+=(-D"KPACKAGE_TARGETSFILE=$KPKG_TARGETS")
fi

export PKG_CONFIG_LIBDIR="$FFMPEG_PREFIX/lib/pkgconfig:$MLT_PREFIX/lib/pkgconfig:$KDDW_PREFIX/lib/pkgconfig:$KF6_EXTRA_PREFIX/lib/pkgconfig:$CRAFT_ROOT/lib/pkgconfig"
export PKG_CONFIG_PATH="$PKG_CONFIG_LIBDIR"

echo "=== Configure Kdenlive ==="
"$QT_CMAKE" -G Ninja -S "$KDENLIVE_SRC" -B "$KDENLIVE_BUILD" \
    -DCMAKE_TOOLCHAIN_FILE="$ANDROID_NDK_ROOT/build/cmake/android.toolchain.cmake" \
    -DANDROID_ABI=arm64-v8a \
    -DANDROID_PLATFORM="android-${API}" \
    -DANDROID_STL=c++_shared \
    -DANDROID_SDK_ROOT="$ANDROID_HOME" \
    -DCMAKE_BUILD_TYPE=Release \
    -DCMAKE_INSTALL_PREFIX="$KDENLIVE_INSTALL" \
    -DCMAKE_IGNORE_PATH="$ANDROID_NDK_ROOT/toolchains/llvm/prebuilt/linux-x86_64/lib" \
    -DCMAKE_PREFIX_PATH="$FFMPEG_PREFIX;$MLT_PREFIX;$KDDW_PREFIX;$KF6_EXTRA_PREFIX;$CRAFT_ROOT" \
    -DCMAKE_FIND_ROOT_PATH_MODE_LIBRARY=BOTH \
    -DCMAKE_FIND_ROOT_PATH_MODE_INCLUDE=BOTH \
    -DCMAKE_FIND_ROOT_PATH_MODE_PACKAGE=BOTH \
    "${ECM_ARGS[@]}" \
    "${KCFG_ARGS[@]}" \
    -DCMAKE_INCLUDE_PATH="$FFMPEG_PREFIX/include" \
    -DCMAKE_LIBRARY_PATH="$FFMPEG_PREFIX/lib" \
    -DFFMPEG_INCLUDE_DIRS="$FFMPEG_PREFIX/include" \
    -DFFMPEG_LIBRARIES="$FFMPEG_PREFIX/lib/libavformat.so;$FFMPEG_PREFIX/lib/libavcodec.so;$FFMPEG_PREFIX/lib/libswresample.so;$FFMPEG_PREFIX/lib/libavutil.so;$FFMPEG_PREFIX/lib/libavfilter.so;$FFMPEG_PREFIX/lib/libswscale.so" \
    -DAVCODEC_INCLUDE_DIRS="$FFMPEG_PREFIX/include" \
    -DAVCODEC_LIBRARIES="$FFMPEG_PREFIX/lib/libavcodec.so" \
    -DAVFILTER_INCLUDE_DIRS="$FFMPEG_PREFIX/include" \
    -DAVFILTER_LIBRARIES="$FFMPEG_PREFIX/lib/libavfilter.so" \
    -DAVFORMAT_INCLUDE_DIRS="$FFMPEG_PREFIX/include" \
    -DAVFORMAT_LIBRARIES="$FFMPEG_PREFIX/lib/libavformat.so" \
    -DAVUTIL_INCLUDE_DIRS="$FFMPEG_PREFIX/include" \
    -DAVUTIL_LIBRARIES="$FFMPEG_PREFIX/lib/libavutil.so" \
    -DSWRESAMPLE_INCLUDE_DIRS="$FFMPEG_PREFIX/include" \
    -DSWRESAMPLE_LIBRARIES="$FFMPEG_PREFIX/lib/libswresample.so" \
    -DSWSCALE_INCLUDE_DIRS="$FFMPEG_PREFIX/include" \
    -DSWSCALE_LIBRARIES="$FFMPEG_PREFIX/lib/libswscale.so" \
    -DKF_IGNORE_PLATFORM_CHECK=ON \
    -DQT_HOST_PATH="$QT_HOST_PATH" \
    -DKF6_HOST_TOOLING=/opt/nativetooling6 \
    -DUSE_DBUS=OFF \
    -DBUILD_TESTING=OFF \
    -DBUILD_QCH=OFF \
    -DRELEASE_BUILD=ON \
    -DCMAKE_SHARED_LINKER_FLAGS="-Wl,-z,max-page-size=16384"

echo "=== Build & Install Kdenlive ==="
cmake --build "$KDENLIVE_BUILD" --parallel "$JOBS" --target kdenlive kdenlive_render
# Skip desktop Dolphin thumbnailer plugin (mltpreview) during install
python3 - "$KDENLIVE_BUILD/cmake_install.cmake" <<'PY'
from pathlib import Path
import sys
p = Path(sys.argv[1])
lines = p.read_text(encoding="utf-8").splitlines(True)
out = [("# skipped desktop thumbnailer\n" if "thumbnailer/cmake_install.cmake" in ln else ln) for ln in lines]
p.write_text("".join(out), encoding="utf-8")
PY
cmake -DCMAKE_INSTALL_PREFIX="$KDENLIVE_INSTALL" -P "$KDENLIVE_BUILD/cmake_install.cmake"

# Inject native Android Hardware MediaCodec export presets at the top of export/profiles.xml
EXPORT_PROFILES="$KDENLIVE_INSTALL/share/kdenlive/export/profiles.xml"
if [[ -f "$EXPORT_PROFILES" ]]; then
    python3 - "$EXPORT_PROFILES" <<'PY'
from pathlib import Path
import sys, xml.etree.ElementTree as ET
p = Path(sys.argv[1])
txt = p.read_text(encoding="utf-8")
if "Android Hardware (MediaCodec)" not in txt:
    block = """ <group renderer="avformat" type="av" id="android_mediacodec">
  <name>Android Hardware (MediaCodec)</name>
  <profile name="MP4-H264/AAC (Hardware)" extension="mp4"
   audiobitrates="96,128,160,192,256,384" defaultaudiobitrate="160"
   args="f=mp4 movflags=+faststart vcodec=h264_mediacodec pix_fmt=yuv420p ndk_codec=1 vb=8M acodec=aac ab=%audiobitrate+'k'"/>
  <profile name="MP4-HEVC/H265/AAC (Hardware)" extension="mp4"
   audiobitrates="96,128,160,192,256,384" defaultaudiobitrate="160"
   args="f=mp4 movflags=+faststart vcodec=hevc_mediacodec pix_fmt=nv12 ndk_codec=1 vb=8M acodec=aac ab=%audiobitrate+'k'"/>
  <profile name="WebM-VP9/Opus (Hardware)" extension="webm"
   audiobitrates="96,128,160,192,256" defaultaudiobitrate="160"
   args="f=webm vcodec=vp9_mediacodec pix_fmt=yuv420p ndk_codec=1 vb=6M acodec=opus ab=%audiobitrate+'k'"/>
  <profile name="MP4-MPEG4/AAC (Software)" extension="mp4"
   qualities="1,10" defaultquality="3"
   audiobitrates="96,128,160,192,256" defaultaudiobitrate="160"
   args="f=mp4 movflags=+faststart vcodec=mpeg4 pix_fmt=yuv420p qscale=%quality acodec=aac ab=%audiobitrate+'k'"/>
 </group>
"""
    anchor = '<profiles version="0.1">'
    assert anchor in txt, "profiles.xml anchor missing"
    txt = txt.replace(anchor, anchor + "\n" + block, 1)
    ET.fromstring(txt)
    p.write_text(txt, encoding="utf-8")
    print("Injected Android Hardware (MediaCodec) render presets into", p)
PY
else
    echo "WARNING: $EXPORT_PROFILES not found for preset injection" >&2
fi

# Package kdenlive_render as libkdenlive_render.so so Android extracts it into nativeLibraryDir
mkdir -p "$KDENLIVE_SRC/android-kdenlive/libs/arm64-v8a"
if [[ -f "$KDENLIVE_INSTALL/bin/kdenlive_render" ]]; then
    cp -f "$KDENLIVE_INSTALL/bin/kdenlive_render" "$KDENLIVE_SRC/android-kdenlive/libs/arm64-v8a/libkdenlive_render.so"
fi

# Bundle NDK libomp.so (required by OpenMP-linked Craft/KF6/MLT libs such as kirigami/knewstuff)
LIBOMP_SO="$(find "$ANDROID_NDK_ROOT/toolchains/llvm/prebuilt/linux-x86_64" -path '*/aarch64/libomp.so' | head -n 1 || true)"
if [[ -n "$LIBOMP_SO" ]]; then
    echo "Bundling NDK OpenMP runtime: $LIBOMP_SO"
    cp -f "$LIBOMP_SO" "$KDENLIVE_SRC/android-kdenlive/libs/arm64-v8a/libomp.so"
fi

# Bundle standalone SDLAudioManager.java for MLT's sdl2_audio consumer
if [[ -f "$SDL2_PREFIX/java/org/libsdl/app/SDLAudioManager.java" ]]; then
    mkdir -p "$KDENLIVE_SRC/android-kdenlive/src/org/libsdl/app"
    cp -f "$SDL2_PREFIX/java/org/libsdl/app/SDLAudioManager.java" \
          "$KDENLIVE_SRC/android-kdenlive/src/org/libsdl/app/SDLAudioManager.java"
fi

# Bundle deduplicated Breeze dark icons (.rcc only; drops unused 20MB light bundle)
if [[ -f "$BREEZE_PREFIX/breeze-icons-dark.rcc" ]]; then
    mkdir -p "$KDENLIVE_SRC/android-kdenlive/assets/icons/breeze"
    rm -f "$KDENLIVE_SRC/android-kdenlive/assets/icons/breeze/breeze-icons.rcc"
    cp -f "$BREEZE_PREFIX/breeze-icons-dark.rcc" "$KDENLIVE_SRC/android-kdenlive/assets/icons/breeze/breeze-icons-dark.rcc"
fi

# Collect transitive DT_NEEDED runtime .so deps from CRAFT_ROOT for MLT plugins,
# FFmpeg, KDDW, and Kdenlive (androiddeployqt misses MLT plugin DT_NEEDED such as libxml2_arm64-v8a.so).
echo "=== Collecting transitive runtime libs from CRAFT_ROOT ==="
READELF="$ANDROID_NDK_ROOT/toolchains/llvm/prebuilt/linux-x86_64/bin/llvm-readelf"
python3 - "$READELF" "$CRAFT_ROOT/lib" "$KDENLIVE_SRC/android-kdenlive/libs/arm64-v8a" \
    "$KDENLIVE_INSTALL/bin" "$MLT_PREFIX/lib" "$MLT_PREFIX/lib/mlt-7" \
    "$FFMPEG_PREFIX/lib" "$KDDW_PREFIX/lib" "$KF6_EXTRA_PREFIX/lib" "$SDL2_PREFIX/lib" <<'PY'
from pathlib import Path
import re, shutil, subprocess, sys

readelf, craft_lib, dest_dir = sys.argv[1], Path(sys.argv[2]), Path(sys.argv[3])
roots = [Path(p) for p in sys.argv[4:] if Path(p).is_dir()]
dest_dir.mkdir(parents=True, exist_ok=True)

SYS_LIBS = {
    "libc.so", "libm.so", "libdl.so", "liblog.so", "libandroid.so",
    "libEGL.so", "libGLESv1_CM.so", "libGLESv2.so", "libGLESv3.so",
    "libOpenSLES.so", "libmediandk.so", "libaaudio.so", "libvulkan.so",
    "libz.so", "libjnigraphics.so", "libnativewindow.so", "libcamera2ndk.so",
    "libc++_shared.so", "libOpenMAXAL.so",
}
provided = set()
for r in roots:
    for f in r.glob("*.so"):
        provided.add(f.name)

def needed(path: Path) -> list[str]:
    out = subprocess.check_output([readelf, "-d", str(path)], text=True, stderr=subprocess.DEVNULL)
    return re.findall(r"Shared library: \[([^\]]+)\]", out)

queue = []
seen = set()
for r in roots:
    for f in r.glob("*.so"):
        queue.append(f)
        seen.add(f.resolve())

copied = []
missing = set()
while queue:
    cur = queue.pop()
    try:
        deps = needed(cur)
    except Exception:
        continue
    for d in deps:
        if d in SYS_LIBS or d in provided or d.startswith("libQt6"):
            continue
        if (dest_dir / d).exists():
            continue
        if d in ("libavdevice.so", "libpostproc.so"):
            print(f"NOTE: {cur.name} references optional {d} (skipping non-MediaCodec Craft FFmpeg lib)")
            continue
        cand = craft_lib / d
        if cand.is_file():
            shutil.copy2(cand, dest_dir / d)
            copied.append(d)
            rp = cand.resolve()
            if rp not in seen:
                seen.add(rp)
                queue.append(cand)
        else:
            missing.add(d)

print(f"Copied {len(copied)} transitive Craft libs: {', '.join(sorted(copied))}")
if missing:
    print(f"WARNING: unresolved DT_NEEDED libs (check if androiddeployqt provides): {', '.join(sorted(missing))}")
PY

# Bundle KDE QML import modules (such as org.kde.ki18n) into assets/qml and check paths
echo "=== Bundling KDE QML modules ==="
find "$CRAFT_ROOT" "$KF6_EXTRA_PREFIX" -maxdepth 5 -path '*org/kde/ki18n*' 2>/dev/null | head -n 20 || true
mkdir -p "$KDENLIVE_SRC/android-kdenlive/assets/qml/org/kde"
for qroot in "$CRAFT_ROOT/qml/org/kde" "$KF6_EXTRA_PREFIX/qml/org/kde" "$CRAFT_ROOT/lib/qml/org/kde" "$KF6_EXTRA_PREFIX/lib/qml/org/kde"; do
    if [[ -d "$qroot" ]]; then
        cp -a "$qroot/." "$KDENLIVE_SRC/android-kdenlive/assets/qml/org/kde/"
    fi
done
# Also ensure any QML module plugin .so files found under qml/org/kde are copied to libs/arm64-v8a
# and remove duplicate raw .so copies from assets/ (Android loads .so from nativeLibraryDir).
find "$KDENLIVE_SRC/android-kdenlive/assets/qml/org/kde" -name '*.so' -exec cp -f {} "$KDENLIVE_SRC/android-kdenlive/libs/arm64-v8a/" \; -delete 2>/dev/null || true

# Bundle Breeze icons from Craft if available so editor toolbars render icons cleanly
echo "=== Checking Craft icon themes ==="
ls -la "$CRAFT_ROOT/share/icons" 2>/dev/null || echo "No $CRAFT_ROOT/share/icons directory"
mkdir -p "$KDENLIVE_SRC/android-kdenlive/assets/icons"
if [[ -d "$CRAFT_ROOT/share/icons" ]]; then
    for b in "$CRAFT_ROOT/share/icons"/breeze*; do
        [[ -e "$b" ]] && cp -a "$b" "$KDENLIVE_SRC/android-kdenlive/assets/icons/"
    done
fi
# If Craft only shipped breeze-icons as .rcc or didn't populate share/icons/breeze, fetch theme metadata/SVGs
if [[ ! -d "$KDENLIVE_SRC/android-kdenlive/assets/icons/breeze" ]]; then
    echo "Bundling breeze-icons theme files from KDE v6.33.0..."
    BI_DIR="$WORK_DIR/breeze-icons-src"
    rm -rf "$BI_DIR"
    if git clone --depth=1 --branch v6.33.0 https://invent.kde.org/frameworks/breeze-icons.git "$BI_DIR"; then
        cp -a "$BI_DIR/icons" "$KDENLIVE_SRC/android-kdenlive/assets/icons/breeze"
        [[ -d "$BI_DIR/icons-dark" ]] && cp -a "$BI_DIR/icons-dark" "$KDENLIVE_SRC/android-kdenlive/assets/icons/breeze-dark"
    fi
fi
ls -la "$KDENLIVE_SRC/android-kdenlive/assets/icons" 2>/dev/null || true

# Strip DWARF debug info (keeping symbol tables for readable crash backtraces) from ALL native libs
LLVM_STRIP="$(find "$ANDROID_NDK_ROOT/toolchains/llvm/prebuilt" -name llvm-strip \( -type f -o -type l \) 2>/dev/null | head -n 1 || true)"
strip_so_dir() {
    local d="$1"
    [[ -d "$d" && -n "$LLVM_STRIP" && -x "$LLVM_STRIP" ]] || return 0
    local before after
    before="$(du -sm "$d" | awk '{print $1}')"
    for f in "$d"/*.so; do
        [[ -f "$f" ]] || continue
        chmod u+w "$f" 2>/dev/null || true
        "$LLVM_STRIP" --strip-debug "$f" || echo "NOTE: strip skipped for $f"
    done
    after="$(du -sm "$d" | awk '{print $1}')"
    echo "Stripped $d: ${before}MB -> ${after}MB"
}
echo "=== Stripping DWARF debug info (llvm-strip=${LLVM_STRIP:-<missing>}) ==="
strip_so_dir "$KDENLIVE_SRC/android-kdenlive/libs/arm64-v8a"
for f in "$KDENLIVE_BUILD"/lib/*kdenlive_arm64-v8a.so "$KDENLIVE_INSTALL"/bin/*kdenlive_arm64-v8a.so; do
    [[ -f "$f" && -n "$LLVM_STRIP" && -x "$LLVM_STRIP" ]] && { chmod u+w "$f" 2>/dev/null || true; "$LLVM_STRIP" --strip-debug "$f" || true; }
done

echo "=== Package APK via Qt androiddeployqt / Gradle ==="
cmake --build "$KDENLIVE_BUILD" --target kdenlive_prepare_apk_dir
# Ensure androiddeployqt's qmlimportscanner searches Craft + KF6 extra QML directories (org.kde.ki18n, etc.)
DEPLOY_JSON="$KDENLIVE_BUILD/src/android-kdenlive-deployment-settings.json"
if [[ -f "$DEPLOY_JSON" ]]; then
    python3 - "$DEPLOY_JSON" "$CRAFT_ROOT/qml" "$KF6_EXTRA_PREFIX/qml" "$CRAFT_ROOT/lib/qml" "$KF6_EXTRA_PREFIX/lib/qml" <<'PY'
from pathlib import Path
import json, sys
p = Path(sys.argv[1])
data = json.loads(p.read_text(encoding="utf-8"))
cur = [x for x in data.get("qml-import-paths", "").split(",") if x]
for d in sys.argv[2:]:
    if Path(d).is_dir() and d not in cur:
        cur.append(d)
data["qml-import-paths"] = ",".join(cur)
p.write_text(json.dumps(data, indent=3), encoding="utf-8")
print("Updated qml-import-paths:", data["qml-import-paths"])
PY
fi
if [[ ! -f "$KDENLIVE_BUILD/src/android-build/libs/arm64-v8a/libkdenlive_arm64-v8a.so" ]]; then
    FOUND_BIN="$(find "$KDENLIVE_BUILD" "$KDENLIVE_INSTALL" -name '*kdenlive_arm64-v8a.so' | head -n 1 || true)"
    if [[ -n "$FOUND_BIN" ]]; then
        echo "Copying $FOUND_BIN -> $KDENLIVE_BUILD/src/android-build/libs/arm64-v8a/libkdenlive_arm64-v8a.so"
        mkdir -p "$KDENLIVE_BUILD/src/android-build/libs/arm64-v8a"
        cp -f "$FOUND_BIN" "$KDENLIVE_BUILD/src/android-build/libs/arm64-v8a/libkdenlive_arm64-v8a.so"
    fi
fi
strip_so_dir "$KDENLIVE_BUILD/src/android-build/libs/arm64-v8a"
# Copy any missing Craft libs referenced by androiddeployqt-deployed QML plugin .so files
for extra_lib in libKF6ConfigQml_arm64-v8a.so libKF6I18nLocaleData_arm64-v8a.so; do
    if [[ ! -f "$KDENLIVE_BUILD/src/android-build/libs/arm64-v8a/$extra_lib" && -f "$CRAFT_ROOT/lib/$extra_lib" ]]; then
        cp -f "$CRAFT_ROOT/lib/$extra_lib" "$KDENLIVE_BUILD/src/android-build/libs/arm64-v8a/$extra_lib"
        if [[ -n "$LLVM_STRIP" && -x "$LLVM_STRIP" ]]; then
            chmod u+w "$KDENLIVE_BUILD/src/android-build/libs/arm64-v8a/$extra_lib" 2>/dev/null || true
            "$LLVM_STRIP" --strip-debug "$KDENLIVE_BUILD/src/android-build/libs/arm64-v8a/$extra_lib" || true
        fi
        echo "Bundled missing QML plugin dep: $extra_lib"
    fi
done
echo "=== Patching QtWindowInsetsController to prevent system bars flashing on clicks/keys ==="
python3 - "$CRAFT_ROOT" "$KDENLIVE_BUILD/src/android-build" "$KDENLIVE_SRC/android-kdenlive" "$ADAPTER/android/overrides/QtWindowInsetsController.java" <<'PY'
from pathlib import Path
import os, re, shutil, sys, zipfile

craft_root = Path(sys.argv[1])
android_build = Path(sys.argv[2])
android_kdenlive = Path(sys.argv[3])
override_java = Path(sys.argv[4])

roots = [r for r in (craft_root, android_build, Path("/home/user"), Path("/opt")) if r.is_dir()]
java_hits = []
seen = set()
for r in (craft_root, android_build):
    if r.is_dir():
        for f in r.rglob("QtWindowInsetsController.java"):
            rp = f.resolve()
            if rp not in seen:
                seen.add(rp)
                java_hits.append(f)

guard = """        if (com.anything.kdenlive.KdenliveActivity.isImmersiveEnabled())
            return;
"""
pat = re.compile(r"(static\s+void\s+(?:showNormal|showExpanded)\s*\(\s*Activity\s+\w+\s*\)\s*\{\s*\n)")

if java_hits:
    for f in java_hits:
        txt = f.read_text(encoding="utf-8")
        if "KdenliveActivity.isImmersiveEnabled()" in txt:
            print("Already patched java:", f)
            continue
        new_txt, n = pat.subn(lambda m: m.group(1) + guard, txt)
        if n < 2:
            raise SystemExit(f"ERROR: Expected >=2 showNormal/showExpanded matches in {f}, got {n}")
        f.write_text(new_txt, encoding="utf-8")
        print(f"Patched java {f} ({n} methods)")
else:
    if not override_java.is_file():
        raise SystemExit(f"ERROR: Missing override file {override_java}")
    jar_hits = []
    search_dirs = [craft_root / "jar", craft_root / "lib", android_build / "libs"]
    for d in search_dirs:
        if not d.is_dir():
            continue
        for j in sorted(d.rglob("*.jar")):
            try:
                with zipfile.ZipFile(j, "r") as zf:
                    matches = [n for n in zf.namelist() if n.startswith("org/qtproject/qt/android/QtWindowInsetsController") and n.endswith(".class")]
                    if matches:
                        jar_hits.append((j, matches))
            except Exception as e:
                print(f"NOTE: skipping jar {j}: {e}")
    if not jar_hits:
        # Print available jars for fast diagnosis
        jars = [str(j) for d in search_dirs if d.is_dir() for j in sorted(d.rglob("*.jar"))]
        raise SystemExit(f"ERROR: QtWindowInsetsController not found as .java or in jars! Scanned jars: {jars[:40]}")
    for j, matches in jar_hits:
        tmp = j.with_suffix(".jar.tmp")
        with zipfile.ZipFile(j, "r") as zin, zipfile.ZipFile(tmp, "w", compression=zipfile.ZIP_DEFLATED) as zout:
            drop = set(matches)
            for info in zin.infolist():
                if info.filename in drop:
                    continue
                zout.writestr(info, zin.read(info.filename))
        os.replace(tmp, j)
        print(f"Stripped {len(matches)} class(es) from {j}: {', '.join(matches)}")
    # Install patched QtWindowInsetsController.java into both android-kdenlive and android-build src trees.
    for dst_root in (android_kdenlive, android_build):
        dst = dst_root / "src/org/qtproject/qt/android/QtWindowInsetsController.java"
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(override_java, dst)
        print("Installed patched override:", dst)
PY
cmake --build "$KDENLIVE_BUILD" --target kdenlive_make_apk || \
    cmake --build "$KDENLIVE_BUILD" --target apk || {
        echo "=== Deployment settings ===" >&2
        cat "$KDENLIVE_BUILD/src/android-kdenlive-deployment-settings.json" >&2 || true
        echo "=== Available APK/deploy targets ===" >&2
        cmake --build "$KDENLIVE_BUILD" --target help | grep -iE "apk|deploy|aab|android" >&2 || true
        exit 1
    }

APK_FOUND="$(find "$KDENLIVE_BUILD" -name '*-release-unsigned.apk' -o -name 'kdenlive.apk' -o -name '*-release.apk' -o -name '*.apk' | head -n 1 || true)"
[[ -n "$APK_FOUND" && -f "$APK_FOUND" ]] || { echo "ERROR: No APK produced by Qt/Gradle build" >&2; exit 1; }
echo "Packaging APK source: $APK_FOUND"

# Align & v1/v2/v3 sign using SDK build-tools
BUILD_TOOLS="$ANDROID_HOME/build-tools/36.0.0"
ALIGNED="$WORK_DIR/kdenlive-aligned.apk"
SIGNED="$OUT_DIR/kdenlive-arm64-v8a.apk"
"$BUILD_TOOLS/zipalign" -f -p 4 "$APK_FOUND" "$ALIGNED"
"$BUILD_TOOLS/apksigner" sign \
    --ks "$KEYSTORE" \
    --ks-key-alias "$KEY_ALIAS" \
    --ks-pass "pass:$KEY_PASS" \
    --key-pass "pass:$KEY_PASS" \
    --v1-signing-enabled true \
    --v2-signing-enabled true \
    --v3-signing-enabled true \
    --out "$SIGNED" "$ALIGNED"

"$BUILD_TOOLS/apksigner" verify --verbose --min-sdk-version 24 "$SIGNED"
"$BUILD_TOOLS/aapt2" dump badging "$SIGNED" | head -n 30 || true
echo "=== APK bundled native/MLT verification ==="
unzip -l "$SIGNED" | grep -E "libkdenlive|lib_mltplugin_|libmelt\.so|libffmpeg\.so|libffprobe\.so|libffplay\.so|libass\.so|libfribidi\.so|libavcodec\.so|libkddockwidgets|libxml2|libomp\.so|assets/mlt-7/profiles/hdv_1080_25p" | head -n 100 || true
echo "Frei0r plugin count in APK: $(unzip -l "$SIGNED" | grep -c 'lib_frei0r_.*\.so' || true)"
echo "=== Verify MediaCodec HW codecs & full DT_NEEDED closure inside APK ==="
VERIFY_DIR="$WORK_DIR/apk-verify"
rm -rf "$VERIFY_DIR" && mkdir -p "$VERIFY_DIR"
unzip -q -o "$SIGNED" "lib/arm64-v8a/*.so" -d "$VERIFY_DIR"
python3 - "$READELF" "$VERIFY_DIR/lib/arm64-v8a" <<'PY'
from pathlib import Path
import re, subprocess, sys

readelf, libdir = sys.argv[1], Path(sys.argv[2])
avcodec = libdir / "libavcodec.so"
data = avcodec.read_bytes()
hits = sorted(set(m.decode() for m in re.findall(rb"(?:h264|hevc|vp8|vp9|av1)_mediacodec", data)))
if not hits:
    raise SystemExit("ERROR: Bundled libavcodec.so does NOT contain MediaCodec HW codecs!")
print("PASS: Bundled libavcodec.so exposes MediaCodec HW codecs:", ", ".join(hits))

SYS = {
    "libc.so", "libm.so", "libdl.so", "liblog.so", "libandroid.so",
    "libEGL.so", "libGLESv1_CM.so", "libGLESv2.so", "libGLESv3.so",
    "libOpenSLES.so", "libmediandk.so", "libaaudio.so", "libvulkan.so",
    "libz.so", "libjnigraphics.so", "libnativewindow.so", "libcamera2ndk.so",
    "libOpenMAXAL.so", "libstdc++.so",
}
present = {f.name for f in libdir.glob("*.so")}
missing = {}
for so in sorted(libdir.glob("*.so")):
    try:
        out = subprocess.check_output([readelf, "-d", str(so)], text=True, stderr=subprocess.DEVNULL)
    except Exception:
        continue
    for dep in re.findall(r"Shared library: \[([^\]]+)\]", out):
        if dep not in SYS and dep not in present:
            missing.setdefault(dep, []).append(so.name)
if missing:
    print("WARNING: unresolved DT_NEEDED inside APK:")
    for dep, refs in sorted(missing.items()):
        print(f"  {dep} <- {', '.join(refs[:5])}")
    for critical in ("libavdevice.so", "libpostproc.so", "libxml2_arm64-v8a.so", "libomp.so"):
        if critical in missing:
            raise SystemExit(f"ERROR: critical missing DT_NEEDED in APK: {critical}")
else:
    print(f"PASS: 100% DT_NEEDED closure verified across {len(present)} bundled arm64-v8a .so files!")
PY
echo "=== APK QML org.kde.ki18n verification ==="
unzip -l "$SIGNED" | grep -iE "ki18n|qml/org/kde" | head -n 30 || true
echo "SUCCESS: $SIGNED ($(du -h "$SIGNED" | cut -f1))"
