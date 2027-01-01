#!/usr/bin/env bash
# Adapter hook for Calligra Plan on Android.
set -Eeuo pipefail

APP="${1:-calligraplan}"
TITLE="${2:-Calligra Plan}"
SRC="${3:-source/calligraplan}"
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

# Stage shared Plasma/Breeze bridge + thin Calligra Plan Android wrapper sources
rm -rf "$SRC_ABS/src/android"
mkdir -p "$SRC_ABS/src/android"
cp -f "$COMMON/plasma_android.h" "$SRC_ABS/src/android/plasma_android.h"
cp -f "$ADAPTER/android/cpp/calligraplan_android_bridge.h" "$SRC_ABS/src/android/"
cp -f "$ADAPTER/android/cpp/calligraplan_android_bridge.cpp" "$SRC_ABS/src/android/"
cp -f "$ADAPTER/android/cpp/main.cpp.template" "$SRC_ABS/src/main.cpp"

# Stage Android Gradle/Manifest/res/Java package source
rm -rf "$SRC_ABS/android-calligraplan"
mkdir -p "$SRC_ABS/android-calligraplan"
cp -a "$ADAPTER/android/." "$SRC_ABS/android-calligraplan/"
rm -rf "$SRC_ABS/android-calligraplan/cpp"

cat > "$SRC_ABS/CMakeLists.txt" <<'CMAKE_EOF'
cmake_minimum_required(VERSION 3.21)
project(calligraplan_android LANGUAGES CXX)
set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)

find_package(ECM REQUIRED NO_MODULE)
list(APPEND CMAKE_MODULE_PATH "${ECM_MODULE_PATH}")

if(NOT DEFINED CALLIGRAPLAN_CORE_PREFIX OR CALLIGRAPLAN_CORE_PREFIX STREQUAL "")
    if(DEFINED ENV{CALLIGRAPLAN_CORE_PREFIX})
        set(CALLIGRAPLAN_CORE_PREFIX "$ENV{CALLIGRAPLAN_CORE_PREFIX}")
    endif()
endif()
if(NOT CALLIGRAPLAN_CORE_PREFIX OR NOT EXISTS "${CALLIGRAPLAN_CORE_PREFIX}/lib/libcalligraplanmain.so")
    message(FATAL_ERROR "Shared Calligra Plan core prefix not found: '${CALLIGRAPLAN_CORE_PREFIX}'")
endif()

find_package(Qt6 REQUIRED COMPONENTS Core Gui Network PrintSupport Svg Widgets Xml)
find_package(KF6 REQUIRED COMPONENTS Completion Config CoreAddons GuiAddons I18n IconThemes TextWidgets WidgetsAddons XmlGui)

qt_add_executable(calligraplan
    src/main.cpp
    src/android/calligraplan_android_bridge.cpp
)
set_target_properties(calligraplan PROPERTIES
    PREFIX "lib"
    OUTPUT_NAME "calligraplan"
    QT_ANDROID_PACKAGE_SOURCE_DIR "${CMAKE_CURRENT_SOURCE_DIR}/android-calligraplan"
    QT_ANDROID_MIN_SDK_VERSION 28
    QT_ANDROID_TARGET_SDK_VERSION 36
)

execute_process(
    COMMAND find "${CALLIGRAPLAN_CORE_PREFIX}/include/android" -type d
    OUTPUT_VARIABLE _calligraplan_inc_scan
    OUTPUT_STRIP_TRAILING_WHITESPACE
)
string(REPLACE "\n" ";" _calligraplan_inc_dirs "${_calligraplan_inc_scan}")
set(_calligraplan_inc_priority
    "${CMAKE_CURRENT_SOURCE_DIR}/src/android"
    "${CALLIGRAPLAN_CORE_PREFIX}/include/android/libs/main"
    "${CALLIGRAPLAN_CORE_PREFIX}/include/android/plan"
    "${CALLIGRAPLAN_CORE_PREFIX}/include/android/libs/widgets"
    "${CALLIGRAPLAN_CORE_PREFIX}/include/android/libs/widgetutils"
    "${CALLIGRAPLAN_CORE_PREFIX}/include/android/libs/plugin"
    "${CALLIGRAPLAN_CORE_PREFIX}/include/android/libs/store"
    "${CALLIGRAPLAN_CORE_PREFIX}/include/android/libs/odf"
    "${CALLIGRAPLAN_CORE_PREFIX}/include/android/libs/kundo2"
    "${CALLIGRAPLAN_CORE_PREFIX}/include/android/libs/kernel"
    "${CALLIGRAPLAN_CORE_PREFIX}/include/android/libs/models"
    "${CALLIGRAPLAN_CORE_PREFIX}/include/android/libs/ui"
    "${CALLIGRAPLAN_CORE_PREFIX}/include/android"
)
foreach(_d IN LISTS _calligraplan_inc_dirs)
    if(NOT _d IN_LIST _calligraplan_inc_priority)
        list(APPEND _calligraplan_inc_priority "${_d}")
    endif()
endforeach()
target_include_directories(calligraplan PRIVATE ${_calligraplan_inc_priority})
target_link_directories(calligraplan PRIVATE "${CALLIGRAPLAN_CORE_PREFIX}/lib")
target_link_libraries(calligraplan PRIVATE
    Qt6::Core Qt6::Gui Qt6::Widgets Qt6::Network Qt6::PrintSupport Qt6::Svg Qt6::Xml
    KF6::Completion KF6::ConfigCore KF6::CoreAddons KF6::GuiAddons KF6::I18n KF6::IconThemes KF6::TextWidgets KF6::WidgetsAddons KF6::XmlGui
    "${CALLIGRAPLAN_CORE_PREFIX}/lib/libcalligraplanmain.so"
    "${CALLIGRAPLAN_CORE_PREFIX}/lib/libcalligraplanprivate.so"
)
CMAKE_EOF

# Apply app-specific idempotent wrapper patches
python3 "$ADAPTER/patch_calligraplan.py" "$SRC_ABS"

echo "Prepared Calligra Plan Android wrapper at $SRC_ABS (abi=${ABI:-unknown})"
