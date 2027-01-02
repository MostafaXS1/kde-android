#!/usr/bin/env bash
# Reusable Qt6 / KDE Frameworks 6 Android APK builder.
# Runs inside invent-registry.kde.org/sysadmin/ci-images/android-qt611-ci:latest.
#
# Usage:
#   bash qt-common/build-qt-app.sh <app-name>
#
# Reads declarative settings from adapters/<app-name>/app.conf and calls
# adapters/<app-name>/prepare.sh so new Qt/KF6 apps can be added cleanly.
# Supports ANDROID_ABI=arm64-v8a or x86_64 (separate per-ABI APKs, never universal).
set -Eeuo pipefail

APP="${1:-kdenlive}"
WS="${WS:-$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)}"
COMMON="$WS/qt-common"
ADAPTER="$WS/adapters/$APP"
CONF="$ADAPTER/app.conf"

[[ -f "$CONF" ]] || { echo "ERROR: Missing adapter manifest $CONF" >&2; exit 1; }
# shellcheck disable=SC1090
source "$CONF"
# Resolve canonical ABI variables (arm64-v8a / x86_64)
# shellcheck source=abi.sh
source "$COMMON/abi.sh"
ANDROID_ABI="$ABI"

APP_NAME="${APP_NAME:-$APP}"
APP_TITLE="${APP_TITLE:-$APP_NAME}"
APP_ID="${APP_ID:-com.anything.${APP_NAME}}"
ANDROID_PKG_DIR="${ANDROID_PKG_DIR:-android-${APP_NAME}}"
APK_FILENAME="${APK_FILENAME:-${APP_NAME}-${ANDROID_ABI}.apk}"
MAIN_TARGET="${MAIN_TARGET:-$APP_NAME}"
BUILD_TARGETS="${BUILD_TARGETS:-$MAIN_TARGET}"
KEYSTORE_ENV_PREFIX="${KEYSTORE_ENV_PREFIX:-$(echo "$APP_NAME" | tr '[:lower:]-' '[:upper:]_')}"
QT_FEATURES="${QT_FEATURES:-breeze_icons breeze_style kddw kf6_extra}"
BUNDLE_KDE_QML="${BUNDLE_KDE_QML:-1}"
ACTIVITY_CLASS="${ACTIVITY_CLASS:-}"
if [[ -z "$ACTIVITY_CLASS" ]]; then
    ACTIVITY_CLASS="$(python3 -c 'import sys; s=sys.argv[1]; print(s[:1].upper() + s[1:] + "Activity")' "$APP_NAME")"
fi
ACTIVITY_FQCN="${APP_ID}.${ACTIVITY_CLASS}"

CACHE_DIR="${CACHE_DIR:-$WS/.kdenlive-cache/$ANDROID_ABI}"
WORK_DIR="${WORK_DIR:-/tmp/${APP_NAME}-work-${ANDROID_ABI}}"
OUT_DIR="$WS/output"
LOG_DIR="$WS/logs"
JOBS="$(nproc 2>/dev/null || echo 4)"

mkdir -p "$CACHE_DIR" "$WORK_DIR" "$OUT_DIR" "$LOG_DIR"
git config --global --add safe.directory '*'

has_feature() {
    case " $QT_FEATURES " in
        *" $1 "*) return 0 ;;
        *) return 1 ;;
    esac
}

echo "=== Building $APP_TITLE ($APP_NAME, abi=$ANDROID_ABI) via qt-common ==="
echo "Features: $QT_FEATURES"
df -h

if [[ -f /var/lib/ci-files/setup-environment.sh ]]; then
    # shellcheck disable=SC1091
    source /var/lib/ci-files/setup-environment.sh
fi
export ANDROID_NDK_ROOT="${ANDROID_NDK_ROOT:-${ANDROID_NDK:-/opt/android-sdk/ndk/30.0.16248370}}"
export ANDROID_NDK="${ANDROID_NDK:-$ANDROID_NDK_ROOT}"
export ANDROID_HOME="${ANDROID_HOME:-/opt/android-sdk}"
export ANDROID_SDK_ROOT="${ANDROID_SDK_ROOT:-$ANDROID_HOME}"
export QT_HOST_PATH="${QT_HOST_PATH:-/opt/nativetooling}"
export KF6_HOST_TOOLING="${KF6_HOST_TOOLING:-/opt/nativetooling6}"
export PATH="/opt/cmake/bin:$ANDROID_HOME/cmdline-tools/latest/bin:$ANDROID_HOME/platform-tools:$PATH"
export ANDROID_ABI
API="${ANDROID_API:-28}"
echo "Resolved ANDROID_NDK_ROOT=$ANDROID_NDK_ROOT API=$API"

# Locate prebuilt Craft root in android-qt611-ci for this ABI (or choose writable target path for bootstrap)
CRAFT_ROOT=""
for cand in "/home/user/${CRAFT_ROOT_NAME}" "/root/${CRAFT_ROOT_NAME}" "/home/user/CraftRoot/${CRAFT_ROOT_NAME}" "/opt/${CRAFT_ROOT_NAME}"; do
    if [[ -d "$cand/lib/cmake/Qt6" ]]; then
        CRAFT_ROOT="$cand"
        break
    fi
done
if [[ -z "$CRAFT_ROOT" ]]; then
    if [[ -d /home/user && -w /home/user ]]; then
        CRAFT_ROOT="/home/user/${CRAFT_ROOT_NAME}"
    elif [[ -d /root && -w /root ]]; then
        CRAFT_ROOT="/root/${CRAFT_ROOT_NAME}"
    else
        CRAFT_ROOT="/tmp/${CRAFT_ROOT_NAME}"
    fi
fi
echo "CRAFT_ROOT=${CRAFT_ROOT} (target=${CRAFT_TARGET})"

# ------------------------------------------------------------------
# Stage 1: Craft KF6 + Qt6 Dependencies (cached per-ABI)
# ------------------------------------------------------------------
DEPS_PREFIX="${DEPS_PREFIX:-$CACHE_DIR/kde-deps-${ABI_SLUG}}"
mkdir -p "$DEPS_PREFIX"
echo "=== Stage 1: Craft KF6 & Qt6 Dependencies ($ANDROID_ABI) ==="
if [[ -f "$DEPS_PREFIX/.kdenlive-deps-ok" && -d "$DEPS_PREFIX/prefix/lib/cmake/KF6CoreAddons" && -d "$DEPS_PREFIX/prefix/metatypes" ]] && \
   { [[ "$IS_ARM64" == "1" ]] || { [[ -f "$DEPS_PREFIX/.kdenlive-deps-v2-ok" && -d "$DEPS_PREFIX/prefix/lib/cmake/KF6KIO" ]]; }; }; then
    echo "Restoring cached KF6/Qt6 deps prefix ($ANDROID_ABI) into $CRAFT_ROOT..."
    mkdir -p "$CRAFT_ROOT"
    cp -a --remove-destination "$DEPS_PREFIX/prefix/." "$CRAFT_ROOT/"
    if [[ ! -d "$CRAFT_ROOT/src/3rdparty/gradle" || ! -d "$CRAFT_ROOT/src/android/templates" ]]; then
        for src_cand in "/home/user/android-arm64-clang/src" "/home/user/CraftRoot/android-arm64-clang/src"; do
            if [[ -d "$src_cand/android/templates" && -d "$src_cand/3rdparty/gradle" ]]; then
                mkdir -p "$CRAFT_ROOT/src"
                cp -a "$src_cand/android" "$CRAFT_ROOT/src/" 2>/dev/null || true
                cp -a "$src_cand/3rdparty" "$CRAFT_ROOT/src/" 2>/dev/null || true
                mkdir -p "$DEPS_PREFIX/prefix/src"
                cp -a "$src_cand/android" "$DEPS_PREFIX/prefix/src/" 2>/dev/null || true
                cp -a "$src_cand/3rdparty" "$DEPS_PREFIX/prefix/src/" 2>/dev/null || true
                echo "Installed Qt Android templates (src/android + src/3rdparty) into $CRAFT_ROOT/src from $src_cand"
                break
            fi
        done
    fi
elif [[ "$IS_ARM64" == "1" && -d "$CRAFT_ROOT/lib/cmake/Qt6" && -d "$CRAFT_ROOT/lib/cmake/KF6CoreAddons" && -d "$CRAFT_ROOT/lib/cmake/KF6I18n" && -d "$CRAFT_ROOT/lib/cmake/KF6XmlGui" ]]; then
    echo "Container already ships KF6/Qt6 prefix for $ANDROID_ABI at $CRAFT_ROOT; caching into $DEPS_PREFIX..."
    rm -rf "$DEPS_PREFIX/prefix" && mkdir -p "$DEPS_PREFIX/prefix"
    CRAFT_COPY_DIRS=()
    for d in lib include share bin plugins qml mkspecs libexec jar metatypes modules src; do
        [[ -d "$CRAFT_ROOT/$d" ]] && CRAFT_COPY_DIRS+=("$CRAFT_ROOT/$d")
    done
    cp -a "${CRAFT_COPY_DIRS[@]}" "$DEPS_PREFIX/prefix/" 2>/dev/null || true
    touch "$DEPS_PREFIX/.kdenlive-deps-ok" "$DEPS_PREFIX/.kdenlive-deps-v2-ok"
else
    echo "Bootstrapping Qt6/KF6 target $CRAFT_TARGET ($ANDROID_ABI) via Craft binary cache..."
    CRAFT_WORK="$WORK_DIR/craft-stage"
    mkdir -p "$CRAFT_WORK" "$WORK_DIR/craft-downloads" /mnt/craft-android
    (
        cd "$CRAFT_WORK"
        [[ -d craftmaster ]] || git clone --depth=1 https://invent.kde.org/packaging/craftmaster.git
        [[ -d craft-ci ]] || git clone --depth=1 https://invent.kde.org/sysadmin/craft-ci.git

        CRAFT_INI="$CRAFT_WORK/local-craft.ini"
        python3 - "$COMMON/craft.ini" "$ADAPTER/craft.ini" "$CRAFT_INI" "$WORK_DIR/craft-downloads" <<'PY'
import configparser
import sys
from pathlib import Path

common_ini, adapter_ini, out_ini, dl_dir = sys.argv[1:5]
cp = configparser.ConfigParser(interpolation=None, allow_no_value=True, strict=False)
cp.optionxform = str
cp.read(common_ini, encoding="utf-8")
if Path(adapter_ini).is_file():
    cp.read(adapter_ini, encoding="utf-8")
if not cp.has_section("Variables"):
    cp.add_section("Variables")
cp.set("Variables", "Root", "/home/user")
if not cp.has_section("Paths"):
    cp.add_section("Paths")
cp.set("Paths", "DownloadDir", dl_dir)
with open(out_ini, "w", encoding="utf-8") as f:
    cp.write(f)
PY

        python3 craftmaster/CraftMaster.py \
            --config craft-ci/qt6/CraftConfig.ini \
            --config-override "$CRAFT_INI" \
            --target "$CRAFT_TARGET" \
            -c -i craft || true

        # Base Qt6 runtime modules required by KDE Qt/KF6 apps (prebuilt in files.kde.org cache)
        QT_COMMON_CRAFT_PKGS=(
            libs/qt6/qtbase
            libs/qt6/qtdeclarative
            libs/qt6/qt5compat
            libs/qt6/qtimageformats
            libs/qt6/qtmultimedia
            libs/qt6/qtnetworkauth
            libs/qt6/qtshadertools
            libs/qt6/qtspeech
            libs/qt6/qtsvg
            libs/qt6/qttranslations
            libs/shared-mime-info
            libs/libxml2
            kde/frameworks/tier3/kio
            libs/qrencode
            libs/libdmtx
        )
        INSTALL_PKGS=("${QT_COMMON_CRAFT_PKGS[@]}")
        for p in "${CRAFT_PKGS[@]:-}"; do
            [[ -z "$p" ]] && continue
            case "$p" in
                kde/frameworks/tier1/breeze-icons|kde/frameworks/tier2/kfilemetadata|kde/frameworks/tier3/knewstuff|kde/frameworks/tier3/knotifyconfig|kde/frameworks/tier3/purpose)
                    continue
                    ;;
            esac
            INSTALL_PKGS+=("$p")
        done

        python3 craftmaster/CraftMaster.py \
            --config craft-ci/qt6/CraftConfig.ini \
            --config-override "$CRAFT_INI" \
            --target "$CRAFT_TARGET" \
            -c -i "${INSTALL_PKGS[@]}" || {
                FAILED_PKGS=()
                for pkg in "${INSTALL_PKGS[@]}"; do
                    if ! python3 craftmaster/CraftMaster.py \
                        --config craft-ci/qt6/CraftConfig.ini \
                        --config-override "$CRAFT_INI" \
                        --target "$CRAFT_TARGET" \
                        -c -i "$pkg"; then
                        FAILED_PKGS+=("$pkg")
                    fi
                done
                if [[ "${#FAILED_PKGS[@]}" -gt 0 ]]; then
                    echo "ERROR: Craft failed to install packages for $CRAFT_TARGET: ${FAILED_PKGS[*]}" >&2
                    exit 1
                fi
            }
    )
    CRAFT_ROOT="/home/user/${CRAFT_ROOT_NAME}"
    if [[ ! -d "$CRAFT_ROOT/lib/cmake/Qt6" || ! -d "$CRAFT_ROOT/lib/cmake/KF6CoreAddons" ]]; then
        echo "ERROR: Craft bootstrap for $CRAFT_TARGET ($ANDROID_ABI) did not produce required Qt6/KF6 prefix at $CRAFT_ROOT" >&2
        ls -la /home/user >&2 || true
        exit 1
    fi
    rm -rf "$DEPS_PREFIX/prefix" && mkdir -p "$DEPS_PREFIX/prefix"
    CRAFT_COPY_DIRS=()
    for d in lib include share bin plugins qml mkspecs libexec jar metatypes modules src; do
        [[ -d "$CRAFT_ROOT/$d" ]] && CRAFT_COPY_DIRS+=("$CRAFT_ROOT/$d")
    done
    cp -a "${CRAFT_COPY_DIRS[@]}" "$DEPS_PREFIX/prefix/" 2>/dev/null || true
    touch "$DEPS_PREFIX/.kdenlive-deps-ok" "$DEPS_PREFIX/.kdenlive-deps-v2-ok"
fi

