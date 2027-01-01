#!/usr/bin/env bash
# Adapter hook for Calligra Sheets on Android.
set -Eeuo pipefail

APP="${1:-calligrasheets}"
TITLE="${2:-Calligra Sheets}"
SRC="${3:-source/calligrasheets}"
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

# Stage shared Plasma/Breeze bridge + thin Calligra Android wrapper sources
rm -rf "$SRC_ABS/src/android"
mkdir -p "$SRC_ABS/src/android"
cp -f "$COMMON/plasma_android.h" "$SRC_ABS/src/android/plasma_android.h"
cp -f "$ADAPTER/android/cpp/calligrasheets_android_bridge.h" "$SRC_ABS/src/android/"
cp -f "$ADAPTER/android/cpp/calligrasheets_android_bridge.cpp" "$SRC_ABS/src/android/"
cp -f "$ADAPTER/android/cpp/main.cpp.template" "$SRC_ABS/src/main.cpp"

# Stage Android Gradle/Manifest/res/Java package source
rm -rf "$SRC_ABS/android-calligrasheets"
mkdir -p "$SRC_ABS/android-calligrasheets"
cp -a "$ADAPTER/android/." "$SRC_ABS/android-calligrasheets/"
rm -rf "$SRC_ABS/android-calligrasheets/cpp"

cat > "$SRC_ABS/CMakeLists.txt" <<'CMAKE_EOF'
cmake_minimum_required(VERSION 3.21)
project(calligrasheets_android LANGUAGES CXX)
set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)

find_package(ECM REQUIRED NO_MODULE)
list(APPEND CMAKE_MODULE_PATH "${ECM_MODULE_PATH}")

if(NOT DEFINED CALLIGRA_CORE_PREFIX OR CALLIGRA_CORE_PREFIX STREQUAL "")
    if(DEFINED ENV{CALLIGRA_CORE_PREFIX})
        set(CALLIGRA_CORE_PREFIX "$ENV{CALLIGRA_CORE_PREFIX}")
    endif()
endif()
if(NOT CALLIGRA_CORE_PREFIX OR NOT EXISTS "${CALLIGRA_CORE_PREFIX}/lib/libkomain.so")
    message(FATAL_ERROR "Shared Calligra core prefix not found: '${CALLIGRA_CORE_PREFIX}'")
endif()

find_package(Qt6 REQUIRED COMPONENTS Core Gui Network PrintSupport Svg Widgets Xml)
find_package(KF6 REQUIRED COMPONENTS Completion Config CoreAddons GuiAddons I18n IconThemes TextWidgets WidgetsAddons XmlGui)

qt_add_executable(calligrasheets
    src/main.cpp
    src/android/calligrasheets_android_bridge.cpp
)
set_target_properties(calligrasheets PROPERTIES
    PREFIX "lib"
    OUTPUT_NAME "calligrasheets"
    QT_ANDROID_PACKAGE_SOURCE_DIR "${CMAKE_CURRENT_SOURCE_DIR}/android-calligrasheets"
    QT_ANDROID_MIN_SDK_VERSION 28
    QT_ANDROID_TARGET_SDK_VERSION 36
)

execute_process(
    COMMAND find "${CALLIGRA_CORE_PREFIX}/include/android" -type d
    OUTPUT_VARIABLE _calligra_inc_scan
    OUTPUT_STRIP_TRAILING_WHITESPACE
)
string(REPLACE "\n" ";" _calligra_inc_dirs "${_calligra_inc_scan}")
set(_calligra_inc_priority
    "${CMAKE_CURRENT_SOURCE_DIR}/src/android"
    "${CALLIGRA_CORE_PREFIX}/include/android/libs/main"
    "${CALLIGRA_CORE_PREFIX}/include/android/libs/widgets"
    "${CALLIGRA_CORE_PREFIX}/include/android/libs/widgetutils"
    "${CALLIGRA_CORE_PREFIX}/include/android/libs/flake"
    "${CALLIGRA_CORE_PREFIX}/include/android/libs/odf"
    "${CALLIGRA_CORE_PREFIX}/include/android/libs/store"
    "${CALLIGRA_CORE_PREFIX}/include/android/libs/text"
    "${CALLIGRA_CORE_PREFIX}/include/android/libs/textlayout"
    "${CALLIGRA_CORE_PREFIX}/include/android/libs/plugin"
    "${CALLIGRA_CORE_PREFIX}/include/android/libs/kundo2"
    "${CALLIGRA_CORE_PREFIX}/include/android"
)
foreach(_d IN LISTS _calligra_inc_dirs)
    if(NOT _d IN_LIST _calligra_inc_priority)
        list(APPEND _calligra_inc_priority "${_d}")
    endif()
endforeach()
target_include_directories(calligrasheets PRIVATE ${_calligra_inc_priority})
target_link_directories(calligrasheets PRIVATE "${CALLIGRA_CORE_PREFIX}/lib")
target_link_libraries(calligrasheets PRIVATE
    Qt6::Core Qt6::Gui Qt6::Widgets Qt6::Network Qt6::PrintSupport Qt6::Svg Qt6::Xml
    KF6::Completion KF6::ConfigCore KF6::CoreAddons KF6::GuiAddons KF6::I18n KF6::IconThemes KF6::TextWidgets KF6::WidgetsAddons KF6::XmlGui
    "${CALLIGRA_CORE_PREFIX}/lib/libkomain.so"
)
CMAKE_EOF

# Apply app-specific idempotent wrapper patches
python3 "$ADAPTER/patch_calligrasheets.py" "$SRC_ABS"

echo "Prepared Calligra Sheets Android wrapper at $SRC_ABS (abi=${ABI:-unknown})"