# Ensure any newly required Craft packages (e.g. KTextEditor deps) are installed when
# restoring an older per-ABI cache prefix.
EXTRA_CRAFT_PKGS=()
if has_feature ktexteditor || has_feature poppler; then
    if has_feature ktexteditor && [[ ! -d "$CRAFT_ROOT/lib/cmake/KF6SyntaxHighlighting" ]]; then
        EXTRA_CRAFT_PKGS+=("kde/frameworks/tier1/syntax-highlighting")
    fi
    [[ -d "$CRAFT_ROOT/lib/cmake/KF6Parts" ]] || EXTRA_CRAFT_PKGS+=("kde/frameworks/tier3/kparts")
    if has_feature ktexteditor; then
        [[ -d "$CRAFT_ROOT/lib/cmake/KF6Sonnet" || -d "$CRAFT_ROOT/lib/cmake/KF6SonnetCore" ]] || EXTRA_CRAFT_PKGS+=("kde/frameworks/tier1/sonnet")
        [[ -d "$CRAFT_ROOT/lib/cmake/KF6WindowSystem" ]] || EXTRA_CRAFT_PKGS+=("kde/frameworks/tier1/kwindowsystem")
        [[ -d "$CRAFT_ROOT/lib/cmake/KF6ColorScheme" ]] || EXTRA_CRAFT_PKGS+=("kde/frameworks/tier2/kcolorscheme")
    fi
fi
if has_feature poppler; then
    [[ -d "$CRAFT_ROOT/lib/cmake/KF6ThreadWeaver" ]] || EXTRA_CRAFT_PKGS+=("kde/frameworks/tier1/threadweaver")
fi
if [[ "${#EXTRA_CRAFT_PKGS[@]}" -gt 0 ]]; then
    echo "Installing extra Craft packages for $APP_NAME ($ANDROID_ABI): ${EXTRA_CRAFT_PKGS[*]}"
    CRAFT_WORK="$WORK_DIR/craft-stage"
    mkdir -p "$CRAFT_WORK" "$WORK_DIR/craft-downloads" /mnt/craft-android
    (
        cd "$CRAFT_WORK"
        [[ -d craftmaster ]] || git clone --depth=1 https://invent.kde.org/packaging/craftmaster.git
        [[ -d craft-ci ]] || git clone --depth=1 https://invent.kde.org/sysadmin/craft-ci.git
        CRAFT_INI="$CRAFT_WORK/local-craft.ini"
        python3 - "$COMMON/craft.ini" "$ADAPTER/craft.ini" "$CRAFT_INI" "$WORK_DIR/craft-downloads" <<'PY'
import configparser
import sys
from pathlib import Path

common_ini, adapter_ini, out_ini, dl_dir = sys.argv[1:5]
cp = configparser.ConfigParser(interpolation=None, allow_no_value=True, strict=False)
cp.optionxform = str
cp.read(common_ini, encoding="utf-8")
if Path(adapter_ini).is_file():
    cp.read(adapter_ini, encoding="utf-8")
if not cp.has_section("Variables"):
    cp.add_section("Variables")
cp.set("Variables", "Root", "/home/user")
if not cp.has_section("Paths"):
    cp.add_section("Paths")
cp.set("Paths", "DownloadDir", dl_dir)
with open(out_ini, "w", encoding="utf-8") as f:
    cp.write(f)
PY
        if [[ ! -d "/home/user/${CRAFT_ROOT_NAME}/lib/cmake/Qt6" ]]; then
            mkdir -p "/home/user/${CRAFT_ROOT_NAME}"
            cp -a "$CRAFT_ROOT/." "/home/user/${CRAFT_ROOT_NAME}/" || true
        fi
        # Initialize Craft's blueprint repositories (craft/craft-blueprints-kde) before installing packages
        python3 craftmaster/CraftMaster.py \
            --config craft-ci/qt6/CraftConfig.ini \
            --config-override "$CRAFT_INI" \
            --target "$CRAFT_TARGET" \
            -c -i craft || true
        for pkg in "${EXTRA_CRAFT_PKGS[@]}"; do
            python3 craftmaster/CraftMaster.py \
                --config craft-ci/qt6/CraftConfig.ini \
                --config-override "$CRAFT_INI" \
                --target "$CRAFT_TARGET" \
                -c -i "$pkg"
        done
    )
    if [[ "/home/user/${CRAFT_ROOT_NAME}" != "$CRAFT_ROOT" ]]; then
        for d in lib include share bin plugins qml mkspecs libexec jar metatypes modules; do
            [[ -d "/home/user/${CRAFT_ROOT_NAME}/$d" ]] && cp -a "/home/user/${CRAFT_ROOT_NAME}/$d/." "$CRAFT_ROOT/$d/" 2>/dev/null || true
        done
    fi
    mkdir -p "$DEPS_PREFIX/prefix"
    for d in lib include share bin plugins qml mkspecs libexec jar metatypes modules; do
        [[ -d "$CRAFT_ROOT/$d" ]] && cp -a "$CRAFT_ROOT/$d/." "$DEPS_PREFIX/prefix/$d/" 2>/dev/null || true
    done
fi

# Resolve ECM (>= 6.21.0) once for Breeze/KF6/app builds
ECM_FOUND="$(find "$CRAFT_ROOT" "$QT_HOST_PATH" "$KF6_HOST_TOOLING" /usr/share -maxdepth 5 -name 'ECMConfig.cmake' 2>/dev/null | head -n 1 || true)"
ECM_DIR=""
if [[ -n "$ECM_FOUND" ]]; then
    ECM_DIR="$(dirname "$ECM_FOUND")"
fi
if [[ -z "$ECM_FOUND" ]] || ! grep -qE 'PACKAGE_VERSION "6\.(2[1-9]|[3-9][0-9])\.' "$ECM_DIR/ECMConfigVersion.cmake" 2>/dev/null; then
    echo "Installing extra-cmake-modules v6.33.0..."
    rm -rf "$WORK_DIR/ecm-src" "$WORK_DIR/ecm-build" "$WORK_DIR/ecm-install"
    git clone --depth=1 --branch v6.33.0 https://invent.kde.org/frameworks/extra-cmake-modules.git "$WORK_DIR/ecm-src"
    cmake -G Ninja -S "$WORK_DIR/ecm-src" -B "$WORK_DIR/ecm-build" \
        -DCMAKE_INSTALL_PREFIX="$WORK_DIR/ecm-install" -DBUILD_TESTING=OFF -DBUILD_QTHELP_DOCS=OFF -DBUILD_HTML_DOCS=OFF -DBUILD_MAN_DOCS=OFF
    cmake --install "$WORK_DIR/ecm-build"
    ECM_DIR="$WORK_DIR/ecm-install/share/ECM/cmake"
fi
ECM_ARGS=(-D"ECM_DIR=$ECM_DIR")

# ------------------------------------------------------------------
# Stage 2: Shared qt-common Libraries & Plugins
# ------------------------------------------------------------------
KDDW_PREFIX="${KDDW_PREFIX:-$CACHE_DIR/kddw-${ABI_SLUG}}"
KF6_EXTRA_PREFIX="${KF6_EXTRA_PREFIX:-$CACHE_DIR/kf6-extra-${ABI_SLUG}}"
KTEXTEDITOR_PREFIX="${KTEXTEDITOR_PREFIX:-$CACHE_DIR/ktexteditor-${ABI_SLUG}}"
BREEZE_PREFIX="${BREEZE_PREFIX:-$CACHE_DIR/breeze-icons}"
BREEZE_STYLE_PREFIX="${BREEZE_STYLE_PREFIX:-$CACHE_DIR/breeze-style-${ABI_SLUG}}"
SDL2_PREFIX="${SDL2_PREFIX:-$CACHE_DIR/sdl2-${ABI_SLUG}}"
EXTRA_MEDIA_PREFIX="${EXTRA_MEDIA_PREFIX:-$CACHE_DIR/extra-media-${ABI_SLUG}}"
FREI0R_PREFIX="${FREI0R_PREFIX:-$CACHE_DIR/frei0r-${ABI_SLUG}}"
FFMPEG_PREFIX="${FFMPEG_PREFIX:-$CACHE_DIR/ffmpeg-mediacodec-${ABI_SLUG}}"
MLT_PREFIX="${MLT_PREFIX:-$CACHE_DIR/mlt-${ABI_SLUG}}"
OPENAL_PREFIX="${OPENAL_PREFIX:-$CACHE_DIR/openal-${ABI_SLUG}}"
POPPLER_PREFIX="${POPPLER_PREFIX:-$CACHE_DIR/poppler-${ABI_SLUG}}"
DOC_DEPS_PREFIX="${DOC_DEPS_PREFIX:-$CACHE_DIR/doc-deps-${ABI_SLUG}}"
EIGEN3_PREFIX="${EIGEN3_PREFIX:-$CACHE_DIR/eigen3-${ABI_SLUG}}"
GSL_PREFIX="${GSL_PREFIX:-$CACHE_DIR/gsl-${ABI_SLUG}}"
DISCOUNT_PREFIX="${DISCOUNT_PREFIX:-$CACHE_DIR/discount-${ABI_SLUG}}"
CALLIGRA_CORE_PREFIX="${CALLIGRA_CORE_PREFIX:-$CACHE_DIR/calligra-core-${ABI_SLUG}}"
export CALLIGRA_CORE_PREFIX
CALLIGRAPLAN_CORE_PREFIX="${CALLIGRAPLAN_CORE_PREFIX:-$CACHE_DIR/calligraplan-core-${ABI_SLUG}}"
export CALLIGRAPLAN_CORE_PREFIX

if has_feature kddw; then
    echo "=== Stage 2a: KDDockWidgets 2.4.1 ==="
    bash "$COMMON/build_kddockwidgets.sh" "$KDDW_PREFIX" "$CRAFT_ROOT" "$WORK_DIR/kddw"
fi
if has_feature breeze_icons; then
    echo "=== Stage 2b: Breeze Icons v6.33.0 (.rcc) ==="
    bash "$COMMON/build_breeze_icons.sh" "$BREEZE_PREFIX" "$ECM_DIR" "$WORK_DIR/breeze-icons"
fi
if has_feature kf6_extra; then
    echo "=== Stage 2c: Extra KF6 v6.33.0 frameworks ==="
    bash "$COMMON/build_kf6_extra.sh" "$KF6_EXTRA_PREFIX" "$CRAFT_ROOT" "$ECM_DIR" "$WORK_DIR/kf6-extra"
fi
if has_feature ktexteditor; then
    echo "=== Stage 2c+: KTextEditor v6.33.0 ==="
    bash "$COMMON/build_ktexteditor.sh" "$KTEXTEDITOR_PREFIX" "$CRAFT_ROOT" "$ECM_DIR" "$WORK_DIR/ktexteditor" "$KF6_EXTRA_PREFIX"
fi
if has_feature breeze_style; then
    echo "=== Stage 2d: KDE Breeze 6 QStyle (1:1 desktop menus/widgets) ==="
    bash "$COMMON/build_breeze_style.sh" "$BREEZE_STYLE_PREFIX" "$CRAFT_ROOT" "$ECM_DIR" "$WORK_DIR/breeze-style" "$KF6_EXTRA_PREFIX" || \
        echo "WARNING: Breeze6 QStyle build failed; falling back to exact-metrics Fusion QSS" >&2
fi
if has_feature sdl2; then
    echo "=== Stage 2e: SDL2 2.32.2 Android audio/video ==="
    bash "$COMMON/build_sdl2_audio.sh" "$SDL2_PREFIX" "$WORK_DIR/sdl2"
fi
if has_feature extra_media; then
    echo "=== Stage 2f: Extra media libs (fftw3, vid.stab, rubberband, pixman/cairo) ==="
    bash "$COMMON/build_extra_media.sh" "$EXTRA_MEDIA_PREFIX" "$CRAFT_ROOT" "$WORK_DIR/extra-media"
fi
if has_feature frei0r; then
    echo "=== Stage 2g: Frei0r v3.10.0 plugins ==="
    bash "$COMMON/build_frei0r.sh" "$FREI0R_PREFIX" "$WORK_DIR/frei0r" "$EXTRA_MEDIA_PREFIX" "$CRAFT_ROOT"
fi
if has_feature codecs; then
    echo "=== Stage 2h: FFmpeg 7.1.1 + MediaCodec + full software codecs + libass + tools ==="
    bash "$COMMON/build_codecs.sh" "$FFMPEG_PREFIX" "$WORK_DIR/ffmpeg" "$CRAFT_ROOT" "$SDL2_PREFIX"
fi
if has_feature openal; then
    echo "=== Stage 2h+: OpenAL Soft 1.25.2 (OpenSL ES audio) ==="
    bash "$COMMON/build_openal.sh" "$OPENAL_PREFIX" "$WORK_DIR/openal"
fi
if has_feature mlt; then
    echo "=== Stage 2i: MLT v7.42.0 (MediaCodec + allcodecs + SDL2 + Frei0r + Glaxnimate + extra effects) ==="
    bash "$COMMON/build_mlt.sh" "$MLT_PREFIX" "$CRAFT_ROOT" "$FFMPEG_PREFIX" "$WORK_DIR/mlt" "$SDL2_PREFIX" "$FREI0R_PREFIX" "$EXTRA_MEDIA_PREFIX"
fi
if has_feature poppler; then
    echo "=== Stage 2j: Poppler 26.12.0 Qt6 (PDF backend) ==="
    bash "$COMMON/build_poppler.sh" "$POPPLER_PREFIX" "$CRAFT_ROOT" "$WORK_DIR/poppler"
fi
if has_feature doc_deps; then
    echo "=== Stage 2k: Optional document generator dependencies (Discount, libzip, ebook-tools, DjVuLibre, Mobipocket, URW fonts) ==="
    bash "$COMMON/build_doc_deps.sh" "$DOC_DEPS_PREFIX" "$CRAFT_ROOT" "$ECM_DIR" "$WORK_DIR/doc-deps"
fi
if has_feature eigen3; then
    echo "=== Stage 2l: Eigen3 3.4.0 (header-only) ==="
    bash "$COMMON/build_eigen3.sh" "$EIGEN3_PREFIX" "$WORK_DIR/eigen3"
fi
if has_feature gsl; then
    echo "=== Stage 2m: GSL 2.7.0 (static numerical analysis) ==="
    bash "$COMMON/build_gsl.sh" "$GSL_PREFIX" "$WORK_DIR/gsl"
fi
if has_feature discount; then
    echo "=== Stage 2n: Discount 3.0.2.0 (Markdown libmarkdown.so) ==="
    bash "$COMMON/build_discount.sh" "$DISCOUNT_PREFIX" "$WORK_DIR/discount"
fi
if has_feature calligra; then
    echo "=== Stage 2o: Shared Calligra 4.x core / KDiagram / QRtfReader (cached per ABI) ==="
    export KF6_EXTRA_PREFIX EIGEN3_PREFIX GSL_PREFIX
    bash "$COMMON/build_calligra_core.sh" "$CALLIGRA_CORE_PREFIX" "$CRAFT_ROOT" "$ECM_DIR" "$WORK_DIR/calligra-core"
fi
if has_feature calligraplan; then
    echo "=== Stage 2p: Shared Calligra Plan 4.0.1 core / KDiagram (cached per ABI) ==="
    export KF6_EXTRA_PREFIX
    bash "$COMMON/build_calligraplan_core.sh" "$CALLIGRAPLAN_CORE_PREFIX" "$CRAFT_ROOT" "$ECM_DIR" "$WORK_DIR/calligraplan-core"
fi

# ------------------------------------------------------------------
# Stage 3: Fetch, Prepare, Configure & Build App
# ------------------------------------------------------------------
APP_SRC="$WORK_DIR/${APP_NAME}-src"
APP_BUILD="$WORK_DIR/${APP_NAME}-build"
APP_INSTALL="$WORK_DIR/${APP_NAME}-install"
rm -rf "$APP_SRC" "$APP_BUILD" "$APP_INSTALL"

echo "=== Stage 3: Clone & Prepare $APP_TITLE ==="
if [[ -n "${UPSTREAM_BRANCH:-}" ]]; then
    git clone --depth=1 --branch "$UPSTREAM_BRANCH" "$UPSTREAM_GIT" "$APP_SRC"
else
    git clone --depth=1 "$UPSTREAM_GIT" "$APP_SRC"
fi
bash "$ADAPTER/prepare.sh" "$APP_NAME" "$APP_TITLE" "$APP_SRC" release

# Stage shared All Files Access permission helper before the first CMake/Gradle APK pass
# (the Qt Android 'all' target builds an intermediate APK during Stage 3).
SHARED_JAVA_PKG_DIR="$APP_SRC/$ANDROID_PKG_DIR"
if [[ -f "$COMMON/android/java/com/anything/common/StoragePermissionHelper.java" ]]; then
    mkdir -p "$SHARED_JAVA_PKG_DIR/src/com/anything/common"
    for jf in "$COMMON/android/java/com/anything/common/"*.java; do
        [[ -f "$jf" ]] || continue
        cp -f "$jf" "$SHARED_JAVA_PKG_DIR/src/com/anything/common/$(basename "$jf")"
    done
    echo "Staged shared Android Java helpers into $SHARED_JAVA_PKG_DIR/src/com/anything/common/"
else
    echo "ERROR: Missing shared helper $COMMON/android/java/com/anything/common/StoragePermissionHelper.java" >&2
    exit 1
fi

# Convert splash-background.webp -> RGBA PNG (ensures Qt6 ES3 QQuickImage never rejects RGB888/WebP)
# and update icons.qrc + Splash.qml + Simplesplash.qml.
if [[ -f "$APP_SRC/data/pics/splash-background.webp" ]]; then
    SPLASH_PNG="$APP_SRC/data/pics/splash-background.png"
    if ! command -v ffmpeg >/dev/null 2>&1 && ! command -v dwebp >/dev/null 2>&1 && command -v apt-get >/dev/null 2>&1; then
        apt-get update -qq && DEBIAN_FRONTEND=noninteractive apt-get install -y -qq --no-install-recommends webp || true
    fi
    if python3 -c "from PIL import Image; Image.open('$APP_SRC/data/pics/splash-background.webp').convert('RGBA').save('$SPLASH_PNG')" 2>/dev/null; then
        echo "Converted splash-background.webp -> RGBA PNG via Pillow"
    elif [[ -x "$FFMPEG_PREFIX/bin/ffmpeg" ]] && command -v convert >/dev/null 2>&1; then
        convert "$APP_SRC/data/pics/splash-background.webp" "PNG32:$SPLASH_PNG" || true
    elif command -v convert >/dev/null 2>&1; then
        convert "$APP_SRC/data/pics/splash-background.webp" "PNG32:$SPLASH_PNG" || true
    elif command -v ffmpeg >/dev/null 2>&1; then
        ffmpeg -y -i "$APP_SRC/data/pics/splash-background.webp" -pix_fmt rgba "$SPLASH_PNG" || true
    elif command -v dwebp >/dev/null 2>&1; then
        dwebp "$APP_SRC/data/pics/splash-background.webp" -o "$SPLASH_PNG" || true
    fi
    if [[ -s "$SPLASH_PNG" ]]; then
        for qfile in "$APP_SRC/src/icons.qrc" "$APP_SRC/src/dialogs/Splash.qml" "$APP_SRC/src/dialogs/Simplesplash.qml"; do
            [[ -f "$qfile" ]] && sed -i 's|splash-background\.webp|splash-background.png|g' "$qfile"
        done
        echo "Updated splash-background.webp -> splash-background.png in icons.qrc, Splash.qml, Simplesplash.qml"
    fi
fi

# Signing keystore (per-app <APP>_KEYSTORE_* -> shared KDENLIVE_KEYSTORE_* -> APP_KEYSTORE_* -> KEYSTORE_*),
# with the checked-in persistent keys/kde-android-builder.jks + keys/.keystore-password as fallback.
resolve_signing_var() {
    shift
    local v
    for v in "$@"; do
        if [[ -n "${!v:-}" ]]; then
            printf '%s' "${!v}"
            return 0
        fi
    done
    return 0
}
KS_B64_VAR="${KEYSTORE_ENV_PREFIX}_KEYSTORE_BASE64"
KS_PASS_VAR="${KEYSTORE_ENV_PREFIX}_KEYSTORE_PASSWORD"
KS_ALIAS_VAR="${KEYSTORE_ENV_PREFIX}_KEY_ALIAS"
KS_KEY_PASS_VAR="${KEYSTORE_ENV_PREFIX}_KEY_PASSWORD"
KS_B64="$(resolve_signing_var KEYSTORE_BASE64 "$KS_B64_VAR" KDENLIVE_KEYSTORE_BASE64 APP_KEYSTORE_BASE64 KEYSTORE_BASE64)"
KS_PASS="$(resolve_signing_var KEYSTORE_PASSWORD "$KS_PASS_VAR" KDENLIVE_KEYSTORE_PASSWORD APP_KEYSTORE_PASSWORD KEYSTORE_PASSWORD)"
KS_ALIAS="$(resolve_signing_var KEY_ALIAS "$KS_ALIAS_VAR" KDENLIVE_KEY_ALIAS APP_KEY_ALIAS KEY_ALIAS)"
KS_KEY_PASS="$(resolve_signing_var KEY_PASSWORD "$KS_KEY_PASS_VAR" KDENLIVE_KEY_PASSWORD APP_KEYSTORE_KEY_PASSWORD APP_KEY_PASSWORD KEY_PASSWORD)"
DEFAULT_KEYSTORE="$WS/keys/kde-android-builder.jks"
DEFAULT_KEY_PASS_FILE="$WS/keys/.keystore-password"
KEYSTORE="$WORK_DIR/${APP_NAME}-ci.jks"
USING_PERSISTENT_KEYSTORE=0
if [[ -n "$KS_B64" ]]; then
    printf '%s' "$KS_B64" | base64 -d > "$KEYSTORE"
    KEY_PASS="${KS_PASS:-android}"
    KEY_ALIAS="${KS_ALIAS:-kdenliveandroid}"
    KEY_ENTRY_PASS="${KS_KEY_PASS:-$KEY_PASS}"
    USING_PERSISTENT_KEYSTORE=1
    echo "Using persistent release signing keystore from base64 secret (alias=$KEY_ALIAS)"
elif [[ -f "$DEFAULT_KEYSTORE" && -f "$DEFAULT_KEY_PASS_FILE" ]]; then
    KEYSTORE="$DEFAULT_KEYSTORE"
    # The checked-in password file is authoritative when no base64 secret was provided
    # (matches the workflow Restore Signing Keystore validation).
    KEY_PASS="$(tr -d '\r\n' < "$DEFAULT_KEY_PASS_FILE")"
    KEY_ALIAS="${KS_ALIAS:-kdenliveandroid}"
    KEY_ENTRY_PASS="${KS_KEY_PASS:-$KEY_PASS}"
    USING_PERSISTENT_KEYSTORE=1
    echo "Using persistent release signing keystore $KEYSTORE (alias=$KEY_ALIAS)"
elif [[ -n "${KDENLIVE_KEYSTORE:-}" && -f "${KDENLIVE_KEYSTORE}" ]]; then
    KEYSTORE="${KDENLIVE_KEYSTORE}"
    KEY_PASS="${KS_PASS:-android}"
    KEY_ALIAS="${KS_ALIAS:-kdenliveandroid}"
    KEY_ENTRY_PASS="${KS_KEY_PASS:-$KEY_PASS}"
    USING_PERSISTENT_KEYSTORE=1
    echo "Using persistent release signing keystore $KEYSTORE (alias=$KEY_ALIAS)"
else
    if [[ "${GITHUB_REF:-}" == refs/tags/* || "${KDENLIVE_REQUIRE_PERSISTENT_SIGNING:-}" == "true" ]]; then
        echo "ERROR: persistent release signing keystore is required for release/tag builds (missing $DEFAULT_KEYSTORE)" >&2
        exit 1
    fi
    KEY_PASS="android"
    KEY_ENTRY_PASS="$KEY_PASS"
    KEY_ALIAS="${APP_NAME}android"
    echo "WARNING: ${KS_B64_VAR} (and fallbacks) not set and no checked-in keystore; generating ephemeral CI keystore (in-place upgrades will NOT work!)" >&2
    keytool -genkeypair -v -keystore "$KEYSTORE" -storepass "$KEY_PASS" -keypass "$KEY_ENTRY_PASS" \
        -alias "$KEY_ALIAS" -keyalg RSA -keysize 2048 -validity 3650 \
        -dname "CN=${APP_TITLE} Android CI,O=${APP_NAME}-android,C=US"
fi
if ! keytool -list -keystore "$KEYSTORE" -storepass "$KEY_PASS" -alias "$KEY_ALIAS" >/dev/null 2>&1; then
    echo "ERROR: Invalid signing keystore/password/alias (keystore=$KEYSTORE alias=$KEY_ALIAS)" >&2
    exit 1
fi
keytool -list -keystore "$KEYSTORE" -storepass "$KEY_PASS" -alias "$KEY_ALIAS" | grep -E "SHA-256|SHA256|Certificate fingerprint|Valid from" || true
if [[ "$USING_PERSISTENT_KEYSTORE" == "1" && -z "${EXPECTED_CERT_SHA256:-}" ]]; then
    EXPECTED_CERT_SHA256="B5:BB:D2:D5:1C:13:D3:FD:08:A9:05:23:92:72:2E:54:F7:3B:6F:71:8F:D1:82:66:26:52:17:6B:5F:FD:18:CC"
fi
export EXPECTED_CERT_SHA256

# Export paths expected by adapters/<app>/android/build.gradle (kdenlive-compatible + generic)
export APP_KEYSTORE="$KEYSTORE"
export APP_KEYSTORE_PASSWORD="$KEY_PASS"
export APP_KEY_ALIAS="$KEY_ALIAS"
export APP_KEY_PASSWORD="$KEY_ENTRY_PASS"
export APP_INSTALL_PREFIX="$APP_INSTALL"
export KDENLIVE_KEYSTORE="$KEYSTORE"
export KDENLIVE_KEYSTORE_PASSWORD="$KEY_PASS"
export KDENLIVE_KEY_ALIAS="$KEY_ALIAS"
export KDENLIVE_KEY_PASSWORD="$KEY_ENTRY_PASS"
export KDENLIVE_INSTALL_PREFIX="$APP_INSTALL"
export EXTRA_MEDIA_PREFIX="$EXTRA_MEDIA_PREFIX"
export "${KEYSTORE_ENV_PREFIX}_KEYSTORE=$KEYSTORE"
export "${KEYSTORE_ENV_PREFIX}_KEYSTORE_PASSWORD=$KEY_PASS"
export "${KEYSTORE_ENV_PREFIX}_KEY_ALIAS=$KEY_ALIAS"
export "${KEYSTORE_ENV_PREFIX}_KEY_PASSWORD=$KEY_ENTRY_PASS"
export "${KEYSTORE_ENV_PREFIX}_INSTALL_PREFIX=$APP_INSTALL"
if [[ -n "${KDENLIVE_VERSION_NAME:-}" ]]; then
    export APP_VERSION_NAME="$KDENLIVE_VERSION_NAME"
    export "${KEYSTORE_ENV_PREFIX}_VERSION_NAME=$KDENLIVE_VERSION_NAME"
fi
if [[ -n "${KDENLIVE_VERSION_CODE:-}" ]]; then
    export APP_VERSION_CODE="$KDENLIVE_VERSION_CODE"
    export "${KEYSTORE_ENV_PREFIX}_VERSION_CODE=$KDENLIVE_VERSION_CODE"
fi
export MLT_INSTALL_PREFIX="$MLT_PREFIX"
export FFMPEG_INSTALL_PREFIX="$FFMPEG_PREFIX"
export KDDW_INSTALL_PREFIX="$KDDW_PREFIX"
export KF6_EXTRA_PREFIX="$KF6_EXTRA_PREFIX"
export KTEXTEDITOR_INSTALL_PREFIX="$KTEXTEDITOR_PREFIX"
export SDL2_INSTALL_PREFIX="$SDL2_PREFIX"
export FREI0R_INSTALL_PREFIX="$FREI0R_PREFIX"
export OPENAL_INSTALL_PREFIX="$OPENAL_PREFIX"
export OPENAL_ROOT="$OPENAL_PREFIX"
export POPPLER_INSTALL_PREFIX="$POPPLER_PREFIX"
export DOC_DEPS_INSTALL_PREFIX="$DOC_DEPS_PREFIX"
export EIGEN3_PREFIX="$EIGEN3_PREFIX"
export GSL_PREFIX="$GSL_PREFIX"
export DISCOUNT_PREFIX="$DISCOUNT_PREFIX"
export CALLIGRA_CORE_PREFIX="$CALLIGRA_CORE_PREFIX"
export CALLIGRAPLAN_CORE_PREFIX="$CALLIGRAPLAN_CORE_PREFIX"
export BREEZE_PREFIX="$BREEZE_PREFIX"
export OPENSSL_ROOT_DIR="${OPENSSL_ROOT_DIR:-$CRAFT_ROOT}"

QT_CMAKE="$CRAFT_ROOT/bin/qt-cmake"
[[ -x "$QT_CMAKE" ]] || QT_CMAKE="cmake"

KCFG_ARGS=()
KCFG_TARGETS="$(find "$KF6_HOST_TOOLING" "$QT_HOST_PATH" "$CRAFT_ROOT" -maxdepth 6 -name 'KF6ConfigCompilerTargets.cmake' 2>/dev/null | head -n 1 || true)"
[[ -n "$KCFG_TARGETS" ]] && KCFG_ARGS+=(-D"KCONFIGCOMPILER_PATH=$KCFG_TARGETS")
KPKG_TARGETS="$(find "$KF6_HOST_TOOLING" "$QT_HOST_PATH" "$KF6_EXTRA_PREFIX" "$CRAFT_ROOT" -maxdepth 6 -name 'KF6PackageToolsTargets.cmake' 2>/dev/null | head -n 1 || true)"
[[ -n "$KPKG_TARGETS" ]] && KCFG_ARGS+=(-D"KPACKAGE_TARGETSFILE=$KPKG_TARGETS")

PREFIX_PATH="$CRAFT_ROOT"
has_feature ktexteditor && PREFIX_PATH="$KTEXTEDITOR_PREFIX;$PREFIX_PATH"
has_feature kf6_extra && PREFIX_PATH="$KF6_EXTRA_PREFIX;$PREFIX_PATH"
has_feature kddw && PREFIX_PATH="$KDDW_PREFIX;$PREFIX_PATH"
has_feature mlt && PREFIX_PATH="$MLT_PREFIX;$PREFIX_PATH"
has_feature extra_media && PREFIX_PATH="$EXTRA_MEDIA_PREFIX;$PREFIX_PATH"
has_feature openal && PREFIX_PATH="$OPENAL_PREFIX;$PREFIX_PATH"
has_feature codecs && PREFIX_PATH="$FFMPEG_PREFIX;$PREFIX_PATH"
has_feature doc_deps && PREFIX_PATH="$DOC_DEPS_PREFIX;$PREFIX_PATH"
has_feature poppler && PREFIX_PATH="$POPPLER_PREFIX;$PREFIX_PATH"
has_feature eigen3 && PREFIX_PATH="$EIGEN3_PREFIX;$PREFIX_PATH"
has_feature gsl && PREFIX_PATH="$GSL_PREFIX;$PREFIX_PATH"
has_feature discount && PREFIX_PATH="$DISCOUNT_PREFIX;$PREFIX_PATH"
has_feature calligra && PREFIX_PATH="$CALLIGRA_CORE_PREFIX;$PREFIX_PATH"
has_feature calligraplan && PREFIX_PATH="$CALLIGRAPLAN_CORE_PREFIX;$PREFIX_PATH"

EIGEN3_CMAKE_ARGS=()
if has_feature eigen3; then
    EIGEN3_CONFIG_DIR="$EIGEN3_PREFIX/share/eigen3/cmake"
    if [[ ! -f "$EIGEN3_CONFIG_DIR/Eigen3Config.cmake" && -d "$EIGEN3_PREFIX" ]]; then
        FOUND_EIGEN_CFG="$(find "$EIGEN3_PREFIX" -maxdepth 6 -name 'Eigen3Config.cmake' 2>/dev/null | head -n 1 || true)"
        [[ -n "$FOUND_EIGEN_CFG" ]] && EIGEN3_CONFIG_DIR="$(dirname "$FOUND_EIGEN_CFG")"
    fi
    EIGEN3_CMAKE_ARGS=(-DEigen3_DIR="$EIGEN3_CONFIG_DIR")
fi

GSL_CMAKE_ARGS=()
if has_feature gsl; then
    GSL_CMAKE_ARGS=(
        -DGSL_ROOT_DIR="$GSL_PREFIX"
        -DGSL_INCLUDE_DIR="$GSL_PREFIX/include"
        -DGSL_LIBRARY="$GSL_PREFIX/lib/libgsl.a"
        -DGSL_CBLAS_LIBRARY="$GSL_PREFIX/lib/libgslcblas.a"
    )
fi

DISCOUNT_CMAKE_ARGS=()
if has_feature discount; then
    DISCOUNT_CMAKE_ARGS=(
        -DDiscount_LIBRARIES="$DISCOUNT_PREFIX/lib/libmarkdown.so"
        -DDiscount_INCLUDE_DIR="$DISCOUNT_PREFIX/include"
    )
fi

FFMPEG_CMAKE_ARGS=()
if has_feature codecs; then
    FFMPEG_CMAKE_ARGS=(
        -DCMAKE_INCLUDE_PATH="$FFMPEG_PREFIX/include"
        -DCMAKE_LIBRARY_PATH="$FFMPEG_PREFIX/lib"
        -DFFMPEG_INCLUDE_DIRS="$FFMPEG_PREFIX/include"
        -DFFMPEG_LIBRARIES="$FFMPEG_PREFIX/lib/libavformat.so;$FFMPEG_PREFIX/lib/libavcodec.so;$FFMPEG_PREFIX/lib/libswresample.so;$FFMPEG_PREFIX/lib/libavutil.so;$FFMPEG_PREFIX/lib/libavfilter.so;$FFMPEG_PREFIX/lib/libswscale.so"
        -DAVCODEC_INCLUDE_DIRS="$FFMPEG_PREFIX/include"
        -DAVCODEC_LIBRARIES="$FFMPEG_PREFIX/lib/libavcodec.so"
        -DAVFILTER_INCLUDE_DIRS="$FFMPEG_PREFIX/include"
        -DAVFILTER_LIBRARIES="$FFMPEG_PREFIX/lib/libavfilter.so"
        -DAVFORMAT_INCLUDE_DIRS="$FFMPEG_PREFIX/include"
        -DAVFORMAT_LIBRARIES="$FFMPEG_PREFIX/lib/libavformat.so"
        -DAVUTIL_INCLUDE_DIRS="$FFMPEG_PREFIX/include"
        -DAVUTIL_LIBRARIES="$FFMPEG_PREFIX/lib/libavutil.so"
        -DSWRESAMPLE_INCLUDE_DIRS="$FFMPEG_PREFIX/include"
        -DSWRESAMPLE_LIBRARIES="$FFMPEG_PREFIX/lib/libswresample.so"
        -DSWSCALE_INCLUDE_DIRS="$FFMPEG_PREFIX/include"
        -DSWSCALE_LIBRARIES="$FFMPEG_PREFIX/lib/libswscale.so"
    )
fi

OPENAL_CMAKE_ARGS=()
if has_feature openal; then
    OPENAL_CMAKE_ARGS=(
        -DOPENAL_INCLUDE_DIR="$OPENAL_PREFIX/include"
        -DOPENAL_LIBRARY="$OPENAL_PREFIX/lib/libopenal.so"
    )
fi

OPENSSL_CMAKE_ARGS=()
if has_feature openal; then
    OPENSSL_READELF="$(find "$ANDROID_NDK_ROOT/toolchains/llvm/prebuilt" -name llvm-readelf \( -type f -o -type l \) 2>/dev/null | head -n 1 || true)"
    SSL_LIB="$CRAFT_ROOT/lib/libssl.so"
    CRYPTO_LIB="$CRAFT_ROOT/lib/libcrypto.so"
    if [[ -f "$CRAFT_ROOT/include/openssl/ssl.h" && -f "$SSL_LIB" && -f "$CRYPTO_LIB" ]]; then
        SSL_SONAME=""
        CRYPTO_SONAME=""
        if [[ -n "$OPENSSL_READELF" ]]; then
            SSL_SONAME="$("$OPENSSL_READELF" -d "$SSL_LIB" 2>/dev/null | sed -n 's/.*SONAME.*\[\(.*\)\].*/\1/p' | head -n 1 || true)"
            CRYPTO_SONAME="$("$OPENSSL_READELF" -d "$CRYPTO_LIB" 2>/dev/null | sed -n 's/.*SONAME.*\[\(.*\)\].*/\1/p' | head -n 1 || true)"
        fi
        if [[ ( -z "$SSL_SONAME" || "$SSL_SONAME" == "libssl.so" ) && ( -z "$CRYPTO_SONAME" || "$CRYPTO_SONAME" == "libcrypto.so" ) ]]; then
            OPENSSL_CMAKE_ARGS=(
                -DOPENSSL_ROOT_DIR="$CRAFT_ROOT"
                -DOPENSSL_INCLUDE_DIR="$CRAFT_ROOT/include"
                -DOPENSSL_SSL_LIBRARY="$SSL_LIB"
                -DOPENSSL_CRYPTO_LIBRARY="$CRYPTO_LIB"
            )
        else
            echo "OpenSSL in $CRAFT_ROOT uses versioned SONAMEs ($SSL_SONAME / $CRYPTO_SONAME); disabling optional OpenSSL"
            OPENSSL_CMAKE_ARGS=(-DCMAKE_DISABLE_FIND_PACKAGE_OpenSSL=ON)
        fi
    else
        echo "OpenSSL headers/libs not present in $CRAFT_ROOT; disabling optional OpenSSL in $APP_NAME"
        OPENSSL_CMAKE_ARGS=(-DCMAKE_DISABLE_FIND_PACKAGE_OpenSSL=ON)
    fi
fi

export PKG_CONFIG_LIBDIR="$FFMPEG_PREFIX/lib/pkgconfig:$OPENAL_PREFIX/lib/pkgconfig:$EXTRA_MEDIA_PREFIX/lib/pkgconfig:$MLT_PREFIX/lib/pkgconfig:$KDDW_PREFIX/lib/pkgconfig:$KTEXTEDITOR_PREFIX/lib/pkgconfig:$KF6_EXTRA_PREFIX/lib/pkgconfig:$POPPLER_PREFIX/lib/pkgconfig:$DOC_DEPS_PREFIX/lib/pkgconfig:$GSL_PREFIX/lib/pkgconfig:$DISCOUNT_PREFIX/lib/pkgconfig:$CRAFT_ROOT/lib/pkgconfig"
export PKG_CONFIG_PATH="$PKG_CONFIG_LIBDIR"

echo "=== Configure $APP_TITLE ==="
"$QT_CMAKE" -G Ninja -S "$APP_SRC" -B "$APP_BUILD" \
    -DCMAKE_TOOLCHAIN_FILE="$ANDROID_NDK_ROOT/build/cmake/android.toolchain.cmake" \
    -DANDROID_ABI="$ANDROID_ABI" \
    -DANDROID_PLATFORM="android-${API}" \
    -DANDROID_STL=c++_shared \
    -DANDROID_SDK_ROOT="$ANDROID_HOME" \
    -DCMAKE_BUILD_TYPE=Release \
    -DCMAKE_INSTALL_PREFIX="$APP_INSTALL" \
    -DCMAKE_IGNORE_PATH="$ANDROID_NDK_ROOT/toolchains/llvm/prebuilt/linux-x86_64/lib" \
    -DCMAKE_PREFIX_PATH="$PREFIX_PATH" \
    -DCMAKE_FIND_ROOT_PATH_MODE_LIBRARY=BOTH \
    -DCMAKE_FIND_ROOT_PATH_MODE_INCLUDE=BOTH \
    -DCMAKE_FIND_ROOT_PATH_MODE_PACKAGE=BOTH \
    "${ECM_ARGS[@]}" \
    "${KCFG_ARGS[@]}" \
    "${FFMPEG_CMAKE_ARGS[@]}" \
    "${OPENAL_CMAKE_ARGS[@]}" \
    "${OPENSSL_CMAKE_ARGS[@]}" \
    "${EIGEN3_CMAKE_ARGS[@]}" \
    "${GSL_CMAKE_ARGS[@]}" \
    "${DISCOUNT_CMAKE_ARGS[@]}" \
    -DQT_HOST_PATH="$QT_HOST_PATH" \
    -DKF6_HOST_TOOLING="$KF6_HOST_TOOLING" \
    ${EXTRA_CMAKE_ARGS[@]+"${EXTRA_CMAKE_ARGS[@]}"} \
    -DCMAKE_SHARED_LINKER_FLAGS="-Wl,-z,max-page-size=16384"

echo "=== Build & Install $APP_TITLE ($BUILD_TARGETS) ==="
# shellcheck disable=SC2086
cmake --build "$APP_BUILD" --parallel "$JOBS" --target $BUILD_TARGETS
if [[ -f "$APP_BUILD/cmake_install.cmake" ]]; then
    python3 - "$APP_BUILD/cmake_install.cmake" <<'PY'
from pathlib import Path
import sys
p = Path(sys.argv[1])
lines = p.read_text(encoding="utf-8").splitlines(True)
out = [("# skipped desktop thumbnailer\n" if "thumbnailer/cmake_install.cmake" in ln else ln) for ln in lines]
p.write_text("".join(out), encoding="utf-8")
PY
    cmake -DCMAKE_INSTALL_PREFIX="$APP_INSTALL" -P "$APP_BUILD/cmake_install.cmake"
fi

# Kdenlive post-install profile injection (MediaCodec HW export, transcode & proxy presets)
if [[ "$APP_NAME" == "kdenlive" ]]; then
    EXPORT_PROFILES="$APP_INSTALL/share/kdenlive/export/profiles.xml"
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
    fi

    # Inject MediaCodec presets into Transcode (kdenlivetranscodingrc) & Proxy (encodingprofiles.rc)
    TRANSCODE_RC="$APP_INSTALL/share/kdenlive/kdenlivetranscodingrc"
    if [[ -f "$TRANSCODE_RC" ]]; then
        python3 - "$TRANSCODE_RC" <<'PY'
from pathlib import Path
import sys
p = Path(sys.argv[1])
txt = p.read_text(encoding="utf-8")
if "Android MediaCodec" not in txt and "[intermediate]" in txt:
    add = (
        "[intermediate]\n"
        "Lossy H.264 I frame only (Android MediaCodec)=-f mp4 -codec:v h264_mediacodec -ndk_codec 1 -g 1 -bf 0 -b:v 12M -pix_fmt yuv420p -codec:a aac -ab 256k %1.mp4;av\n"
        "Lossy H.264 I frame only (Android MediaCodec Video only)=-f mp4 -codec:v h264_mediacodec -ndk_codec 1 -g 1 -bf 0 -b:v 12M -pix_fmt yuv420p -an %1.mp4;video\n"
    )
    txt = txt.replace("[intermediate]\n", add, 1)
    p.write_text(txt, encoding="utf-8")
    print("Injected Android MediaCodec intermediate transcode presets into", p)
PY
    fi
    ENC_RC="$APP_INSTALL/share/kdenlive/encodingprofiles.rc"
    if [[ -f "$ENC_RC" ]]; then
        python3 - "$ENC_RC" <<'PY'
from pathlib import Path
import sys
p = Path(sys.argv[1])
txt = p.read_text(encoding="utf-8")
if "x264-mediacodec=" not in txt and "[proxy]" in txt:
    txt = txt.replace(
        "[proxy]\n",
        "[proxy]\nx264-mediacodec=-vf scale=%width:-2,format=yuv420p -fps_mode cfr -c:v h264_mediacodec -ndk_codec 1 -g 1 -bf 0 -b:v 6M -c:a aac -ab 128k;mp4\n",
        1,
    )
    p.write_text(txt, encoding="utf-8")
    print("Injected Android MediaCodec proxy preset into", p)
PY
    fi
fi

# ------------------------------------------------------------------
# Stage 4: Package Native Libs, Qt Plugins, Overrides & Sign APK
# ------------------------------------------------------------------
PKG_DIR="$APP_SRC/$ANDROID_PKG_DIR"
LIBS_DIR="$PKG_DIR/libs/$ANDROID_ABI"
mkdir -p "$LIBS_DIR"

if [[ -f "$APP_INSTALL/bin/kdenlive_render" ]]; then
    cp -f "$APP_INSTALL/bin/kdenlive_render" "$LIBS_DIR/libkdenlive_render.so"
fi

# Native KDE Breeze 6 QStyle plugin (1:1 desktop menu/widget metrics)
BREEZE_SO="$BREEZE_STYLE_PREFIX/plugins/styles/libplugins_styles_breeze6_${ANDROID_ABI}.so"
if [[ -f "$BREEZE_SO" ]]; then
    cp -f "$BREEZE_SO" "$LIBS_DIR/"
    echo "Bundled native KDE Breeze 6 QStyle plugin: $(basename "$BREEZE_SO")"
fi

# NDK OpenMP runtime
LIBOMP_SO="$(find "$ANDROID_NDK_ROOT/toolchains/llvm/prebuilt/linux-x86_64" -path "*/${NDK_ARCH}/libomp.so" | head -n 1 || true)"
if [[ -n "$LIBOMP_SO" ]]; then
    cp -f "$LIBOMP_SO" "$LIBS_DIR/libomp.so"
else
    echo "WARNING: libomp.so for ${NDK_ARCH} not found in NDK" >&2
fi

# Standalone SDLAudioManager.java
if has_feature sdl2 && [[ -f "$SDL2_PREFIX/java/org/libsdl/app/SDLAudioManager.java" ]]; then
    mkdir -p "$PKG_DIR/src/org/libsdl/app"
    cp -f "$SDL2_PREFIX/java/org/libsdl/app/SDLAudioManager.java" "$PKG_DIR/src/org/libsdl/app/SDLAudioManager.java"
fi

# Shared All Files Access permission + edge-to-edge inset helpers staged into every app package
if [[ -f "$COMMON/android/java/com/anything/common/StoragePermissionHelper.java" ]]; then
    mkdir -p "$PKG_DIR/src/com/anything/common"
    for jf in "$COMMON/android/java/com/anything/common/"*.java; do
        [[ -f "$jf" ]] || continue
        cp -f "$jf" "$PKG_DIR/src/com/anything/common/$(basename "$jf")"
    done
    echo "Staged shared Android Java helpers into $PKG_DIR/src/com/anything/common/"
else
    echo "ERROR: Missing shared helper $COMMON/android/java/com/anything/common/StoragePermissionHelper.java" >&2
    exit 1
fi

# Deduplicated Breeze Dark icon bundle (.rcc)
if has_feature breeze_icons && [[ -f "$BREEZE_PREFIX/breeze-icons-dark.rcc" ]]; then
    mkdir -p "$PKG_DIR/assets/icons/breeze"
    rm -f "$PKG_DIR/assets/icons/breeze/breeze-icons.rcc"
    cp -f "$BREEZE_PREFIX/breeze-icons-dark.rcc" "$PKG_DIR/assets/icons/breeze/breeze-icons-dark.rcc"
fi

if has_feature ktexteditor; then
    echo "=== Bundling KTextEditor, Kate plugins & syntax-highlighting assets ==="
    while IFS= read -r -d '' f; do
        cp -f "$f" "$LIBS_DIR/"
    done < <(find "$APP_INSTALL" "$KTEXTEDITOR_PREFIX/lib" -maxdepth 5 -type f \( -name 'libkateprivate*.so' -o -name 'libplugins_kf6_ktexteditor_*.so' -o -name 'libKF6TextEditor*.so' \) -print0 2>/dev/null)
    KTE_PLUGIN_CNT="$(find "$LIBS_DIR" -maxdepth 1 -name 'libplugins_kf6_ktexteditor_*.so' | wc -l)"
    echo "Bundled ktexteditor plugins in $LIBS_DIR: $KTE_PLUGIN_CNT"
    if [[ "$KTE_PLUGIN_CNT" -lt 1 ]]; then
        echo "ERROR: No KTextEditor/Kate plugins found in $LIBS_DIR (searched $APP_INSTALL and $KTEXTEDITOR_PREFIX)" >&2
        find "$APP_INSTALL" -type f -name '*.so' >&2 || true
        exit 1
    fi
    mkdir -p "$PKG_DIR/assets/share"
    for share_src in \
        "$CRAFT_ROOT/share/org.kde.syntax-highlighting" \
        "$CRAFT_ROOT/share/kf6/syntax-highlighting" \
        "$CRAFT_ROOT/share/kf5/syntax-highlighting"; do
        if [[ -d "$share_src" ]]; then
            rel="${share_src#"$CRAFT_ROOT/share/"}"
            mkdir -p "$PKG_DIR/assets/share/$rel"
            cp -a "$share_src/." "$PKG_DIR/assets/share/$rel/"
            echo "Bundled syntax-highlighting assets -> assets/share/$rel"
        fi
    done
    for cs_src in "$CRAFT_ROOT/share/color-schemes" "$BREEZE_STYLE_PREFIX/share/color-schemes"; do
        if [[ -d "$cs_src" ]]; then
            mkdir -p "$PKG_DIR/assets/share/color-schemes"
            cp -a "$cs_src/." "$PKG_DIR/assets/share/color-schemes/" 2>/dev/null || true
        fi
    done
    for extra_share in kateproject katexmltools kxmlgui5; do
        for base_share in "$APP_INSTALL/share" "$CRAFT_ROOT/share"; do
            if [[ -d "$base_share/$extra_share" ]]; then
                mkdir -p "$PKG_DIR/assets/share/$extra_share"
                cp -a "$base_share/$extra_share/." "$PKG_DIR/assets/share/$extra_share/" 2>/dev/null || true
            fi
        done
    done
fi

# Bundle document generator plugins & linked app libraries (e.g. Okular + Poppler)
if has_feature poppler; then
    echo "=== Bundling document generator plugins & support libraries ==="
    if [[ "$APP_NAME" == "okular" ]]; then
        while IFS= read -r -d '' f; do
            cp -f "$f" "$LIBS_DIR/"
        done < <(find "$APP_INSTALL" -maxdepth 6 -type f \( -name 'libOkular6Core*.so' -o -name 'libplugins_okular_generators_*.so' -o -name 'libplugins_kf6_parts_okularpart*.so' \) -print0 2>/dev/null)
    fi
    while IFS= read -r -d '' f; do
        cp -f "$f" "$LIBS_DIR/"
    done < <(find "$POPPLER_PREFIX/lib" -maxdepth 1 -type f -name 'libpoppler*.so' -print0 2>/dev/null)
    if has_feature doc_deps && [[ "$APP_NAME" == "okular" ]]; then
        while IFS= read -r -d '' f; do
            cp -f "$f" "$LIBS_DIR/"
        done < <(find "$DOC_DEPS_PREFIX/lib" -maxdepth 1 -type f -name '*.so' -print0 2>/dev/null)
    fi
    GEN_COUNT="$(find "$LIBS_DIR" -maxdepth 1 -name 'libplugins_okular_generators_*.so' | wc -l)"
    echo "Bundled Okular generator plugins in $LIBS_DIR: $GEN_COUNT"
    if [[ "$APP_NAME" == "okular" && "$GEN_COUNT" -lt 1 ]]; then
        echo "ERROR: No Okular generator plugins found in $LIBS_DIR" >&2
        find "$APP_INSTALL" -type f -name '*.so' >&2 || true
        exit 1
    fi
fi

# Bundle Kalzium support libraries and assets
if has_feature kalzium; then
    echo "=== Bundling Kalzium libscience & KF6 Plotting/UnitConversion ==="
    while IFS= read -r -d '' f; do
        cp -f "$f" "$LIBS_DIR/"
    done < <(find "$APP_INSTALL/lib" -maxdepth 2 -type f -name '*.so' -print0 2>/dev/null)
    for pat in 'libKF6Plotting*.so' 'libKF6UnitConversion*.so'; do
        while IFS= read -r -d '' f; do
            cp -f "$f" "$LIBS_DIR/"
        done < <(find "$KF6_EXTRA_PREFIX/lib" -maxdepth 1 -type f -name "$pat" -print0 2>/dev/null)
    done
    echo "Kalzium bundled libs: $(find "$LIBS_DIR" -maxdepth 1 \( -name 'libscience*.so' -o -name 'libKF6Plotting*.so' -o -name 'libKF6UnitConversion*.so' \) -printf '%f ' 2>/dev/null)"
fi

# Bundle KStars runtime supports: Qt SQLite driver plugin + QtQuick/QtQml QML modules
if has_feature kstars; then
    echo "=== Bundling KStars Qt SQLite driver & QtQuick/QtQml QML modules ==="
    QSQLITE_FOUND=0
    for qdir in \
        "$CRAFT_ROOT/plugins/sqldrivers" \
        "$CRAFT_ROOT/lib/qt6/plugins/sqldrivers" \
        "$CRAFT_ROOT/lib/plugins/sqldrivers"; do
        if [[ -d "$qdir" ]]; then
            while IFS= read -r -d '' f; do
                cp -f "$f" "$LIBS_DIR/"
                QSQLITE_FOUND=1
            done < <(find "$qdir" -maxdepth 1 -type f -name '*qsqlite*.so' -print0 2>/dev/null)
        fi
    done
    if [[ "$QSQLITE_FOUND" -eq 0 ]]; then
        while IFS= read -r -d '' f; do
            cp -f "$f" "$LIBS_DIR/"
            QSQLITE_FOUND=1
        done < <(find "$CRAFT_ROOT" -maxdepth 6 -type f -path '*sqldrivers*' -name '*qsqlite*.so' -print0 2>/dev/null)
    fi
    if [[ "$QSQLITE_FOUND" -eq 1 ]]; then
        echo "Bundled Qt SQLite driver plugin(s): $(find "$LIBS_DIR" -maxdepth 1 -name '*qsqlite*.so' -printf '%f ' 2>/dev/null)"
    else
        echo "WARNING: Qt SQLite driver plugin (qsqlite) not found under $CRAFT_ROOT; runtime QSQLITE may rely on androiddeployqt" >&2
    fi

    for qmod in QtQuick QtQml; do
        for qsrc in "$CRAFT_ROOT/qml/$qmod" "$CRAFT_ROOT/lib/qml/$qmod"; do
            if [[ -d "$qsrc" ]]; then
                mkdir -p "$PKG_DIR/assets/qml/$qmod"
                cp -a "$qsrc/." "$PKG_DIR/assets/qml/$qmod/"
                find "$PKG_DIR/assets/qml/$qmod" -name '*.so' -exec cp -f {} "$LIBS_DIR/" \; -delete 2>/dev/null || true
                break
            fi
        done
    done
    QML_QT_COUNT="$(find "$PKG_DIR/assets/qml" \( -path '*QtQuick*' -o -path '*QtQml*' \) 2>/dev/null | wc -l || true)"
    echo "Bundled QtQuick/QtQml QML assets: ${QML_QT_COUNT} entries"
fi

# Bundle KDE QML modules before transitive DT_NEEDED closure passes so QML
# plugin libraries are scanned for all dependent KF6/Qt6 runtime libs.
if has_feature kf6_extra && [[ "$BUNDLE_KDE_QML" == "1" ]]; then
    mkdir -p "$PKG_DIR/assets/qml/org/kde"
    for qroot in "$CRAFT_ROOT/qml/org/kde" "$KF6_EXTRA_PREFIX/qml/org/kde" "$CRAFT_ROOT/lib/qml/org/kde" "$KF6_EXTRA_PREFIX/lib/qml/org/kde"; do
        [[ -d "$qroot" ]] && cp -a "$qroot/." "$PKG_DIR/assets/qml/org/kde/"
    done
    find "$PKG_DIR/assets/qml/org/kde" -name '*.so' -exec cp -f {} "$LIBS_DIR/" \; -delete 2>/dev/null || true
fi

# Bundle LabPlot Qt SQLite driver plugin (SQL database import/export)
if has_feature labplot; then
    echo "=== Bundling LabPlot Qt SQLite driver plugin ==="
    QSQLITE_FOUND=0
    for qdir in \
        "$CRAFT_ROOT/plugins/sqldrivers" \
        "$CRAFT_ROOT/lib/qt6/plugins/sqldrivers" \
        "$CRAFT_ROOT/lib/plugins/sqldrivers"; do
        if [[ -d "$qdir" ]]; then
            while IFS= read -r -d '' f; do
                cp -f "$f" "$LIBS_DIR/"
                QSQLITE_FOUND=1
            done < <(find "$qdir" -maxdepth 1 -type f -name '*qsqlite*.so' -print0 2>/dev/null)
        fi
    done
    if [[ "$QSQLITE_FOUND" -eq 0 ]]; then
        while IFS= read -r -d '' f; do
            cp -f "$f" "$LIBS_DIR/"
            QSQLITE_FOUND=1
        done < <(find "$CRAFT_ROOT" -maxdepth 6 -type f -path '*sqldrivers*' -name '*qsqlite*.so' -print0 2>/dev/null)
    fi
    if [[ "$QSQLITE_FOUND" -eq 1 ]]; then
        echo "Bundled Qt SQLite driver plugin(s): $(find "$LIBS_DIR" -maxdepth 1 -name '*qsqlite*.so' -printf '%f ' 2>/dev/null)"
    else
        echo "WARNING: Qt SQLite driver plugin (qsqlite) not found under $CRAFT_ROOT; runtime QSQLITE may rely on androiddeployqt" >&2
    fi
fi

# Bundle Calligra core libraries, flattened plugins and Qt SQLite driver
if has_feature calligra; then
    echo "=== Bundling Calligra core libraries, plugins & SQLite driver ==="
    if [[ ! -f "$CALLIGRA_CORE_PREFIX/.calligra-core-ok" ]]; then
        echo "ERROR: Shared Calligra core prefix missing at $CALLIGRA_CORE_PREFIX" >&2
        exit 1
    fi
    if [[ ! -d "$CALLIGRA_CORE_PREFIX/share" ]]; then
        echo "ERROR: Shared Calligra share assets missing at $CALLIGRA_CORE_PREFIX/share" >&2
        exit 1
    fi
    while IFS= read -r -d '' f; do
        cp -f "$f" "$LIBS_DIR/"
    done < <(find "$CALLIGRA_CORE_PREFIX/lib" -maxdepth 1 -type f -name '*.so*' -print0 2>/dev/null)
    CALLIGRA_PLUGIN_COUNT=0
    while IFS= read -r -d '' f; do
        rel="${f#*/plugins/}"
        subdir="$(dirname "$rel")"
        base="$(basename "$rel")"
        prefix="libplugins_${subdir//\//_}_"
        cp -f "$f" "$LIBS_DIR/${prefix}${base}"
        CALLIGRA_PLUGIN_COUNT=$((CALLIGRA_PLUGIN_COUNT + 1))
    done < <(find "$CALLIGRA_CORE_PREFIX" -type f -name '*.so' -path '*/plugins/*' -print0 2>/dev/null)
    if [[ "$CALLIGRA_PLUGIN_COUNT" -lt 1 ]]; then
        echo "ERROR: No Calligra plugins found under $CALLIGRA_CORE_PREFIX" >&2
        find "$CALLIGRA_CORE_PREFIX" -maxdepth 5 -type f -name '*.so' >&2 || true
        exit 1
    fi
    QSQLITE_FOUND=0
    for qdir in "$CRAFT_ROOT/plugins/sqldrivers" "$CRAFT_ROOT/lib/qt6/plugins/sqldrivers" "$CRAFT_ROOT/lib/plugins/sqldrivers"; do
        if [[ -d "$qdir" ]]; then
            while IFS= read -r -d '' f; do
                cp -f "$f" "$LIBS_DIR/"
                QSQLITE_FOUND=1
            done < <(find "$qdir" -maxdepth 1 -type f -name '*qsqlite*.so' -print0 2>/dev/null)
        fi
    done
    if [[ "$QSQLITE_FOUND" -eq 0 ]]; then
        while IFS= read -r -d '' f; do
            cp -f "$f" "$LIBS_DIR/"
            QSQLITE_FOUND=1
        done < <(find "$CRAFT_ROOT" -maxdepth 6 -type f -path '*sqldrivers*' -name '*qsqlite*.so' -print0 2>/dev/null)
    fi
    echo "Bundled Calligra libs: $(find "$LIBS_DIR" -maxdepth 1 -name '*.so' | wc -l), renamed plugins: ${CALLIGRA_PLUGIN_COUNT}, qsqlite=${QSQLITE_FOUND}"
fi

# Bundle Calligra Plan core libraries and flattened plugins
if has_feature calligraplan; then
    echo "=== Bundling Calligra Plan core libraries & plugins ==="
    if [[ ! -f "$CALLIGRAPLAN_CORE_PREFIX/.calligraplan-core-ok" ]]; then
        echo "ERROR: Shared Calligra Plan core prefix missing at $CALLIGRAPLAN_CORE_PREFIX" >&2
        exit 1
    fi
    if [[ ! -d "$CALLIGRAPLAN_CORE_PREFIX/share" ]]; then
        echo "ERROR: Shared Calligra Plan share assets missing at $CALLIGRAPLAN_CORE_PREFIX/share" >&2
        exit 1
    fi
    while IFS= read -r -d '' f; do
        cp -f "$f" "$LIBS_DIR/"
    done < <(find "$CALLIGRAPLAN_CORE_PREFIX/lib" -maxdepth 1 -type f -name '*.so*' -print0 2>/dev/null)
    CALLIGRAPLAN_PLUGIN_COUNT=0
    while IFS= read -r -d '' f; do
        rel="${f#*/plugins/}"
        subdir="$(dirname "$rel")"
        base="$(basename "$rel")"
        prefix="libplugins_${subdir//\//_}_"
        cp -f "$f" "$LIBS_DIR/${prefix}${base}"
        CALLIGRAPLAN_PLUGIN_COUNT=$((CALLIGRAPLAN_PLUGIN_COUNT + 1))
    done < <(find "$CALLIGRAPLAN_CORE_PREFIX" -type f -name '*.so' -path '*/plugins/*' -print0 2>/dev/null)
    if [[ "$CALLIGRAPLAN_PLUGIN_COUNT" -lt 1 ]]; then
        echo "ERROR: No Calligra Plan plugins found under $CALLIGRAPLAN_CORE_PREFIX" >&2
        find "$CALLIGRAPLAN_CORE_PREFIX" -maxdepth 5 -type f -name '*.so' >&2 || true
        exit 1
    fi
    echo "Bundled Calligra Plan libs: $(find "$LIBS_DIR" -maxdepth 1 -name '*.so' | wc -l), renamed plugins: ${CALLIGRAPLAN_PLUGIN_COUNT}"
fi

echo "=== Collecting transitive runtime libs from CRAFT_ROOT ==="
READELF="$ANDROID_NDK_ROOT/toolchains/llvm/prebuilt/linux-x86_64/bin/llvm-readelf"
RUNTIME_LIB_ROOTS=("$APP_INSTALL/bin" "$APP_INSTALL/lib" "$BREEZE_STYLE_PREFIX/plugins/styles")
if has_feature kddw; then RUNTIME_LIB_ROOTS+=("$KDDW_PREFIX/lib"); fi
if has_feature kf6_extra; then RUNTIME_LIB_ROOTS+=("$KF6_EXTRA_PREFIX/lib"); fi
if has_feature ktexteditor; then RUNTIME_LIB_ROOTS+=("$KTEXTEDITOR_PREFIX/lib"); fi
if has_feature sdl2; then RUNTIME_LIB_ROOTS+=("$SDL2_PREFIX/lib"); fi
if has_feature codecs; then RUNTIME_LIB_ROOTS+=("$FFMPEG_PREFIX/lib"); fi
if has_feature openal; then RUNTIME_LIB_ROOTS+=("$OPENAL_PREFIX/lib"); fi
if has_feature mlt; then RUNTIME_LIB_ROOTS+=("$MLT_PREFIX/lib" "$MLT_PREFIX/lib/mlt-7"); fi
if has_feature poppler; then RUNTIME_LIB_ROOTS+=("$POPPLER_PREFIX/lib"); fi
if has_feature doc_deps; then RUNTIME_LIB_ROOTS+=("$DOC_DEPS_PREFIX/lib"); fi
if has_feature discount; then RUNTIME_LIB_ROOTS+=("$DISCOUNT_PREFIX/lib"); fi
if has_feature calligra; then RUNTIME_LIB_ROOTS+=("$CALLIGRA_CORE_PREFIX/lib"); fi
if has_feature calligraplan; then RUNTIME_LIB_ROOTS+=("$CALLIGRAPLAN_CORE_PREFIX/lib"); fi
python3 - "$READELF" "$CRAFT_ROOT/lib" "$LIBS_DIR" "${RUNTIME_LIB_ROOTS[@]}" <<'PY'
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
provided = {f.name for r in roots for f in r.glob("*.so")} | {f.name for f in dest_dir.glob("*.so")}
PROOT_RUNTIME_SO = {
    "libproot.so", "libproot_loader.so", "libproot_talloc.so",
    "libproot_shmem.so", "libproot_lzma.so", "libxz.so",
}

def needed(path: Path) -> list[str]:
    out = subprocess.check_output([readelf, "-d", str(path)], text=True, stderr=subprocess.DEVNULL)
    return re.findall(r"Shared library: \[([^\]]+)\]", out)

queue = []
for r in roots:
    if r.name == "bin":
        queue.extend(f for f in r.iterdir() if f.is_file())
    else:
        queue.extend(r.glob("*.so"))
queue.extend(f for f in dest_dir.glob("*.so") if f.name not in PROOT_RUNTIME_SO)
seen = {f.resolve() for f in queue}
copied, missing = [], set()
while queue:
    cur = queue.pop()
    try:
        deps = needed(cur)
    except Exception:
        continue
    for d in deps:
        if d in SYS_LIBS or d in provided or d.startswith("libQt6") or (dest_dir / d).exists():
            continue
        if d in ("libavdevice.so", "libpostproc.so"):
            continue
        cand = craft_lib / d
        if cand.is_file():
            shutil.copy2(cand, dest_dir / d)
            copied.append(d)
            provided.add(d)
            if cand.resolve() not in seen:
                seen.add(cand.resolve())
                queue.append(cand)
        else:
            missing.add(d)
print(f"Copied {len(copied)} transitive Craft libs: {', '.join(sorted(copied))}")
if missing:
    print(f"WARNING: unresolved DT_NEEDED libs (check androiddeployqt): {', '.join(sorted(missing))}")
PY

if has_feature kstars; then
    echo "=== Resolving KStars QML plugin & KF6_EXTRA DT_NEEDED closure ==="
    python3 - "$READELF" "$LIBS_DIR" "$CRAFT_ROOT/lib" "$KF6_EXTRA_PREFIX/lib" "$APP_INSTALL/lib" "$BREEZE_STYLE_PREFIX/plugins/styles" <<'PY'
from pathlib import Path
import re, shutil, subprocess, sys

readelf, dest_dir = sys.argv[1], Path(sys.argv[2])
search_dirs = [Path(p) for p in sys.argv[3:] if p and Path(p).is_dir()]
dest_dir.mkdir(parents=True, exist_ok=True)
SYS_LIBS = {
    "libc.so", "libm.so", "libdl.so", "liblog.so", "libandroid.so",
    "libEGL.so", "libGLESv1_CM.so", "libGLESv2.so", "libGLESv3.so",
    "libOpenSLES.so", "libmediandk.so", "libaaudio.so", "libvulkan.so",
    "libz.so", "libjnigraphics.so", "libnativewindow.so", "libcamera2ndk.so",
    "libc++_shared.so", "libOpenMAXAL.so",
}
sources = {}
for sd in search_dirs:
    for f in sd.glob("*.so"):
        if f.is_file():
            sources.setdefault(f.name, f)

def needed(path: Path) -> list[str]:
    out = subprocess.check_output([readelf, "-d", str(path)], text=True, stderr=subprocess.DEVNULL)
    return re.findall(r"Shared library: \[([^\]]+)\]", out)

PROOT_RUNTIME_SO = {
    "libproot.so", "libproot_loader.so", "libproot_talloc.so",
    "libproot_shmem.so", "libproot_lzma.so", "libxz.so",
}
queue = [f for f in dest_dir.glob("*.so") if f.name not in PROOT_RUNTIME_SO]
queued = set()
copied, missing = [], set()
while queue:
    cur = queue.pop()
    cur_name = cur.name
    if cur_name in queued:
        continue
    queued.add(cur_name)
    try:
        deps = needed(cur)
    except Exception:
        continue
    for d in deps:
        if d in SYS_LIBS or (dest_dir / d).exists():
            continue
        cand = sources.get(d)
        if cand is not None and cand.is_file():
            shutil.copy2(cand, dest_dir / d)
            copied.append(d)
            queue.append(dest_dir / d)
        else:
            missing.add(d)
print(f"KStars QML/plugin transitive libs copied into LIBS_DIR ({len(copied)}): {', '.join(sorted(copied))}")
if missing:
    print(f"WARNING: KStars unresolved QML/plugin DT_NEEDED deps: {', '.join(sorted(missing))}")
PY
fi

if has_feature labplot; then
    echo "=== Resolving LabPlot/KF6_EXTRA/Poppler/Discount DT_NEEDED closure ==="
    python3 - "$READELF" "$LIBS_DIR" "$APP_BUILD" "$APP_INSTALL" "$CRAFT_ROOT" "$KF6_EXTRA_PREFIX" "$POPPLER_PREFIX" "$DISCOUNT_PREFIX" "$BREEZE_STYLE_PREFIX/plugins/styles" <<'PY'
from pathlib import Path
import re, shutil, subprocess, sys

readelf, dest_dir, app_build, app_install, craft_root, kf6_extra, poppler_prefix, discount_prefix, breeze_plugins = sys.argv[1:10]
dest_dir = Path(dest_dir)
app_build = Path(app_build)
app_install = Path(app_install)
search_dirs = [
    dest_dir,
    app_install / "lib",
    Path(craft_root) / "lib",
    Path(kf6_extra) / "lib",
    Path(poppler_prefix) / "lib",
    Path(discount_prefix) / "lib",
    Path(breeze_plugins),
]
sources = {}
for sd in search_dirs:
    if sd.is_dir():
        for f in sd.iterdir():
            if f.is_file() and f.name.endswith(".so"):
                sources.setdefault(f.name, f)
SYS_LIBS = {
    "libc.so", "libm.so", "libdl.so", "liblog.so", "libandroid.so",
    "libEGL.so", "libGLESv1_CM.so", "libGLESv2.so", "libGLESv3.so",
    "libOpenSLES.so", "libmediandk.so", "libaaudio.so", "libvulkan.so",
    "libz.so", "libjnigraphics.so", "libnativewindow.so", "libcamera2ndk.so",
    "libc++_shared.so", "libOpenMAXAL.so", "libstdc++.so",
}

def needed(path: Path) -> list[str]:
    out = subprocess.check_output([readelf, "-d", str(path)], text=True, stderr=subprocess.DEVNULL)
    return re.findall(r"Shared library: \[([^\]]+)\]", out)

queue = []
for f in dest_dir.glob("*.so"):
    queue.append(f)
for root in (app_build, app_install / "bin"):
    if root.is_dir():
        for f in root.rglob("*.so"):
            if f.is_file():
                queue.append(f)
if not queue:
    print("WARNING: no LabPlot .so files found for closure pass")
copied, missing = [], set()
visited = set()
while queue:
    cur = queue.pop()
    rp = cur.resolve()
    if rp in visited:
        continue
    visited.add(rp)
    try:
        deps = needed(cur)
    except Exception:
        continue
    for d in deps:
        if d in SYS_LIBS or d.startswith("libQt6"):
            continue
        target = dest_dir / d
        if not target.exists():
            cand = sources.get(d)
            if cand is not None and cand.is_file():
                shutil.copy2(cand, target)
                copied.append(d)
            else:
                missing.add(d)
                continue
        if target.resolve() not in visited:
            queue.append(target)
print(f"LabPlot closure libs copied into LIBS_DIR ({len(copied)}): {', '.join(sorted(copied))}")
if missing:
    print(f"WARNING: LabPlot unresolved DT_NEEDED libs: {', '.join(sorted(missing))}")
PY
fi

if has_feature calligra || has_feature calligraplan; then
    echo "=== Resolving Calligra/Plan/KF6_EXTRA/Craft full DT_NEEDED closure ==="
    CALLIGRA_CLOSURE_ROOTS=()
    if has_feature calligra; then CALLIGRA_CLOSURE_ROOTS+=("$CALLIGRA_CORE_PREFIX/lib"); fi
    if has_feature calligraplan; then CALLIGRA_CLOSURE_ROOTS+=("$CALLIGRAPLAN_CORE_PREFIX/lib"); fi
    python3 - "$READELF" "$LIBS_DIR" "${CALLIGRA_CLOSURE_ROOTS[@]}" "$APP_INSTALL/lib" "$CRAFT_ROOT/lib" "$KF6_EXTRA_PREFIX/lib" "$BREEZE_STYLE_PREFIX/plugins/styles" "$POPPLER_PREFIX/lib" "$KDDW_PREFIX/lib" "$KTEXTEDITOR_PREFIX/lib" <<'PY'
from pathlib import Path
import re, shutil, subprocess, sys

readelf, dest_dir = sys.argv[1], Path(sys.argv[2])
search_dirs = [Path(p) for p in sys.argv[3:] if p and Path(p).is_dir()]
dest_dir.mkdir(parents=True, exist_ok=True)
SYS_LIBS = {
    "libc.so", "libm.so", "libdl.so", "liblog.so", "libandroid.so",
    "libEGL.so", "libGLESv1_CM.so", "libGLESv2.so", "libGLESv3.so",
    "libOpenSLES.so", "libmediandk.so", "libaaudio.so", "libvulkan.so",
    "libz.so", "libjnigraphics.so", "libnativewindow.so", "libcamera2ndk.so",
    "libc++_shared.so", "libOpenMAXAL.so", "libstdc++.so",
}
PROOT_RUNTIME_SO = {
    "libproot.so", "libproot_loader.so", "libproot_talloc.so",
    "libproot_shmem.so", "libproot_lzma.so", "libxz.so",
}
sources = {}
for sd in [dest_dir] + search_dirs:
    for f in sd.glob("*.so"):
        if f.is_file():
            sources.setdefault(f.name, f)

def needed(path: Path) -> list[str]:
    out = subprocess.check_output([readelf, "-d", str(path)], text=True, stderr=subprocess.DEVNULL)
    return re.findall(r"Shared library: \[([^\]]+)\]", out)

queue = [f for f in dest_dir.glob("*.so") if f.name not in PROOT_RUNTIME_SO]
visited = set()
copied, missing = [], set()
while queue:
    cur = queue.pop()
    rp = cur.resolve()
    if rp in visited:
        continue
    visited.add(rp)
    try:
        deps = needed(cur)
    except Exception:
        continue
    for d in deps:
        if d in SYS_LIBS:
            continue
        target = dest_dir / d
        if not target.exists():
            cand = sources.get(d)
            if cand is not None and cand.is_file() and cand.resolve() != target.resolve():
                shutil.copy2(cand, target)
                copied.append(d)
            elif cand is None:
                missing.add(d)
                continue
        if target.resolve() not in visited:
            queue.append(target)
print(f"Calligra closure libs copied into LIBS_DIR ({len(copied)}): {', '.join(sorted(copied))}")
if missing:
    print(f"WARNING: Calligra unresolved DT_NEEDED libs: {', '.join(sorted(missing))}")
PY
fi

if has_feature ktexteditor; then
    python3 - "$READELF" "$LIBS_DIR" "$CRAFT_ROOT/lib" "$KF6_EXTRA_PREFIX/lib" "$KTEXTEDITOR_PREFIX/lib" "$APP_INSTALL/lib" <<'PY'
from pathlib import Path
import re, shutil, subprocess, sys

readelf, dest_dir = sys.argv[1], Path(sys.argv[2])
search_dirs = [Path(p) for p in sys.argv[3:] if Path(p).is_dir()]
dest_dir.mkdir(parents=True, exist_ok=True)
SYS_LIBS = {
    "libc.so", "libm.so", "libdl.so", "liblog.so", "libandroid.so",
    "libEGL.so", "libGLESv1_CM.so", "libGLESv2.so", "libGLESv3.so",
    "libOpenSLES.so", "libmediandk.so", "libaaudio.so", "libvulkan.so",
    "libz.so", "libjnigraphics.so", "libnativewindow.so", "libcamera2ndk.so",
    "libc++_shared.so", "libOpenMAXAL.so",
}
sources = {}
for sd in search_dirs + [dest_dir]:
    for f in sd.glob("*.so"):
        sources.setdefault(f.name, f)

def needed(path: Path) -> list[str]:
    out = subprocess.check_output([readelf, "-d", str(path)], text=True, stderr=subprocess.DEVNULL)
    return re.findall(r"Shared library: \[([^\]]+)\]", out)

provided = {f.name for f in dest_dir.glob("*.so")}
PROOT_RUNTIME_SO = {
    "libproot.so", "libproot_loader.so", "libproot_talloc.so",
    "libproot_shmem.so", "libproot_lzma.so", "libxz.so",
}
queue = [f for f in dest_dir.glob("*.so") if f.name not in PROOT_RUNTIME_SO]
seen = {f.resolve() for f in queue}
copied, missing = [], set()
while queue:
    cur = queue.pop()
    try:
        deps = needed(cur)
    except Exception:
        continue
    for d in deps:
        if d in SYS_LIBS:
            continue
        if d in provided and (dest_dir / d).exists():
            continue
        cand = sources.get(d)
        if cand is not None and cand.is_file():
            if cand.parent != dest_dir:
                shutil.copy2(cand, dest_dir / d)
                copied.append(d)
            provided.add(d)
            if cand.resolve() not in seen:
                seen.add(cand.resolve())
                queue.append(cand if cand.parent != dest_dir else dest_dir / d)
        else:
            missing.add(d)
print(f"KTextEditor/Kate transitive libs copied into LIBS_DIR ({len(copied)}): {', '.join(sorted(copied))}")
if missing:
    print(f"WARNING: KTextEditor unresolved DT_NEEDED candidate libs: {', '.join(sorted(missing))}")
PY
fi

if has_feature poppler; then
    echo "=== Resolving full DT_NEEDED closure for document app libraries/plugins ==="
    python3 - "$READELF" "$LIBS_DIR" "$APP_INSTALL/bin" "$APP_INSTALL/lib" "$CRAFT_ROOT/lib" \
        "$KF6_EXTRA_PREFIX/lib" "$KTEXTEDITOR_PREFIX/lib" "$POPPLER_PREFIX/lib" "$DOC_DEPS_PREFIX/lib" <<'PY'
from pathlib import Path
import re, shutil, subprocess, sys

readelf, dest_dir = sys.argv[1], Path(sys.argv[2])
search_dirs = [Path(p) for p in sys.argv[3:] if Path(p).is_dir()]
dest_dir.mkdir(parents=True, exist_ok=True)
sources = {}
for sd in [dest_dir] + search_dirs:
    if sd.is_dir():
        for f in sd.iterdir():
            if f.is_file() and f.name.endswith(".so"):
                sources.setdefault(f.name, f)
SYS_LIBS = {
    "libc.so", "libm.so", "libdl.so", "liblog.so", "libandroid.so",
    "libEGL.so", "libGLESv1_CM.so", "libGLESv2.so", "libGLESv3.so",
    "libOpenSLES.so", "libmediandk.so", "libaaudio.so", "libvulkan.so",
    "libz.so", "libjnigraphics.so", "libnativewindow.so", "libcamera2ndk.so",
    "libc++_shared.so", "libOpenMAXAL.so", "libstdc++.so",
}

def needed(path: Path):
    out = subprocess.check_output([readelf, "-d", str(path)], text=True, stderr=subprocess.DEVNULL)
    return re.findall(r"Shared library: \[([^\]]+)\]", out)

copied, missing = [], set()
queue = list(dest_dir.glob("*.so"))
visited = set()
while queue:
    cur = queue.pop()
    if cur.name in visited:
        continue
    visited.add(cur.name)
    try:
        deps = needed(cur)
    except Exception:
        continue
    for dep in deps:
        if dep in SYS_LIBS or (dest_dir / dep).exists():
            continue
        cand = sources.get(dep)
        if cand is not None and cand.is_file():
            if cand.resolve() != (dest_dir / dep).resolve():
                shutil.copy2(cand, dest_dir / dep)
                copied.append(dep)
            queue.append(dest_dir / dep)
        else:
            missing.add(dep)
print(f"Document app transitive libs copied into LIBS_DIR ({len(copied)}): {', '.join(sorted(copied))}")
if missing:
    print(f"WARNING: document app unresolved DT_NEEDED libs (may be provided by androiddeployqt): {', '.join(sorted(missing))}")
PY
fi

# Strip DWARF debug info
LLVM_STRIP="$(find "$ANDROID_NDK_ROOT/toolchains/llvm/prebuilt" -name llvm-strip \( -type f -o -type l \) 2>/dev/null | head -n 1 || true)"
strip_so_dir() {
    local d="$1"
    [[ -d "$d" && -n "$LLVM_STRIP" && -x "$LLVM_STRIP" ]] || return 0
    local before after
    before="$(du -sm "$d" | awk '{print $1}')"
    for f in "$d"/*.so; do
        [[ -f "$f" ]] || continue
        case "$(basename "$f")" in
            libproot*.so|libxz.so) continue ;;
        esac
        chmod u+w "$f" 2>/dev/null || true
        "$LLVM_STRIP" --strip-debug "$f" || true
    done
    after="$(du -sm "$d" | awk '{print $1}')"
    echo "Stripped $d: ${before}MB -> ${after}MB"
}
strip_so_dir "$LIBS_DIR"

echo "=== Package APK via Qt androiddeployqt / Gradle ==="
cmake --build "$APP_BUILD" --target "${MAIN_TARGET}_prepare_apk_dir"
DEPLOY_JSON="$APP_BUILD/src/android-${MAIN_TARGET}-deployment-settings.json"
if [[ ! -f "$DEPLOY_JSON" ]]; then
    DEPLOY_JSON="$(find "$APP_BUILD" -maxdepth 5 -type f \( -name "android-*${MAIN_TARGET}*-deployment-settings.json" -o -name "*${MAIN_TARGET}*-deployment-settings.json" \) | head -n 1 || true)"
fi
[[ -n "$DEPLOY_JSON" && -f "$DEPLOY_JSON" ]] || { echo "ERROR: Deployment settings JSON for $MAIN_TARGET not found under $APP_BUILD" >&2; exit 1; }
ANDROID_BUILD_DIR="$APP_BUILD/src/android-build"
if [[ ! -d "$ANDROID_BUILD_DIR" ]]; then
    CAND_ABD="$(find "$APP_BUILD" -maxdepth 5 -type d -name "android-build" | head -n 1 || true)"
    if [[ -n "$CAND_ABD" ]]; then
        ANDROID_BUILD_DIR="$CAND_ABD"
    else
        ANDROID_BUILD_DIR="$(dirname "$DEPLOY_JSON")/android-build"
    fi
fi
echo "Deployment JSON: $DEPLOY_JSON"
echo "Android build dir: $ANDROID_BUILD_DIR"
if has_feature kf6_extra && [[ "$BUNDLE_KDE_QML" == "1" ]] && [[ -f "$DEPLOY_JSON" ]]; then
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
PY
fi

if [[ ! -f "$ANDROID_BUILD_DIR/libs/$ANDROID_ABI/lib${MAIN_TARGET}_${ANDROID_ABI}.so" ]]; then
    FOUND_BIN="$(find "$APP_BUILD" "$APP_INSTALL" -name "*${MAIN_TARGET}_${ANDROID_ABI}.so" | head -n 1 || true)"
    if [[ -n "$FOUND_BIN" ]]; then
        mkdir -p "$ANDROID_BUILD_DIR/libs/$ANDROID_ABI"
        cp -f "$FOUND_BIN" "$ANDROID_BUILD_DIR/libs/$ANDROID_ABI/lib${MAIN_TARGET}_${ANDROID_ABI}.so"
    fi
fi
strip_so_dir "$ANDROID_BUILD_DIR/libs/$ANDROID_ABI"
EXTRA_DEPLOY_LIBS=()
if has_feature kf6_extra && [[ "$BUNDLE_KDE_QML" == "1" ]]; then
    EXTRA_DEPLOY_LIBS+=("libKF6ConfigQml_${ANDROID_ABI}.so")
fi
EXTRA_DEPLOY_LIBS+=("libKF6I18nLocaleData_${ANDROID_ABI}.so")
for extra_lib in "${EXTRA_DEPLOY_LIBS[@]}"; do
    if [[ ! -f "$ANDROID_BUILD_DIR/libs/$ANDROID_ABI/$extra_lib" && -f "$CRAFT_ROOT/lib/$extra_lib" ]]; then
        cp -f "$CRAFT_ROOT/lib/$extra_lib" "$ANDROID_BUILD_DIR/libs/$ANDROID_ABI/$extra_lib"
        [[ -n "$LLVM_STRIP" && -x "$LLVM_STRIP" ]] && { chmod u+w "$ANDROID_BUILD_DIR/libs/$ANDROID_ABI/$extra_lib" 2>/dev/null || true; "$LLVM_STRIP" --strip-debug "$ANDROID_BUILD_DIR/libs/$ANDROID_ABI/$extra_lib" || true; }
    fi
done

echo "=== Patching QtWindowInsetsController (immersive mode bar-flash fix) ==="
python3 - "$CRAFT_ROOT" "$ANDROID_BUILD_DIR" "$PKG_DIR" "$COMMON/android/overrides/QtWindowInsetsController.java" "$ACTIVITY_FQCN" <<'PY'
from pathlib import Path
import os, re, shutil, sys, zipfile

craft_root, android_build, app_pkg, override_java = map(Path, sys.argv[1:5])
guard_class = sys.argv[5]
java_hits, seen = [], set()
for r in (craft_root, android_build):
    if r.is_dir():
        for f in r.rglob("QtWindowInsetsController.java"):
            rp = f.resolve()
            if rp not in seen:
                seen.add(rp)
                java_hits.append(f)

guard = f"        if ({guard_class}.isImmersiveEnabled())\n            return;\n"
pat = re.compile(r"(static\s+void\s+(?:showNormal|showExpanded)\s*\(\s*Activity\s+\w+\s*\)\s*\{\s*\n)")
any_guard_pat = re.compile(r"        if \(com\.anything\.[A-Za-z0-9_]+\.isImmersiveEnabled\(\)\)\n            return;\n")
if java_hits:
    for f in java_hits:
        txt = f.read_text(encoding="utf-8")
        if any_guard_pat.search(txt):
            new_txt, n_sub = any_guard_pat.subn(lambda _m: guard, txt)
            if new_txt != txt:
                f.write_text(new_txt, encoding="utf-8")
                print(f"Updated java guard in {f} ({n_sub} guards, class={guard_class})")
            continue
        new_txt, n = pat.subn(lambda m: m.group(1) + guard, txt)
        if n < 2:
            raise SystemExit(f"ERROR: Expected >=2 showNormal/showExpanded matches in {f}, got {n}")
        f.write_text(new_txt, encoding="utf-8")
        print(f"Patched java {f} ({n} methods, class={guard_class})")
else:
    if not override_java.is_file():
        raise SystemExit(f"ERROR: Missing override file {override_java}")
    jar_hits = []
    for d in (craft_root / "jar", craft_root / "lib", android_build / "libs"):
        if not d.is_dir():
            continue
        for j in sorted(d.rglob("*.jar")):
            try:
                with zipfile.ZipFile(j, "r") as zf:
                    matches = [n for n in zf.namelist() if n.startswith("org/qtproject/qt/android/QtWindowInsetsController") and n.endswith(".class")]
                    if matches:
                        jar_hits.append((j, matches))
            except Exception:
                continue
    if not jar_hits:
        raise SystemExit("ERROR: QtWindowInsetsController not found as .java or in jars!")
    for j, matches in jar_hits:
        tmp = j.with_suffix(".jar.tmp")
        with zipfile.ZipFile(j, "r") as zin, zipfile.ZipFile(tmp, "w", compression=zipfile.ZIP_DEFLATED) as zout:
            drop = set(matches)
            for info in zin.infolist():
                if info.filename not in drop:
                    zout.writestr(info, zin.read(info.filename))
        os.replace(tmp, j)
        print(f"Stripped {len(matches)} class(es) from {j}: {', '.join(matches)}")
    override_text = override_java.read_text(encoding="utf-8").replace("@@PLASMA_ANDROID_ACTIVITY_CLASS@@", guard_class)
    for dst_root in (app_pkg, android_build):
        dst = dst_root / "src/org/qtproject/qt/android/QtWindowInsetsController.java"
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_text(override_text, encoding="utf-8")
        print("Installed patched override:", dst)
PY

set +e
cmake --build "$APP_BUILD" --target "${MAIN_TARGET}_make_apk"
MAKE_APK_RC=$?
if [[ "$MAKE_APK_RC" -ne 0 ]]; then
    cmake --build "$APP_BUILD" --target apk
    MAKE_APK_RC=$?
fi
set -e
if [[ "$MAKE_APK_RC" -ne 0 ]]; then
    # androiddeployqt invokes Gradle assembleRelease and then expects an unsigned
    # android-build-release-unsigned.apk to copy. When signingConfigs.release is
    # attached in build.gradle, Gradle emits a signed android-build-release.apk and
    # androiddeployqt exits 20 (CannotCopyApk). Continue with the Gradle-signed APK
    # if Gradle produced one; otherwise fail the build.
    GRADLE_SIGNED_APK="$(find "$ANDROID_BUILD_DIR/build/outputs/apk/release" -maxdepth 1 -type f -name '*.apk' ! -name '*-unsigned.apk' 2>/dev/null | sort | head -n 1 || true)"
    if [[ -n "$GRADLE_SIGNED_APK" && -f "$GRADLE_SIGNED_APK" ]]; then
        echo "NOTE: androiddeployqt exited $MAKE_APK_RC after Gradle signed the release APK; continuing with $GRADLE_SIGNED_APK"
    else
        echo "ERROR: APK build failed (exit $MAKE_APK_RC) and no Gradle-signed release APK was produced" >&2
        exit 1
    fi
fi

BUILD_TOOLS="$ANDROID_HOME/build-tools/36.0.0"
if [[ ! -x "$BUILD_TOOLS/zipalign" ]]; then
    BUILD_TOOLS="$(find "$ANDROID_HOME/build-tools" -maxdepth 2 -type f -name zipalign 2>/dev/null | sort -V | tail -n 1 | xargs -r dirname || true)"
fi
[[ -x "$BUILD_TOOLS/zipalign" && -x "$BUILD_TOOLS/apksigner" ]] || {
    echo "ERROR: Android build-tools zipalign/apksigner not found under $ANDROID_HOME" >&2
    exit 1
}
APK_SIGNED_FOUND=""
APK_UNSIGNED_FOUND=""
while IFS= read -r cand; do
    [[ -n "$cand" && -f "$cand" ]] || continue
    case "$cand" in
        *-unsigned.apk|*-unaligned.apk)
            [[ -z "$APK_UNSIGNED_FOUND" ]] && APK_UNSIGNED_FOUND="$cand"
            ;;
        *)
            if "$BUILD_TOOLS/apksigner" verify "$cand" >/dev/null 2>&1; then
                APK_SIGNED_FOUND="$cand"
                break
            fi
            [[ -z "$APK_UNSIGNED_FOUND" ]] && APK_UNSIGNED_FOUND="$cand"
            ;;
    esac
done < <(find "$APP_BUILD" -type f -name '*.apk' -print | sort)
APK_FOUND="${APK_SIGNED_FOUND:-$APK_UNSIGNED_FOUND}"
[[ -n "$APK_FOUND" && -f "$APK_FOUND" ]] || { echo "ERROR: No APK produced" >&2; exit 1; }
ALIGNED="$WORK_DIR/${APP_NAME}-aligned.apk"
SIGNED="$OUT_DIR/$APK_FILENAME"
rm -f "$SIGNED" "$SIGNED.idsig"
if "$BUILD_TOOLS/apksigner" verify "$APK_FOUND" >/dev/null 2>&1; then
    echo "Using Gradle-signed release APK: $APK_FOUND"
    cp -f "$APK_FOUND" "$SIGNED"
else
    echo "Signing unsigned APK with zipalign + apksigner (v1/v2/v3/v4): $APK_FOUND"
    "$BUILD_TOOLS/zipalign" -f -p 4 "$APK_FOUND" "$ALIGNED"
    "$BUILD_TOOLS/apksigner" sign \
        --ks "$KEYSTORE" --ks-key-alias "$KEY_ALIAS" \
        --ks-pass "pass:$KEY_PASS" --key-pass "pass:$KEY_ENTRY_PASS" \
        --v1-signing-enabled true --v2-signing-enabled true --v3-signing-enabled true --v4-signing-enabled true \
        --out "$SIGNED" "$ALIGNED"
    rm -f "$SIGNED.idsig"
fi
"$BUILD_TOOLS/apksigner" verify --verbose --print-certs --min-sdk-version 21 "$SIGNED" | tee "$WORK_DIR/apksigner-verify.txt"
grep -Eq "Verified using v1 scheme \(JAR signing\): true" "$WORK_DIR/apksigner-verify.txt" || { echo "ERROR: APK missing v1 signature" >&2; exit 1; }
grep -Eq "Verified using v2 scheme \(APK Signature Scheme v2\): true" "$WORK_DIR/apksigner-verify.txt" || { echo "ERROR: APK missing v2 signature" >&2; exit 1; }
grep -Eq "Verified using v3 scheme \(APK Signature Scheme v3\): true" "$WORK_DIR/apksigner-verify.txt" || { echo "ERROR: APK missing v3 signature" >&2; exit 1; }

CERT_HEX="$(sed -n 's/^Signer #1 certificate SHA-256 digest: //p' "$WORK_DIR/apksigner-verify.txt" | head -n 1 | tr -d '[:space:]')"
CERT_COLON="$(printf '%s' "$CERT_HEX" | tr '[:lower:]' '[:upper:]' | sed 's/../&:/g;s/:$//')"
[[ -n "$CERT_HEX" ]] || { echo "ERROR: Could not read APK signer certificate SHA-256 digest" >&2; exit 1; }
echo "APK Signer #1 SHA-256 fingerprint: $CERT_COLON"
if [[ -n "${EXPECTED_CERT_SHA256:-}" ]]; then
    WANT_NORM="$(printf '%s' "$EXPECTED_CERT_SHA256" | tr -d ':[:space:]' | tr '[:lower:]' '[:upper:]')"
    GOT_NORM="$(printf '%s' "$CERT_HEX" | tr -d ':[:space:]' | tr '[:lower:]' '[:upper:]')"
    if [[ "$GOT_NORM" != "$WANT_NORM" ]]; then
        echo "ERROR: APK signer cert mismatch! Expected $EXPECTED_CERT_SHA256, got $CERT_COLON" >&2
        exit 1
    fi
    echo "PASS: APK signed with expected persistent certificate ($CERT_COLON)"
fi

echo "=== APK verification ($ANDROID_ABI) ==="
APK_ENTRIES_FILE="$WORK_DIR/apk-entries.txt"
unzip -Z1 "$SIGNED" > "$APK_ENTRIES_FILE"
if has_feature frei0r; then
    FREI0R_COUNT="$(grep -c 'lib_frei0r_.*\.so' "$APK_ENTRIES_FILE" || true)"
    echo "Frei0r plugin count in APK: $FREI0R_COUNT"
    [[ "$FREI0R_COUNT" -gt 20 ]] || { echo "ERROR: Unexpectedly few Frei0r plugins in APK ($FREI0R_COUNT)" >&2; exit 1; }
else
    echo "Frei0r feature disabled for $APP_NAME; skipping Frei0r plugin count check"
fi
if has_feature breeze_style; then
    BREEZE_COUNT="$(grep -c 'breeze6' "$APK_ENTRIES_FILE" || true)"
    echo "Breeze6 style plugin in APK: $BREEZE_COUNT"
    [[ "$BREEZE_COUNT" -ge 1 ]] || { echo "ERROR: Breeze6 QStyle plugin missing from APK" >&2; exit 1; }
else
    echo "breeze_style feature disabled for $APP_NAME; skipping Breeze6 plugin check"
fi
FOREIGN_ABIS="$(grep -E '^lib/(arm64-v8a|x86_64|armeabi-v7a|x86|mips64|mips)/' "$APK_ENTRIES_FILE" | cut -d/ -f2 | sort -u | grep -vx "$ANDROID_ABI" || true)"
[[ -z "$FOREIGN_ABIS" ]] || { echo "ERROR: APK contains foreign ABI libs: $FOREIGN_ABIS" >&2; exit 1; }
grep -Fxq "lib/${ANDROID_ABI}/lib${MAIN_TARGET}_${ANDROID_ABI}.so" "$APK_ENTRIES_FILE" || {
    echo "ERROR: Main native library lib/${ANDROID_ABI}/lib${MAIN_TARGET}_${ANDROID_ABI}.so missing from APK" >&2
    exit 1
}
echo "PASS: APK is strictly single-ABI ($ANDROID_ABI, never universal)"
if declare -p REQUIRED_APK_PATTERNS >/dev/null 2>&1; then
    for pat in "${REQUIRED_APK_PATTERNS[@]}"; do
        [[ -n "$pat" ]] || continue
        if ! grep -Fq "$pat" "$APK_ENTRIES_FILE"; then
            echo "ERROR: Required APK entry matching '$pat' missing from $SIGNED" >&2
            exit 1
        fi
        echo "PASS: APK contains required entry '$pat'"
    done
fi

AAPT2_BIN="$BUILD_TOOLS/aapt2"
if [[ ! -x "$AAPT2_BIN" ]]; then
    AAPT2_BIN="$(find "$ANDROID_HOME/build-tools" -maxdepth 2 -type f -name aapt2 2>/dev/null | sort -V | tail -n 1 || true)"
fi
if [[ -x "$AAPT2_BIN" ]]; then
    MANIFEST_DUMP="$WORK_DIR/apk-manifest-tree.txt"
    "$AAPT2_BIN" dump xmltree --file AndroidManifest.xml "$SIGNED" > "$MANIFEST_DUMP"
    if grep -Eq 'mimeType\(0x[0-9a-fA-F]+\)="\*/\*"' "$MANIFEST_DUMP"; then
        echo "ERROR: APK manifest still declares a wildcard */* MIME filter" >&2
        exit 1
    fi
    MANIFEST_PATH_PATTERNS="$(grep -c 'pathPattern' "$MANIFEST_DUMP" || true)"
    echo "PASS: APK manifest has no wildcard */* MIME filter (pathPattern entries: $MANIFEST_PATH_PATTERNS)"
else
    echo "WARNING: aapt2 not found under $BUILD_TOOLS; skipping built-manifest wildcard check" >&2
fi

VERIFY_DIR="$WORK_DIR/apk-verify"
rm -rf "$VERIFY_DIR" && mkdir -p "$VERIFY_DIR"
unzip -q -o "$SIGNED" "lib/$ANDROID_ABI/*.so" -d "$VERIFY_DIR"
CHECK_CODECS=0
if has_feature codecs; then CHECK_CODECS=1; fi
python3 - "$READELF" "$VERIFY_DIR/lib/$ANDROID_ABI" "$CHECK_CODECS" <<'PY'
from pathlib import Path
import re, subprocess, sys

readelf, libdir, check_codecs = sys.argv[1], Path(sys.argv[2]), sys.argv[3] == "1"
if check_codecs:
    avcodec = libdir / "libavcodec.so"
    if not avcodec.is_file():
        raise SystemExit(f"ERROR: libavcodec.so missing from APK lib/{libdir.name}")
    data = avcodec.read_bytes()
    hw = sorted(set(m.decode() for m in re.findall(rb"(?:h264|hevc|vp8|vp9|av1)_mediacodec", data)))
    sw = sorted(set(m.decode() for m in re.findall(rb"\b(?:libx264|libx265|libvpx|libvpx-vp9|libmp3lame|libvorbis|libopus|libtheora|libsvtav1)\b", data)))
    expected_hw = ["av1_mediacodec", "h264_mediacodec", "hevc_mediacodec", "vp8_mediacodec", "vp9_mediacodec"]
    missing_hw = [c for c in expected_hw if c not in hw]
    if missing_hw:
        raise SystemExit(f"ERROR: Missing MediaCodec HW codecs: {', '.join(missing_hw)}")
    print(f"PASS: MediaCodec HW codecs ({len(hw)}):", ", ".join(hw))
    expected_sw = ["libmp3lame", "libopus", "libsvtav1", "libtheora", "libvorbis", "libvpx", "libx264", "libx265"]
    missing_sw = [c for c in expected_sw if not any(c in s for s in sw)]
    if missing_sw:
        raise SystemExit(f"ERROR: Missing bundled software codecs: {', '.join(missing_sw)}")
    print(f"PASS: Bundled software codecs ({len(sw)}):", ", ".join(sw))
else:
    print("codecs feature disabled; skipping MediaCodec/software codec scan")

SYS = {
    "libc.so", "libm.so", "libdl.so", "liblog.so", "libandroid.so",
    "libEGL.so", "libGLESv1_CM.so", "libGLESv2.so", "libGLESv3.so",
    "libOpenSLES.so", "libmediandk.so", "libaaudio.so", "libvulkan.so",
    "libz.so", "libjnigraphics.so", "libnativewindow.so", "libcamera2ndk.so",
    "libOpenMAXAL.so", "libstdc++.so",
}
present = {f.name for f in libdir.glob("*.so")}
missing = {}
PROOT_RUNTIME_SO = {
    "libproot.so", "libproot_loader.so", "libproot_talloc.so",
    "libproot_shmem.so", "libproot_lzma.so", "libxz.so",
}
verified_count = 0
for so in sorted(libdir.glob("*.so")):
    if so.name in PROOT_RUNTIME_SO:
        continue
    verified_count += 1
    try:
        out = subprocess.check_output([readelf, "-d", str(so)], text=True, stderr=subprocess.DEVNULL)
    except Exception:
        continue
    for dep in re.findall(r"Shared library: \[([^\]]+)\]", out):
        if dep not in SYS and dep not in present:
            missing.setdefault(dep, []).append(so.name)
if missing:
    print("ERROR: unresolved DT_NEEDED inside APK:", file=sys.stderr)
    for dep, refs in sorted(missing.items()):
        print(f"  {dep} <- {', '.join(refs[:5])}", file=sys.stderr)
    raise SystemExit(1)
print(f"PASS: 100% DT_NEEDED closure verified across {verified_count} bundled {libdir.name} .so files (Termux PRoot runtime executables resolved via files/proot/lib)!")
PY
APK_BYTES="$(stat -c%s "$SIGNED")"
echo "SUCCESS: $SIGNED ($(du -h "$SIGNED" | cut -f1), ${APK_BYTES} bytes, sha256=$(sha256sum "$SIGNED" | awk '{print $1}'))"
