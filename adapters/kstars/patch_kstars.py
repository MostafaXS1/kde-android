#!/usr/bin/env python3
"""Idempotent Android patches for KDE KStars.

Applies minimal, portable patches so KStars 3.8.7 builds its full desktop
QtWidgets / QPainter sky-map UI on Android (arm64-v8a + x86_64) with:
  - CMake: BUILD_WITH_QT6 / desktop path enabled, INDI/Ekos/FITS/CFITSIO/
    OpenCV/GSL/StellarSolver/DBus/Nova/LibRaw/WCSLIB/LibXISF/XPlanet disabled
    cleanly; Eigen3 + KF6 extra libs kept; qt_add_executable(kstars) target
    with android-kstars package source dir; PIC static libs; citydb built.
  - Sources: DBus guards, KSPaths Android bundled-data lookup, Plasma Breeze
    Dark theme preservation, ImageOverlay/OpsDeveloper FITS-free Android
    stubs, QQuickWidget embedding for What's Interesting on Android, Qt6 QML
    ScrollBar import fix, hidden desktop-only actions (INDI/Ekos/FITS/
    XPlanet/DBus script tools), startup wizard & auto-update skipped.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path


def replace_once(text: str, old: str, new: str, label: str) -> str:
    if new in text and old not in text:
        return text
    count = text.count(old)
    if count != 1:
        raise SystemExit(f"ERROR: anchor not unique/found ({count}): {label}")
    return text.replace(old, new, 1)


def replace_exact(text: str, old: str, new: str, label: str) -> str:
    """Replace old with new; idempotent when new (not containing old) is present."""
    if old in text:
        count = text.count(old)
        if count != 1:
            raise SystemExit(f"ERROR: anchor not unique ({count}): {label}")
        return text.replace(old, new, 1)
    if new in text:
        return text
    raise SystemExit(f"ERROR: anchor not found: {label}")


def write_if_changed(path: Path, old: str, new: str, label: str) -> None:
    if new != old:
        path.write_text(new, encoding="utf-8")
        print(f"patched {label}")


def patch_root_cmake(root: Path) -> None:
    path = root / "CMakeLists.txt"
    text = path.read_text(encoding="utf-8")
    if "KSTARS_ANDROID_ROOT_CMAKE" in text:
        print("KStars root CMakeLists.txt: already patched")
        return
    text = text.replace(
        "cmake_minimum_required (VERSION 3.16.0 FATAL_ERROR)\n",
        "cmake_minimum_required (VERSION 3.16.0 FATAL_ERROR)\n# KSTARS_ANDROID_ROOT_CMAKE\n",
        1,
    )

    text = replace_exact(
        text,
        'if("${CMAKE_TOOLCHAIN_FILE}" MATCHES "android.toolchain.cmake$")\n'
        "    include(${CMAKE_BINARY_DIR}/kf5/kde/install/share/ECM/cmake/ECMConfig.cmake)\n"
        "endif()\n",
        'if(NOT ANDROID AND "${CMAKE_TOOLCHAIN_FILE}" MATCHES "android.toolchain.cmake$")\n'
        "    include(${CMAKE_BINARY_DIR}/kf5/kde/install/share/ECM/cmake/ECMConfig.cmake)\n"
        "endif()\n",
        "root CMake ECM toolchain include",
    )

    text = replace_exact(
        text,
        "    else()\n"
        "        find_package(Qt6 ${QT_MIN_VERSION} REQUIRED COMPONENTS Gui Qml Quick Xml Sql Svg SvgWidgets Network PrintSupport Concurrent WebSockets DBus)\n"
        "    endif(NOT BUILD_WITH_QT6)\n",
        "    else()\n"
        "        if(ANDROID)\n"
        "            find_package(Qt6 ${QT_MIN_VERSION} REQUIRED COMPONENTS Gui Qml Quick QuickWidgets Xml Sql Svg SvgWidgets Network PrintSupport Concurrent)\n"
        "        else()\n"
        "            find_package(Qt6 ${QT_MIN_VERSION} REQUIRED COMPONENTS Gui Qml Quick Xml Sql Svg SvgWidgets Network PrintSupport Concurrent WebSockets DBus)\n"
        "        endif()\n"
        "    endif(NOT BUILD_WITH_QT6)\n",
        "root CMake Qt6 components",
    )

    text = replace_exact(
        text,
        "        find_package(KF6 ${KF5_MIN_VERSION} REQUIRED COMPONENTS\n"
        "          Config\n"
        "          ConfigWidgets\n"
        "          Crash\n"
        "          WidgetsAddons\n"
        "          NewStuff\n"
        "          I18n\n"
        "          KIO\n"
        "          XmlGui\n"
        "          Plotting\n"
        "          Notifications\n"
        "        )\n",
        "        if(ANDROID)\n"
        "            find_package(KF6 ${KF5_MIN_VERSION} REQUIRED COMPONENTS\n"
        "              Config\n"
        "              ConfigWidgets\n"
        "              WidgetsAddons\n"
        "              NewStuff\n"
        "              I18n\n"
        "              KIO\n"
        "              XmlGui\n"
        "              Plotting\n"
        "              Notifications\n"
        "            )\n"
        "        else()\n"
        "            find_package(KF6 ${KF5_MIN_VERSION} REQUIRED COMPONENTS\n"
        "              Config\n"
        "              ConfigWidgets\n"
        "              Crash\n"
        "              WidgetsAddons\n"
        "              NewStuff\n"
        "              I18n\n"
        "              KIO\n"
        "              XmlGui\n"
        "              Plotting\n"
        "              Notifications\n"
        "            )\n"
        "        endif()\n",
        "root CMake KF6 required components",
    )

    text = replace_exact(
        text,
        "    if(NOT WIN32)\n"
        "        if(NOT BUILD_WITH_QT6)\n"
        "            find_package(KF5 ${KF5_MIN_VERSION} REQUIRED COMPONENTS DBusAddons)\n"
        "        else()\n"
        "            find_package(KF6 ${KF5_MIN_VERSION} REQUIRED COMPONENTS DBusAddons)\n"
        "        endif()\n"
        "        set(HAVE_DBUSADDONS 1)\n"
        "    endif()\n",
        "    if(NOT WIN32 AND NOT ANDROID)\n"
        "        if(NOT BUILD_WITH_QT6)\n"
        "            find_package(KF5 ${KF5_MIN_VERSION} REQUIRED COMPONENTS DBusAddons)\n"
        "        else()\n"
        "            find_package(KF6 ${KF5_MIN_VERSION} REQUIRED COMPONENTS DBusAddons)\n"
        "        endif()\n"
        "        set(HAVE_DBUSADDONS 1)\n"
        "    endif()\n",
        "root CMake DBusAddons",
    )

    # CFITSIO: disable FITS viewer on Android (upstream Android branch downloads old cfitsio 3.37 + requires dos2unix)
    old_cfitsio = """## CFITSIO Library
if(ANDROID)
    if("${CMAKE_TOOLCHAIN_FILE}" MATCHES "android.toolchain.cmake$")
        set(extra_cmake "-DM_LIB=-lm")
    endif()

    find_program(DOS2UNIX dos2unix)
    if (NOT DOS2UNIX)
        message(FATAL_ERROR "Could not find dos2unix")
    endif()

    externalproject_add(cfitsio SOURCE_DIR "${CMAKE_BINARY_DIR}/packaging/android/3rdparty/cfitsio"
        URL https://heasarc.gsfc.nasa.gov/FTP/software/fitsio/c/cfitsio3370.tar.gz
        PATCH_COMMAND bash -c "cd ${CMAKE_BINARY_DIR}/packaging/android/3rdparty/cfitsio && ${DOS2UNIX} ${CMAKE_BINARY_DIR}/packaging/android/3rdparty/cfitsio/CMakeLists.txt && patch -p1 < ${CMAKE_SOURCE_DIR}/packaging/android/3rdparty/cfitsio.patch"
        CMAKE_ARGS -DCMAKE_TOOLCHAIN_FILE=${CMAKE_TOOLCHAIN_FILE} -DBUILD_SHARED_LIBS=OFF -DCMAKE_BUILD_TYPE=${CMAKE_BUILD_TYPE} ${extra_cmake}
        BUILD_COMMAND make cfitsio
        BUILD_IN_SOURCE 1
        INSTALL_COMMAND "")

    set(CFITSIO_FOUND TRUE)
    set(CFITSIO_INCLUDE_DIR PUBLIC ${CMAKE_BINARY_DIR}/packaging/android/3rdparty/cfitsio)
    set(CFITSIO_LIBRARIES ${CMAKE_BINARY_DIR}/packaging/android/3rdparty/cfitsio/libcfitsio.a)
else()"""
    new_cfitsio = """## CFITSIO Library
if(ANDROID)
    # KSTARS_ANDROID: desktop FITS viewer / CFITSIO omitted on Android
    message(STATUS "KStars on Android: CFITSIO/FITS viewer disabled")
    set(CFITSIO_FOUND FALSE)
else()"""
    text = replace_exact(text, old_cfitsio, new_cfitsio, "root CMake CFITSIO")

    old_indi = """## INDI Library
if (ANDROID)
    set(QT_ANDROID $ENV{QT_ANDROID})
    if("${CMAKE_TOOLCHAIN_FILE}" MATCHES "android.toolchain.cmake$")
        set(extra_cmake -DCMAKE_AR=${ANDROID_NDK}/toolchains/llvm/prebuilt/linux-x86_64/bin/llvm-ar)
    endif()
    externalproject_add(indi SOURCE_DIR "${CMAKE_BINARY_DIR}/packaging/android/indi"
        URL https://github.com/indilib/indi/archive/master.zip
        CONFIGURE_COMMAND cmake . -DCMAKE_TOOLCHAIN_FILE=${CMAKE_TOOLCHAIN_FILE} -DCMAKE_BUILD_TYPE=${CMAKE_BUILD_TYPE} \\\\
             -DINDI_BUILD_POSIX_CLIENT=OFF -DINDI_BUILD_SERVER=OFF -DINDI_BUILD_DRIVERS=OFF -DINDI_BUILD_UNITTESTS=OFF \\\\
             -DINDI_BUILD_DRIVERS=OFF -DINDI_BUILD_QT5_CLIENT=ON -DINDI_CALCULATE_MINMAX=ON \\\\
             -DCFITSIO_DIR=${CMAKE_BINARY_DIR}/packaging/android/3rdparty/cfitsio -DQT_ANDROID=${QT_ANDROID} -DCMAKE_PREFIX_PATH=${QT_ANDROID} ${extra_cmake}
        BUILD_COMMAND make
        BUILD_IN_SOURCE 1
        INSTALL_COMMAND "")

    set(INDI_FOUND TRUE)
    set(INDI_INCLUDE_DIR ${CMAKE_BINARY_DIR}/packaging/android/indi/libs/indibase ${CMAKE_BINARY_DIR}/packaging/android/indi ${CMAKE_BINARY_DIR}/packaging/android/indi/libs)
    set(INDI_CLIENT_ANDROID_LIBRARIES ${CMAKE_BINARY_DIR}/packaging/android/indi/libindiclientqt.a)
else ()
    find_package(INDI 2.0.0)
endif ()"""
    new_indi = """## INDI Library
if (ANDROID)
    # KSTARS_ANDROID: INDI/Ekos omitted on Android (no bundled INDI server/drivers)
    message(STATUS "KStars on Android: INDI/Ekos disabled")
    set(INDI_FOUND FALSE)
else ()
    find_package(INDI 2.0.0)
endif ()"""
    text = replace_exact(text, old_indi, new_indi, "root CMake INDI")

    text = replace_exact(
        text,
        "find_package(Nova)\n"
        "MACRO_BOOL_TO_01(NOVA_FOUND HAVE_LIBNOVA)\n"
        "if (NOVA_FOUND)\n"
        "    include_directories(${NOVA_INCLUDE_DIR})\n"
        "endif()\n",
        "if(ANDROID)\n"
        "    set(NOVA_FOUND FALSE)\n"
        "    set(HAVE_LIBNOVA 0)\n"
        "else()\n"
        "    find_package(Nova)\n"
        "    MACRO_BOOL_TO_01(NOVA_FOUND HAVE_LIBNOVA)\n"
        "    if (NOVA_FOUND)\n"
        "        include_directories(${NOVA_INCLUDE_DIR})\n"
        "    endif()\n"
        "endif()\n",
        "root CMake Nova",
    )

    text = replace_exact(
        text,
        "    set(LIBRAW_LIBRARIES ${CMAKE_BINARY_DIR}/packaging/android/3rdparty/libraw/libraw.a)\n"
        "    set(LibRaw_FOUND true)\n"
        "else()\n"
        "    find_package(LibRaw)\n"
        "endif()\n",
        "    set(LIBRAW_LIBRARIES ${CMAKE_BINARY_DIR}/packaging/android/3rdparty/libraw/libraw.a)\n"
        "    set(LibRaw_FOUND true)\n"
        "elseif(ANDROID)\n"
        "    set(LibRaw_FOUND FALSE)\n"
        "else()\n"
        "    find_package(LibRaw)\n"
        "endif()\n",
        "root CMake LibRaw",
    )

    text = replace_exact(
        text,
        "## WCS Library\n"
        "find_package(WCSLIB)\n"
        'set_package_properties(WCSLIB PROPERTIES DESCRIPTION "World Coordinate System library" URL "https://www.atnf.csiro.au/people/mcalabre/WCS" TYPE REQUIRED PURPOSE "WCS enables KStars to read and process world coordinate systems in FITS header.")\n',
        "## WCS Library\n"
        "if(ANDROID)\n"
        "    set(WCSLIB_FOUND FALSE)\n"
        "else()\n"
        "    find_package(WCSLIB)\n"
        '    set_package_properties(WCSLIB PROPERTIES DESCRIPTION "World Coordinate System library" URL "https://www.atnf.csiro.au/people/mcalabre/WCS" TYPE REQUIRED PURPOSE "WCS enables KStars to read and process world coordinate systems in FITS header.")\n'
        "endif()\n",
        "root CMake WCSLIB",
    )

    text = replace_exact(
        text,
        "## XPlanet\n"
        "find_package(Xplanet)\n"
        'set_package_properties(Xplanet PROPERTIES DESCRIPTION "Renders an image of all the major planets and most satellites" URL "http://xplanet.sourceforge.net" TYPE RUNTIME PURPOSE "Gives KStars support for xplanet.")\n',
        "## XPlanet\n"
        "if(ANDROID)\n"
        "    set(Xplanet_FOUND FALSE)\n"
        "else()\n"
        "    find_package(Xplanet)\n"
        '    set_package_properties(Xplanet PROPERTIES DESCRIPTION "Renders an image of all the major planets and most satellites" URL "http://xplanet.sourceforge.net" TYPE RUNTIME PURPOSE "Gives KStars support for xplanet.")\n'
        "endif()\n",
        "root CMake XPlanet",
    )

    text = replace_exact(
        text,
        "if (BUILD_WITH_QT6)\n"
        "   find_package(Qt6Graphs)\n"
        "   find_package(Qt6GraphsWidgets)\n"
        "endif()\n",
        "if (BUILD_WITH_QT6 AND NOT ANDROID)\n"
        "   find_package(Qt6Graphs)\n"
        "   find_package(Qt6GraphsWidgets)\n"
        "endif()\n",
        "root CMake Qt6Graphs find",
    )

    text = replace_exact(
        text,
        "## Astrometry.net\n"
        "#find_package(AstrometryNet)\n"
        '#set_package_properties(AstrometryNet PROPERTIES DESCRIPTION "Astrometrics Library" URL "http://www.astrometry.net" TYPE RUNTIME PURPOSE "Support for plate solving in KStars.")\n'
        "\n"
        "## Key Chain\n"
        "if (NOT BUILD_WITH_QT6)\n"
        "   find_package(Qt5Keychain)\n"
        "   MACRO_BOOL_TO_01(Qt5Keychain_FOUND HAVE_KEYCHAIN)\n"
        "else()\n"
        "   find_package(Qt6Keychain)\n"
        "   MACRO_BOOL_TO_01(Qt6Keychain_FOUND HAVE_KEYCHAIN)\n"
        "endif()\n"
        "\n"
        "## OpenCV\n"
        "find_package(OpenCV 5 QUIET COMPONENTS core imgcodecs calib photo)\n"
        "if(NOT OpenCV_FOUND)\n"
        "    find_package(OpenCV 4.6.0...<5.0 QUIET COMPONENTS core imgcodecs calib3d photo)\n"
        "endif()\n"
        "if(NOT OpenCV_FOUND)\n"
        '    message(FATAL_ERROR "OpenCV >= 4.6.0 (4.x or 5.x) is required but was not found.")\n'
        "endif()\n"
        "\n"
        'set_package_properties(OpenCV PROPERTIES DESCRIPTION "OpenCV library" URL "https://opencv.org" TYPE REQUIRED PURPOSE "Standard library of image processing functions.")\n'
        "include_directories(SYSTEM ${OpenCV_INCLUDE_DIRS})\n"
        "\n"
        "## OpenGL\n"
        "find_package(OpenGL)\n"
        'set_package_properties(OpenGL PROPERTIES DESCRIPTION "Open Graphics Library" URL "https://www.opengl.org/" TYPE OPTIONAL PURPOSE "Support for hardware rendering in KStars.")\n',
        "## Astrometry.net\n"
        "#find_package(AstrometryNet)\n"
        '#set_package_properties(AstrometryNet PROPERTIES DESCRIPTION "Astrometrics Library" URL "http://www.astrometry.net" TYPE RUNTIME PURPOSE "Support for plate solving in KStars.")\n'
        "\n"
        "## Key Chain\n"
        "if(ANDROID)\n"
        "    set(HAVE_KEYCHAIN 0)\n"
        "elseif (NOT BUILD_WITH_QT6)\n"
        "   find_package(Qt5Keychain)\n"
        "   MACRO_BOOL_TO_01(Qt5Keychain_FOUND HAVE_KEYCHAIN)\n"
        "else()\n"
        "   find_package(Qt6Keychain)\n"
        "   MACRO_BOOL_TO_01(Qt6Keychain_FOUND HAVE_KEYCHAIN)\n"
        "endif()\n"
        "\n"
        "## OpenCV (required on desktop; only used by FITS debayer/analysis which is disabled on Android)\n"
        "if(ANDROID)\n"
        "    message(STATUS \"KStars on Android: OpenCV debayer backends disabled\")\n"
        "    set(OpenCV_FOUND FALSE)\n"
        "else()\n"
        "    find_package(OpenCV 5 QUIET COMPONENTS core imgcodecs calib photo)\n"
        "    if(NOT OpenCV_FOUND)\n"
        "        find_package(OpenCV 4.6.0...<5.0 QUIET COMPONENTS core imgcodecs calib3d photo)\n"
        "    endif()\n"
        "    if(NOT OpenCV_FOUND)\n"
        '        message(FATAL_ERROR "OpenCV >= 4.6.0 (4.x or 5.x) is required but was not found.")\n'
        "    endif()\n"
        '    set_package_properties(OpenCV PROPERTIES DESCRIPTION "OpenCV library" URL "https://opencv.org" TYPE REQUIRED PURPOSE "Standard library of image processing functions.")\n'
        "    include_directories(SYSTEM ${OpenCV_INCLUDE_DIRS})\n"
        "endif()\n"
        "\n"
        "## OpenGL\n"
        "if(ANDROID)\n"
        "    set(OpenGL_FOUND FALSE)\n"
        "else()\n"
        "    find_package(OpenGL)\n"
        '    set_package_properties(OpenGL PROPERTIES DESCRIPTION "Open Graphics Library" URL "https://www.opengl.org/" TYPE OPTIONAL PURPOSE "Support for hardware rendering in KStars.")\n'
        "endif()\n",
        "root CMake optional libraries (Keychain/OpenCV/OpenGL)",
    )
    text = replace_exact(
        text,
        "# LibXISF\n"
        "find_package(LibXISF)\n"
        'set_package_properties(LibXISF PROPERTIES DESCRIPTION "Library for loading and saving XISF images" URL "https://nouspiro.space" TYPE OPTIONAL)\n'
        "MACRO_BOOL_TO_01(LibXISF_FOUND HAVE_XISF)\n",
        "# LibXISF (optional, disabled on Android)\n"
        "if(ANDROID)\n"
        "    set(LibXISF_FOUND FALSE)\n"
        "    set(HAVE_XISF 0)\n"
        "else()\n"
        "    find_package(LibXISF)\n"
        '    set_package_properties(LibXISF PROPERTIES DESCRIPTION "Library for loading and saving XISF images" URL "https://nouspiro.space" TYPE OPTIONAL)\n'
        "    MACRO_BOOL_TO_01(LibXISF_FOUND HAVE_XISF)\n"
        "endif()\n",
        "root CMake LibXISF",
    )

    # Disable old Qt5/armeabi-v7a Android packaging targets at the end of root CMakeLists.txt
    text = replace_exact(
        text,
        '# Final package generation\n'
        'if ("${CMAKE_TOOLCHAIN_FILE}" MATCHES "android.toolchain.cmake$")\n',
        '# Final package generation (KSTARS_ANDROID: old Qt5/armeabi-v7a targets disabled on Android)\n'
        'if (NOT ANDROID AND "${CMAKE_TOOLCHAIN_FILE}" MATCHES "android.toolchain.cmake$")\n',
        "root CMake legacy Android APK targets",
    )

    path.write_text(text, encoding="utf-8")
    print("KStars root CMakeLists.txt: patched for Android")


def patch_datahandlers_cmake(root: Path) -> None:
    path = root / "datahandlers/CMakeLists.txt"
    text = path.read_text(encoding="utf-8")
    old = """if (ANDROID)
  if(NOT BUILD_WITH_QT6)
    target_link_libraries(LibKSDataHandlers KF5::I18n Qt::Sql Qt::Core Qt::Gui)
  else()
  endif(NOT BUILD_WITH_QT6)
  target_compile_options(LibKSDataHandlers PRIVATE ${KSTARSLITE_CPP_OPTIONS} -DUSE_QT5_INDI -DKSTARS_LITE)
else ()"""
    new = """if (ANDROID)
  if(NOT BUILD_WITH_QT6)
    target_link_libraries(LibKSDataHandlers KF5::I18n Qt::Sql Qt::Core Qt::Gui)
  else()
    target_link_libraries(LibKSDataHandlers KF6::WidgetsAddons KF6::I18n Qt::Sql Qt::Core Qt::Gui)
  endif(NOT BUILD_WITH_QT6)
else ()"""
    new_text = replace_exact(text, old, new, "datahandlers/CMakeLists.txt Android Qt6 link")
    write_if_changed(path, text, new_text, "datahandlers/CMakeLists.txt")


def patch_htmesh_cmake(root: Path) -> None:
    path = root / "kstars/htmesh/CMakeLists.txt"
    text = path.read_text(encoding="utf-8")
    new_text = replace_exact(
        text,
        "if (BUILD_PYKSTARS)\n"
        "  set_target_properties(htmesh PROPERTIES POSITION_INDEPENDENT_CODE ON)\n"
        "ENDIF ()\n",
        "if (BUILD_PYKSTARS OR ANDROID)\n"
        "  set_target_properties(htmesh PROPERTIES POSITION_INDEPENDENT_CODE ON)\n"
        "ENDIF ()\n",
        "htmesh PIC on Android",
    )
    write_if_changed(path, text, new_text, "kstars/htmesh/CMakeLists.txt")


def patch_kstars_cmake(root: Path) -> None:
    path = root / "kstars/CMakeLists.txt"
    text = path.read_text(encoding="utf-8")
    if "KSTARS_ANDROID_KSTARS_CMAKE" in text:
        print("kstars/CMakeLists.txt: already patched")
        return
    text = text.replace(
        "if(NOT APPLE) #This is not needed on MacOS",
        "# KSTARS_ANDROID_KSTARS_CMAKE\nif(NOT APPLE) #This is not needed on MacOS",
        1,
    )

    new_text = replace_exact(
        text,
        "if (ANDROID AND CMAKE_TOOLCHAIN_FILE)\n"
        "    include(${CMAKE_TOOLCHAIN_FILE})\n"
        "endif ()\n",
        "# KSTARS_ANDROID: toolchain file is already included by Qt CMake\n",
        "kstars CMake re-include toolchain",
    )
    text = new_text

    text = replace_exact(
        text,
        "    auxiliary/rectangleoverlap.cpp\n"
        "    auxiliary/gslhelpers.cpp\n"
        "    auxiliary/robuststatistics.cpp\n"
        "    time/simclock.cpp\n",
        "    auxiliary/rectangleoverlap.cpp\n"
        "    time/simclock.cpp\n",
        "kstars CMake remove GSL helpers from base list",
    )
    text = replace_exact(
        text,
        "    auxiliary/minimizewidget.cpp\n"
        "    )\n"
        "\n"
        "SET(kstars_extra_kstars_SRCS\n",
        "    auxiliary/minimizewidget.cpp\n"
        "    )\n"
        "if(NOT ANDROID)\n"
        "    list(APPEND kstars_extra_SRCS\n"
        "        auxiliary/gslhelpers.cpp\n"
        "        auxiliary/robuststatistics.cpp\n"
        "    )\n"
        "endif()\n"
        "\n"
        "SET(kstars_extra_kstars_SRCS\n",
        "kstars CMake GSL helpers conditional",
    )

    text = replace_exact(
        text,
        "add_subdirectory(kstarslite/qml)\n"
        "ADD_CUSTOM_TARGET(kstarsliteqml SOURCES ${kstarsliteqml_SRCS})\n"
        "endif(NOT APPLE) #This is the end of the Mac KStars disabling of the KStarsLite Code\n"
        "\n"
        "if(ANDROID)\n"
        "    add_subdirectory(kstarslite/res)\n"
        "endif(ANDROID)\n",
        "if(NOT ANDROID)\n"
        "    add_subdirectory(kstarslite/qml)\n"
        "    ADD_CUSTOM_TARGET(kstarsliteqml SOURCES ${kstarsliteqml_SRCS})\n"
        "endif()\n"
        "endif(NOT APPLE) #This is the end of the Mac KStars disabling of the KStarsLite Code\n",
        "kstars CMake skip KStarsLite qml/res on Android",
    )

    # Restructure the IF(NOT ANDROID) block around KStarsLib: guard only GSL+DBus adaptors, then build KStarsLib everywhere.
    old_head = """IF (NOT ANDROID)
    # GSL
    find_package(GSL REQUIRED)
    IF(NOT BUILD_WITH_QT6)"""
    new_head = """if (NOT ANDROID)
    # GSL
    find_package(GSL REQUIRED)
    IF(NOT BUILD_WITH_QT6)"""
    text = replace_exact(text, old_head, new_head, "kstars CMake KStarsLib block head")

    old_transition = (
        "            qt6_add_dbus_adaptor(kstars_SRCS org.kde.kstars.Ekos.OpticalTrain.xml ekos/auxiliary/opticaltraindbusinterface.h Ekos::OpticalTrainDBusInterface)\n"
        "\t    ENDIF()\n"
        "    ENDIF ()\n"
        "\n"
        "    ki18n_wrap_ui(kstars_SRCS\n"
    )
    new_transition = (
        "            qt6_add_dbus_adaptor(kstars_SRCS org.kde.kstars.Ekos.OpticalTrain.xml ekos/auxiliary/opticaltraindbusinterface.h Ekos::OpticalTrainDBusInterface)\n"
        "\t    ENDIF()\n"
        "    ENDIF ()\n"
        "endif()\n"
        "\n"
        "    ki18n_wrap_ui(kstars_SRCS\n"
    )
    text = replace_exact(text, old_transition, new_transition, "kstars CMake close NOT ANDROID before ki18n_wrap_ui")

    text = replace_exact(
        text,
        "    add_library(KStarsLib STATIC ${kstars_SRCS}\n"
        "        indi/collimationOptions.ui\n"
        "        fitsviewer/fitsstackwebcast.h\n"
        "    )\n"
        "\n"
        "    if (BUILD_PYKSTARS)\n"
        "      set_target_properties(KStarsLib PROPERTIES POSITION_INDEPENDENT_CODE ON)\n"
        "    endif ()\n",
        "    if(ANDROID)\n"
        "        add_library(KStarsLib STATIC ${kstars_SRCS})\n"
        "    else()\n"
        "        add_library(KStarsLib STATIC ${kstars_SRCS}\n"
        "            indi/collimationOptions.ui\n"
        "            fitsviewer/fitsstackwebcast.h\n"
        "        )\n"
        "    endif()\n"
        "\n"
        "    if (BUILD_PYKSTARS OR ANDROID)\n"
        "      set_target_properties(KStarsLib PROPERTIES POSITION_INDEPENDENT_CODE ON)\n"
        "    endif ()\n",
        "kstars CMake KStarsLib sources/PIC",
    )

    text = replace_exact(
        text,
        "    target_link_libraries(KStarsLib\n"
        "        LibKSDataHandlers\n"
        "        htmesh\n"
        "        Qt::Gui\n"
        "        Qt::PrintSupport\n"
        "        Qt::Sql\n"
        "        Qt::Svg\n"
        "        Qt::Qml\n"
        "        Qt::Quick\n"
        "        Qt::Network\n"
        "        #Qt::Positioning\n"
        "        Qt::Concurrent\n"
        "        Qt::WebSockets\n"
        "        ${ZLIB_LIBRARIES}\n"
        "        Eigen3::Eigen\n"
        "        GSL::gsl\n"
        "    )\n",
        "    target_link_libraries(KStarsLib\n"
        "        LibKSDataHandlers\n"
        "        htmesh\n"
        "        Qt::Gui\n"
        "        Qt::PrintSupport\n"
        "        Qt::Sql\n"
        "        Qt::Svg\n"
        "        Qt::Qml\n"
        "        Qt::Quick\n"
        "        Qt::Network\n"
        "        #Qt::Positioning\n"
        "        Qt::Concurrent\n"
        "        ${ZLIB_LIBRARIES}\n"
        "        Eigen3::Eigen\n"
        "    )\n"
        "    if(ANDROID)\n"
        "        target_link_libraries(KStarsLib Qt::QuickWidgets z)\n"
        "    else()\n"
        "        target_link_libraries(KStarsLib Qt::WebSockets GSL::gsl)\n"
        "    endif()\n",
        "kstars CMake KStarsLib core libs",
    )

    text = replace_exact(
        text,
        "    else()\n"
        "        target_link_libraries(KStarsLib\n"
        "            # KF6::Crash\n"
        "            KF6::ConfigWidgets\n"
        "            KF6::I18n\n"
        "            KF6::XmlGui\n"
        "            KF6::NewStuffWidgets\n"
        "            KF6::KIOFileWidgets\n"
        "            KF6::WidgetsAddons\n"
        "            KF6::Plotting\n"
        "            KF6::Notifications\n"
        "            Qt6::DBus\n"
        "            Qt6::SvgWidgets\n"
        "        )\n"
        "    endif()\n",
        "    else()\n"
        "        if(ANDROID)\n"
        "            target_link_libraries(KStarsLib\n"
        "                KF6::ConfigWidgets\n"
        "                KF6::I18n\n"
        "                KF6::XmlGui\n"
        "                KF6::NewStuffWidgets\n"
        "                KF6::KIOFileWidgets\n"
        "                KF6::WidgetsAddons\n"
        "                KF6::Plotting\n"
        "                KF6::Notifications\n"
        "                Qt6::SvgWidgets\n"
        "            )\n"
        "        else()\n"
        "            target_link_libraries(KStarsLib\n"
        "                # KF6::Crash\n"
        "                KF6::ConfigWidgets\n"
        "                KF6::I18n\n"
        "                KF6::XmlGui\n"
        "                KF6::NewStuffWidgets\n"
        "                KF6::KIOFileWidgets\n"
        "                KF6::WidgetsAddons\n"
        "                KF6::Plotting\n"
        "                KF6::Notifications\n"
        "                Qt6::DBus\n"
        "                Qt6::SvgWidgets\n"
        "            )\n"
        "        endif()\n"
        "    endif()\n",
        "kstars CMake KStarsLib KF6 libs",
    )

    text = replace_exact(
        text,
        "    if(NOT WIN32)\n"
        "        target_link_libraries(KStarsLib m)\n"
        "    endif(NOT WIN32)\n"
        "ENDIF ()\n"
        "\n"
        "if (BUILD_KSTARS_LITE)\n",
        "    if(NOT WIN32)\n"
        "        target_link_libraries(KStarsLib m)\n"
        "    endif(NOT WIN32)\n"
        "\n"
        "if (BUILD_KSTARS_LITE)\n",
        "kstars CMake remove closing NOT ANDROID after KStarsLib link",
    )

    text = replace_exact(
        text,
        "# add icon to application sources\n"
        "ecm_add_app_icon(KSTARS_APP_SRCS ICONS\n"
        "    ${CMAKE_CURRENT_SOURCE_DIR}/icons/16-apps-kstars.png\n"
        "    ${CMAKE_CURRENT_SOURCE_DIR}/icons/32-apps-kstars.png\n"
        "    ${CMAKE_CURRENT_SOURCE_DIR}/icons/48-apps-kstars.png\n"
        "    ${CMAKE_CURRENT_SOURCE_DIR}/icons/64-apps-kstars.png\n"
        "    ${CMAKE_CURRENT_SOURCE_DIR}/icons/128-apps-kstars.png\n"
        "    ${CMAKE_CURRENT_SOURCE_DIR}/icons/256-apps-kstars.png\n"
        "    ${CMAKE_CURRENT_SOURCE_DIR}/icons/512-apps-kstars.png\n"
        ")\n",
        "# add icon to application sources\n"
        "if(NOT ANDROID)\n"
        "    ecm_add_app_icon(KSTARS_APP_SRCS ICONS\n"
        "        ${CMAKE_CURRENT_SOURCE_DIR}/icons/16-apps-kstars.png\n"
        "        ${CMAKE_CURRENT_SOURCE_DIR}/icons/32-apps-kstars.png\n"
        "        ${CMAKE_CURRENT_SOURCE_DIR}/icons/48-apps-kstars.png\n"
        "        ${CMAKE_CURRENT_SOURCE_DIR}/icons/64-apps-kstars.png\n"
        "        ${CMAKE_CURRENT_SOURCE_DIR}/icons/128-apps-kstars.png\n"
        "        ${CMAKE_CURRENT_SOURCE_DIR}/icons/256-apps-kstars.png\n"
        "        ${CMAKE_CURRENT_SOURCE_DIR}/icons/512-apps-kstars.png\n"
        "    )\n"
        "endif()\n",
        "kstars CMake guard ecm_add_app_icon",
    )

    old_target = """if (ANDROID)
    add_library(kstars SHARED ${KSTARS_APP_SRCS})
    target_compile_options(kstars PRIVATE ${KSTARSLITE_CPP_OPTIONS} -DUSE_QT5_INDI -DKSTARS_LITE)
    add_dependencies(KStarsLiteLib cfitsio indi raw)
    target_link_libraries(kstars KStarsLiteLib)
else ()
    if (BUILD_KSTARS_LITE)
        add_executable(kstars_lite ${KSTARS_APP_SRCS})
        target_compile_options(kstars_lite PRIVATE ${KSTARSLITE_CPP_OPTIONS} -DUSE_QT5_INDI -DKSTARS_LITE)
        target_link_libraries(kstars_lite KStarsLiteLib)
    endif()
    add_executable(kstars ${KSTARS_APP_SRCS})
    target_link_libraries(kstars KStarsLib)
endif ()"""
    new_target = """if (ANDROID)
    qt_add_executable(kstars
        ${KSTARS_APP_SRCS}
        ${CMAKE_SOURCE_DIR}/src/android/kstars_android_bridge.cpp
    )
    add_dependencies(kstars generate_citydb)
    set_target_properties(kstars PROPERTIES
        PREFIX "lib"
        OUTPUT_NAME "kstars"
        QT_ANDROID_PACKAGE_SOURCE_DIR "${CMAKE_SOURCE_DIR}/android-kstars"
        QT_ANDROID_MIN_SDK_VERSION 28
        QT_ANDROID_TARGET_SDK_VERSION 36
    )
    target_link_libraries(kstars PRIVATE KStarsLib)
else ()
    if (BUILD_KSTARS_LITE)
        add_executable(kstars_lite ${KSTARS_APP_SRCS})
        target_compile_options(kstars_lite PRIVATE ${KSTARSLITE_CPP_OPTIONS} -DUSE_QT5_INDI -DKSTARS_LITE)
        target_link_libraries(kstars_lite KStarsLiteLib)
    endif()
    add_executable(kstars ${KSTARS_APP_SRCS})
    target_link_libraries(kstars KStarsLib)
endif ()"""
    text = replace_exact(text, old_target, new_target, "kstars CMake Android qt_add_executable target")

    text = replace_exact(
        text,
        "install(TARGETS kstars ${KDE_INSTALL_TARGETS_DEFAULT_ARGS})\n"
        "\n"
        "########### install files ###############\n"
        "if(NOT APPLE) # The desktop file is not needed on MacOS and the other two are bundled above\n"
        "install(PROGRAMS org.kde.kstars.desktop DESTINATION ${KDE_INSTALL_APPDIR})\n"
        "if(HAVE_DBUSADDONS)\n",
        "if(NOT ANDROID)\n"
        "    install(TARGETS kstars ${KDE_INSTALL_TARGETS_DEFAULT_ARGS})\n"
        "endif()\n"
        "\n"
        "########### install files ###############\n"
        "if(NOT APPLE) # The desktop file is not needed on MacOS and the other two are bundled above\n"
        "if(NOT ANDROID)\n"
        "    install(PROGRAMS org.kde.kstars.desktop DESTINATION ${KDE_INSTALL_APPDIR})\n"
        "endif()\n"
        "if(HAVE_DBUSADDONS)\n",
        "kstars CMake guard target/desktop install",
    )

    path.write_text(text, encoding="utf-8")
    print("kstars/CMakeLists.txt: patched for Android")


def patch_kstars_ui_rc(root: Path) -> None:
    path = root / "kstars/data/kstarsui.rc"
    text = path.read_text(encoding="utf-8")
    if "KSTARS_ANDROID_RC" in text:
        print("kstars/data/kstarsui.rc: already patched")
        return
    text = text.replace(
        '<!DOCTYPE kpartgui SYSTEM "kpartgui.dtd">\n',
        '<!DOCTYPE kpartgui SYSTEM "kpartgui.dtd">\n<!-- KSTARS_ANDROID_RC: desktop-only INDI/Ekos/FITS actions and toolbars pruned -->\n',
        1,
    )
    remove_actions = [
        "new_window",
        "close_window",
        "open_file",
        "open_recent",
        "blink_directory",
        "live_stacker",
        "run_script",
        "device_manager",
        "custom_drivers",
        "indi_cpl",
        "moonphasetool",
        "XPlanet",
        "scriptbuilder",
        "ekos",
        "pushToAssistant",
        "imagingPlanner",
        "glossary",
        "opengl",
    ]
    for act in remove_actions:
        text = re.sub(rf"^[ \t]*<Action name=\"{re.escape(act)}\"[^>]*/>[ \t]*\n", "", text, flags=re.M)
        # Also drop standalone lines like "    <Action name=\"ekos\" />" with trailing spaces already handled.
    # Drop INDI/Ekos/Telescope/Dome toolbars (actions are not created on Android)
    for tb in ("INDIToolBar", "TelescopeToolBar", "DomeToolBar"):
        text = re.sub(
            rf"\n<ToolBar[^>]*name=\"{tb}\"[^>]*>.*?</ToolBar>\n",
            "\n",
            text,
            flags=re.S,
        )
    # Collapse excessive blank lines left by removals
    text = re.sub(r"\n{3,}", "\n\n", text)
    path.write_text(text, encoding="utf-8")
    print("kstars/data/kstarsui.rc: patched for Android")


def patch_scrollbar_qml(root: Path) -> None:
    path = root / "kstars/data/qml/whatisinteresting/ScrollBar.qml"
    text = path.read_text(encoding="utf-8")
    new_text = text.replace("import QtQuick 1.0", "import QtQuick 2.15")
    write_if_changed(path, text, new_text, "ScrollBar.qml Qt6 import")


def patch_main_cpp(root: Path) -> None:
    path = root / "kstars/main.cpp"
    text = path.read_text(encoding="utf-8")
    if "KSTARS_ANDROID_MAIN_CPP" in text:
        print("kstars/main.cpp: already patched")
        return
    text = text.replace(
        '#if !defined(KSTARS_LITE)\n#include "kstars.h"\n#include "skymap.h"\n#endif\n#include "fitsviewer/fitsviewer.h"\n',
        '#if !defined(KSTARS_LITE)\n#include "kstars.h"\n#include "skymap.h"\n#endif\n'
        "// KSTARS_ANDROID_MAIN_CPP\n"
        "#ifdef HAVE_CFITSIO\n"
        '#include "fitsviewer/fitsviewer.h"\n'
        "#endif\n"
        "#ifdef Q_OS_ANDROID\n"
        '#include "../src/android/kstars_android_bridge.h"\n'
        "#endif\n",
        1,
    )

    text = replace_exact(
        text,
        "    QApplication app(argc, argv);\n",
        "    QApplication app(argc, argv);\n"
        "#ifdef Q_OS_ANDROID\n"
        "    kstars_android::setupApplication(app);\n"
        "#endif\n",
        "main.cpp QApplication setupApplication",
    )

    text = replace_exact(
        text,
        "    QCommandLineParser parser;\n"
        "    aboutData.setupCommandLine(&parser);\n",
        "#ifndef Q_OS_ANDROID\n"
        "    QCommandLineParser parser;\n"
        "    aboutData.setupCommandLine(&parser);\n",
        "main.cpp parser start guard",
    )

    text = replace_exact(
        text,
        "    if (!datestring.isEmpty() && !KStarsDateTime::fromString(datestring).isValid())\n"
        "    {\n"
        '        qWarning() << i18n("Using CPU date/time instead.");\n'
        "        datestring.clear();\n"
        "    }\n"
        "\n"
        "#endif\n",
        "    if (!datestring.isEmpty() && !KStarsDateTime::fromString(datestring).isValid())\n"
        "    {\n"
        '        qWarning() << i18n("Using CPU date/time instead.");\n'
        "        datestring.clear();\n"
        "    }\n"
        "\n"
        "#endif // !Q_OS_ANDROID\n"
        "\n"
        "#endif\n",
        "main.cpp parser end guard",
    )

    text = replace_exact(
        text,
        "    KStars::createInstance(true, !parser.isSet(\"paused\"), datestring);\n"
        "\n"
        "    // no session.. just start up normally\n"
        "    const QStringList urls = parser.positionalArguments();\n"
        "\n"
        "    // take arguments\n"
        "    if (!urls.isEmpty())\n"
        "    {\n"
        "        for (auto url : urls)\n"
        "        {\n"
        "            const QUrl u = QUrl::fromUserInput(url, QDir::currentPath());\n"
        "\n"
        "            // Files on the command line, e.g. from a file manager starting KStars: the user asked for them, in front\n"
        "            KStars::Instance()->openFITS(u, true);\n"
        "        }\n"
        "    }\n",
        "#ifdef Q_OS_ANDROID\n"
        "    KStars::createInstance(true, true, QString());\n"
        "    if (KStars::Instance())\n"
        "        kstars_android::attachToolbarButton(KStars::Instance());\n"
        "#else\n"
        "    KStars::createInstance(true, !parser.isSet(\"paused\"), datestring);\n"
        "\n"
        "    // no session.. just start up normally\n"
        "    const QStringList urls = parser.positionalArguments();\n"
        "\n"
        "    // take arguments\n"
        "    if (!urls.isEmpty())\n"
        "    {\n"
        "        for (auto url : urls)\n"
        "        {\n"
        "            const QUrl u = QUrl::fromUserInput(url, QDir::currentPath());\n"
        "\n"
        "            // Files on the command line, e.g. from a file manager starting KStars: the user asked for them, in front\n"
        "            KStars::Instance()->openFITS(u, true);\n"
        "        }\n"
        "    }\n"
        "#endif\n",
        "main.cpp createInstance Android branch",
    )

    path.write_text(text, encoding="utf-8")
    print("kstars/main.cpp: patched for Android")


def patch_kstars_h(root: Path) -> None:
    path = root / "kstars/kstars.h"
    text = path.read_text(encoding="utf-8")
    if "KSTARS_ANDROID_KSTARS_H" in text:
        print("kstars/kstars.h: already patched")
        return
    text = replace_exact(
        text,
        "#include <QDockWidget>\n"
        "#include <QtDBus/qtdbusglobal.h>\n"
        "#include <QtDBus/QDBusVariant>\n",
        "#include <QDockWidget>\n"
        "// KSTARS_ANDROID_KSTARS_H\n"
        "#ifndef Q_OS_ANDROID\n"
        "#include <QtDBus/qtdbusglobal.h>\n"
        "#include <QtDBus/QDBusVariant>\n"
        "#else\n"
        "#ifndef Q_SCRIPTABLE\n"
        "#define Q_SCRIPTABLE\n"
        "#endif\n"
        "#ifndef Q_NOREPLY\n"
        "#define Q_NOREPLY\n"
        "#endif\n"
        "#endif\n",
        "kstars.h DBus includes",
    )
    text = replace_exact(
        text,
        "        Q_SCRIPTABLE QDBusVariant getOption(const QString &name);\n",
        "#ifndef Q_OS_ANDROID\n"
        "        Q_SCRIPTABLE QDBusVariant getOption(const QString &name);\n"
        "#endif\n",
        "kstars.h getOption",
    )
    text = replace_exact(
        text,
        "        Q_SCRIPTABLE Q_NOREPLY void setOption(const QString &name, const QDBusVariant &value);\n",
        "#ifndef Q_OS_ANDROID\n"
        "        Q_SCRIPTABLE Q_NOREPLY void setOption(const QString &name, const QDBusVariant &value);\n"
        "#endif\n",
        "kstars.h setOption",
    )
    path.write_text(text, encoding="utf-8")
    print("kstars/kstars.h: patched for Android")


def patch_kstars_cpp(root: Path) -> None:
    path = root / "kstars/kstars.cpp"
    text = path.read_text(encoding="utf-8")
    if "KSTARS_ANDROID_KSTARS_CPP" in text:
        print("kstars/kstars.cpp: already patched")
        return
    text = replace_exact(
        text,
        '#include "fov.h"\n'
        '#include "kactionmenu.h"\n'
        '#include "kstarsadaptor.h"\n',
        '#include "fov.h"\n'
        '#include "kactionmenu.h"\n'
        "// KSTARS_ANDROID_KSTARS_CPP\n"
        "#ifndef Q_OS_ANDROID\n"
        '#include "kstarsadaptor.h"\n'
        "#endif\n",
        "kstars.cpp kstarsadaptor include",
    )
    text = replace_exact(
        text,
        "    if (!liveStacker)\n"
        "        new KstarsAdaptor(\n"
        "            this); // NOTE the weird case convention, which cannot be changed as the file is generated by the moc.\n",
        "#ifndef Q_OS_ANDROID\n"
        "    if (!liveStacker)\n"
        "        new KstarsAdaptor(\n"
        "            this); // NOTE the weird case convention, which cannot be changed as the file is generated by the moc.\n"
        "#endif\n",
        "kstars.cpp KstarsAdaptor",
    )
    text = replace_exact(
        text,
        "    if (!liveStacker)\n"
        "    {\n"
        '        // On Linux and macOS the "org.kde.kstars" service name is registered by KDBusService\n'
        "        // in main.cpp, which also provides single-instance behavior. Only the /KStars object is\n"
        "        // registered here so the D-Bus API remains reachable under that name.\n"
        '        QDBusConnection::sessionBus().registerObject("/KStars", this);\n'
        "#ifndef HAVE_DBUSADDONS\n"
        '        QDBusConnection::sessionBus().registerService("org.kde.kstars");\n'
        "#endif\n"
        "    }\n",
        "#ifndef Q_OS_ANDROID\n"
        "    if (!liveStacker)\n"
        "    {\n"
        '        // On Linux and macOS the "org.kde.kstars" service name is registered by KDBusService\n'
        "        // in main.cpp, which also provides single-instance behavior. Only the /KStars object is\n"
        "        // registered here so the D-Bus API remains reachable under that name.\n"
        '        QDBusConnection::sessionBus().registerObject("/KStars", this);\n'
        "#ifndef HAVE_DBUSADDONS\n"
        '        QDBusConnection::sessionBus().registerService("org.kde.kstars");\n'
        "#endif\n"
        "    }\n"
        "#endif\n",
        "kstars.cpp DBus register",
    )
    text = replace_exact(
        text,
        '    // Launch FITSViewer in live stacking mode\n'
        '    auto viewer = new FITSViewer(mainWindow, FITSViewer::Mode::LiveStacking);\n'
        '    viewer->show();\n'
        '    return true;\n'
        '}\n',
        '    // Launch FITSViewer in live stacking mode (KSTARS_ANDROID: FITS viewer disabled on Android)\n'
        '#ifdef HAVE_CFITSIO\n'
        '    auto viewer = new FITSViewer(mainWindow, FITSViewer::Mode::LiveStacking);\n'
        '    viewer->show();\n'
        '    return true;\n'
        '#else\n'
        '    Q_UNUSED(mainWindow);\n'
        '    qWarning() << "KStars Live Stacker is not available without CFITSIO";\n'
        '    return false;\n'
        '#endif\n'
        '}\n',
        "kstars.cpp launchLiveStacker FITS guard",
    )
    path.write_text(text, encoding="utf-8")
    print("kstars/kstars.cpp: patched for Android")


def patch_kstarsdbus_cpp(root: Path) -> None:
    path = root / "kstars/kstarsdbus.cpp"
    text = path.read_text(encoding="utf-8")
    if "KSTARS_ANDROID_KSTARSDBUS" in text:
        print("kstars/kstarsdbus.cpp: already patched")
        return
    old = """QDBusVariant KStars::getOption(const QString &name)
{
    //Some config items are not stored in the Options object while
    //the program is running; catch these here and returntheir current value.
    if (name == "FocusRA")
    {
        return QDBusVariant(QString::number(map()->focus()->ra().Hours(), 'f', 6));
    }
    if (name == "FocusDec")
    {
        return QDBusVariant(QString::number(map()->focus()->dec().Degrees(), 'f', 6));
    }

    auto propertyName = name;
    // Ensure first letter is always small-case so that Options can return the correct info
    propertyName[0] = propertyName.at(0).toLower();

    return QDBusVariant(Options::self()->property(propertyName.toLatin1().constData()));
}

void KStars::setOption(const QString &name, const QDBusVariant &value)
{
    auto propertyName = name;
    // Ensure first letter is always small-case so that Options can set the correct info
    propertyName[0] = propertyName.at(0).toLower();
    Options::self()->setProperty(propertyName.toLatin1().constData(), value.variant());
}"""
    new = "#ifndef Q_OS_ANDROID\n// KSTARS_ANDROID_KSTARSDBUS\n" + old + "\n#endif"
    text = replace_exact(text, old, new, "kstarsdbus.cpp getOption/setOption QDBus guard")
    path.write_text(text, encoding="utf-8")
    print("kstars/kstarsdbus.cpp: patched for Android")


def patch_simclock(root: Path) -> None:
    hpath = root / "kstars/time/simclock.h"
    htext = hpath.read_text(encoding="utf-8")
    if "KSTARS_ANDROID_SIMCLOCK" not in htext:
        htext = replace_exact(
            htext,
            "#include <QTimer>\n"
            "#include <QtDBus/qtdbusglobal.h>\n",
            "#include <QTimer>\n"
            "// KSTARS_ANDROID_SIMCLOCK\n"
            "#ifndef Q_OS_ANDROID\n"
            "#include <QtDBus/qtdbusglobal.h>\n"
            "#else\n"
            "#ifndef Q_SCRIPTABLE\n"
            "#define Q_SCRIPTABLE\n"
            "#endif\n"
            "#ifndef Q_NOREPLY\n"
            "#define Q_NOREPLY\n"
            "#endif\n"
            "#endif\n",
            "simclock.h DBus include",
        )
        hpath.write_text(htext, encoding="utf-8")
        print("kstars/time/simclock.h: patched for Android")

    cpath = root / "kstars/time/simclock.cpp"
    ctext = cpath.read_text(encoding="utf-8")
    if "KSTARS_ANDROID_SIMCLOCK" not in ctext:
        ctext = replace_exact(
            ctext,
            '#include "kstars.h"\n'
            '#include "simclockadaptor.h"\n',
            '#include "kstars.h"\n'
            "// KSTARS_ANDROID_SIMCLOCK\n"
            "#ifndef Q_OS_ANDROID\n"
            '#include "simclockadaptor.h"\n'
            "#endif\n",
            "simclock.cpp adaptor include",
        )
        ctext = replace_exact(
            ctext,
            "#ifndef KSTARS_LITE\n"
            "    new SimClockAdaptor(this);\n"
            '    QDBusConnection::sessionBus().registerObject("/KStars/SimClock", this);\n'
            "#endif\n",
            "#if !defined(KSTARS_LITE) && !defined(Q_OS_ANDROID)\n"
            "    new SimClockAdaptor(this);\n"
            '    QDBusConnection::sessionBus().registerObject("/KStars/SimClock", this);\n'
            "#endif\n",
            "simclock.cpp DBus register",
        )
        cpath.write_text(ctext, encoding="utf-8")
        print("kstars/time/simclock.cpp: patched for Android")


def patch_fov(root: Path) -> None:
    hpath = root / "kstars/auxiliary/fov.h"
    htext = hpath.read_text(encoding="utf-8")
    if "KSTARS_ANDROID_FOV" not in htext:
        htext = replace_exact(
            htext,
            "#include <QString>\n"
            "#include <QtDBus/QDBusArgument>\n",
            "#include <QString>\n"
            "// KSTARS_ANDROID_FOV\n"
            "#ifndef Q_OS_ANDROID\n"
            "#include <QtDBus/QDBusArgument>\n"
            "#endif\n",
            "fov.h DBus include",
        )
        htext = replace_exact(
            htext,
            "Q_DECLARE_METATYPE(FOV::Shape)\n"
            "QDBusArgument &operator<<(QDBusArgument &argument, const FOV::Shape &source);\n"
            "const QDBusArgument &operator>>(const QDBusArgument &argument, FOV::Shape &dest);\n",
            "Q_DECLARE_METATYPE(FOV::Shape)\n"
            "#ifndef Q_OS_ANDROID\n"
            "QDBusArgument &operator<<(QDBusArgument &argument, const FOV::Shape &source);\n"
            "const QDBusArgument &operator>>(const QDBusArgument &argument, FOV::Shape &dest);\n"
            "#endif\n",
            "fov.h DBus operators",
        )
        hpath.write_text(htext, encoding="utf-8")
        print("kstars/auxiliary/fov.h: patched for Android")

    cpath = root / "kstars/auxiliary/fov.cpp"
    ctext = cpath.read_text(encoding="utf-8")
    if "KSTARS_ANDROID_FOV" not in ctext:
        ctext = replace_exact(
            ctext,
            '#include "projections/projector.h"\n'
            '#include "fovadaptor.h"\n',
            '#include "projections/projector.h"\n'
            "// KSTARS_ANDROID_FOV\n"
            "#ifndef Q_OS_ANDROID\n"
            '#include "fovadaptor.h"\n'
            "#endif\n",
            "fov.cpp adaptor include",
        )
        ctext = replace_exact(
            ctext,
            '    qRegisterMetaType<FOV::Shape>("FOV::Shape");\n'
            "    qDBusRegisterMetaType<FOV::Shape>();\n"
            "\n"
            "    new FovAdaptor(this);\n"
            '    QDBusConnection::sessionBus().registerObject(QString("/KStars/FOV/%1").arg(getID()), this);\n'
            "\n"
            "    m_name  = n;\n",
            '    qRegisterMetaType<FOV::Shape>("FOV::Shape");\n'
            "#ifndef Q_OS_ANDROID\n"
            "    qDBusRegisterMetaType<FOV::Shape>();\n"
            "\n"
            "    new FovAdaptor(this);\n"
            '    QDBusConnection::sessionBus().registerObject(QString("/KStars/FOV/%1").arg(getID()), this);\n'
            "#endif\n"
            "\n"
            "    m_name  = n;\n",
            "fov.cpp first constructor DBus",
        )
        ctext = replace_exact(
            ctext,
            '    qRegisterMetaType<FOV::Shape>("FOV::Shape");\n'
            "    qDBusRegisterMetaType<FOV::Shape>();\n"
            "\n"
            "    new FovAdaptor(this);\n"
            '    QDBusConnection::sessionBus().registerObject(QString("/KStars/FOV/%1").arg(getID()), this);\n'
            "\n"
            '    m_name  = i18n("No FOV");\n',
            '    qRegisterMetaType<FOV::Shape>("FOV::Shape");\n'
            "#ifndef Q_OS_ANDROID\n"
            "    qDBusRegisterMetaType<FOV::Shape>();\n"
            "\n"
            "    new FovAdaptor(this);\n"
            '    QDBusConnection::sessionBus().registerObject(QString("/KStars/FOV/%1").arg(getID()), this);\n'
            "#endif\n"
            "\n"
            '    m_name  = i18n("No FOV");\n',
            "fov.cpp default constructor DBus",
        )
        old_ops = """QDBusArgument &operator<<(QDBusArgument &argument, const FOV::Shape &source)
{
    argument.beginStructure();
    argument << static_cast<int>(source);
    argument.endStructure();
    return argument;
}

const QDBusArgument &operator>>(const QDBusArgument &argument, FOV::Shape &dest)
{
    int a;
    argument.beginStructure();
    argument >> a;
    argument.endStructure();
    dest = static_cast<FOV::Shape>(a);
    return argument;
}"""
        new_ops = "#ifndef Q_OS_ANDROID\n" + old_ops + "\n#endif"
        ctext = replace_exact(ctext, old_ops, new_ops, "fov.cpp DBus operators")
        cpath.write_text(ctext, encoding="utf-8")
        print("kstars/auxiliary/fov.cpp: patched for Android")

    dpath = root / "kstars/dialogs/fovdialog.cpp"
    dtext = dpath.read_text(encoding="utf-8")
    if "KSTARS_ANDROID_FOV" not in dtext:
        dtext = replace_exact(
            dtext,
            "#include <QLineEdit>\n"
            "#include <QtDBus/QDBusReply>\n"
            "#include <QtDBus/QDBusInterface>\n",
            "#include <QLineEdit>\n"
            "// KSTARS_ANDROID_FOV\n"
            "#ifndef Q_OS_ANDROID\n"
            "#include <QtDBus/QDBusReply>\n"
            "#include <QtDBus/QDBusInterface>\n"
            "#endif\n",
            "fovdialog.cpp DBus includes",
        )
        dtext = replace_exact(
            dtext,
            '    connect(ui->DetectFromINDI, SIGNAL(clicked()), SLOT(slotDetectFromINDI()));\n',
            '    connect(ui->DetectFromINDI, SIGNAL(clicked()), SLOT(slotDetectFromINDI()));\n'
            "#ifdef Q_OS_ANDROID\n"
            "    ui->DetectFromINDI->setVisible(false);\n"
            "#endif\n",
            "fovdialog.cpp hide DetectFromINDI",
        )
        old_slot = """void NewFOV::slotDetectFromINDI()
{
    QDBusInterface alignInterface("org.kde.kstars",
                                  "/KStars/Ekos/Align",
                                  "org.kde.kstars.Ekos.Align",
                                  QDBusConnection::sessionBus());

    QDBusReply<QList<double>> cameraReply = alignInterface.call("cameraInfo");
    if (cameraReply.isValid())
    {
        QList<double> values = cameraReply.value();

        ui->cameraWidth->setValue(values[0]);
        ui->cameraHeight->setValue(values[1]);
        ui->cameraPixelSizeW->setValue(values[2]);
        ui->cameraPixelSizeH->setValue(values[3]);
    }

    QDBusReply<QList<double>> telescopeReply = alignInterface.call("telescopeInfo");
    if (telescopeReply.isValid())
    {
        QList<double> values = telescopeReply.value();
        ui->TLength2->setValue(values[0]);
        if (values.size() >= 3 && values[2] > 0.0)
            ui->CameraBarlowFactor->setValue(values[2]);
        else
            ui->CameraBarlowFactor->setValue(1.0);
    }

    QDBusReply<QList<double>> solutionReply = alignInterface.call("getSolutionResult");
    if (solutionReply.isValid())
    {
        QList<double> values = solutionReply.value();
        if (values[0] > -1e6)
            ui->FOVEditRotation->setText(QString::number(values[0]));
    }
}"""
        slot_body = old_slot[len("void NewFOV::slotDetectFromINDI()\n{"):].rstrip()
        if slot_body.endswith("}"):
            slot_body = slot_body[:-1].rstrip()
        new_slot = (
            "void NewFOV::slotDetectFromINDI()\n{\n#ifndef Q_OS_ANDROID\n"
            + slot_body
            + "\n#endif\n}"
        )
        dtext = replace_exact(dtext, old_slot, new_slot, "fovdialog.cpp slotDetectFromINDI guard")
        dpath.write_text(dtext, encoding="utf-8")
        print("kstars/dialogs/fovdialog.cpp: patched for Android")


def patch_skypoint(root: Path) -> None:
    hpath = root / "kstars/skyobjects/skypoint.h"
    htext = hpath.read_text(encoding="utf-8")
    if "KSTARS_ANDROID_SKYPOINT" not in htext:
        htext = replace_exact(
            htext,
            "#include <QList>\n"
            "#ifndef KSTARS_LITE\n"
            "#include <QtDBus/QDBusArgument>\n"
            "#endif\n",
            "#include <QList>\n"
            "// KSTARS_ANDROID_SKYPOINT\n"
            "#if !defined(KSTARS_LITE) && !defined(Q_OS_ANDROID)\n"
            "#include <QtDBus/QDBusArgument>\n"
            "#endif\n",
            "skypoint.h DBus include",
        )
        htext = replace_exact(
            htext,
            "#ifndef KSTARS_LITE\n"
            "Q_DECLARE_METATYPE(SkyPoint)\n"
            "QDBusArgument &operator<<(QDBusArgument &argument, const SkyPoint &source);\n"
            "const QDBusArgument &operator>>(const QDBusArgument &argument, SkyPoint &dest);\n"
            "#endif\n",
            "#ifndef KSTARS_LITE\n"
            "Q_DECLARE_METATYPE(SkyPoint)\n"
            "#ifndef Q_OS_ANDROID\n"
            "QDBusArgument &operator<<(QDBusArgument &argument, const SkyPoint &source);\n"
            "const QDBusArgument &operator>>(const QDBusArgument &argument, SkyPoint &dest);\n"
            "#endif\n"
            "#endif\n",
            "skypoint.h DBus operators declarations",
        )
        hpath.write_text(htext, encoding="utf-8")
        print("kstars/skyobjects/skypoint.h: patched for Android")

    cpath = root / "kstars/skyobjects/skypoint.cpp"
    ctext = cpath.read_text(encoding="utf-8")
    if "KSTARS_ANDROID_SKYPOINT" not in ctext:
        old_ops = """#ifndef KSTARS_LITE
QDBusArgument &operator<<(QDBusArgument &argument, const SkyPoint &source)
{
    argument.beginStructure();
    argument << source.ra().Hours() << source.dec().Degrees();
    argument.endStructure();
    return argument;
}

const QDBusArgument &operator>>(const QDBusArgument &argument, SkyPoint &dest)
{
    double ra, dec;
    argument.beginStructure();
    argument >> ra >> dec;
    argument.endStructure();
    dest = SkyPoint(ra, dec);
    return argument;
}
#endif"""
        new_ops = old_ops.replace("#ifndef KSTARS_LITE", "// KSTARS_ANDROID_SKYPOINT\n#if !defined(KSTARS_LITE) && !defined(Q_OS_ANDROID)", 1)
        ctext = replace_exact(ctext, old_ops, new_ops, "skypoint.cpp DBus operators definitions")
        cpath.write_text(ctext, encoding="utf-8")
        print("kstars/skyobjects/skypoint.cpp: patched for Android")


def patch_kspaths(root: Path) -> None:
    path = root / "kstars/auxiliary/kspaths.cpp"
    text = path.read_text(encoding="utf-8")
    if "KSTARS_ANDROID_KSPATHS" in text:
        print("kstars/auxiliary/kspaths.cpp: already patched")
        return
    text = text.replace(
        '#include "fitsviewer/fitsviewer.h"\n',
        "// KSTARS_ANDROID_KSPATHS\n"
        "#ifdef HAVE_CFITSIO\n"
        '#include "fitsviewer/fitsviewer.h"\n'
        "#endif\n",
        1,
    )

    old_locate_android = """#ifdef ANDROID
    // If we are running Android, check the reserved-file area
    if (findings.isEmpty())
    {
        QFileInfo const rfile("/data/data/org.kde.kstars.lite/qt-reserved-files/share/kstars/" + fileName);
        if (rfile.exists())
            return rfile.filePath();
    }
#endif"""
    new_locate_android = """#ifdef ANDROID
    // KSTARS_ANDROID: bundled data extracted from APK assets into internal app storage
    if (findings.isEmpty())
    {
        QStringList roots;
        const QString home = QString::fromLocal8Bit(qgetenv("HOME"));
        if (!home.isEmpty())
        {
            roots << QDir(home).filePath(QStringLiteral("kstars"))
                  << QDir(home).filePath(QStringLiteral("share"))
                  << home;
        }
        const QString appData = QStandardPaths::writableLocation(QStandardPaths::AppDataLocation);
        if (!appData.isEmpty())
            roots << QDir(appData).filePath(QStringLiteral("kstars")) << appData;
        for (const QString &root : roots)
        {
            const QString candidate = QDir(root).filePath(fileName);
            if (QFileInfo::exists(candidate))
                return candidate;
        }
    }
#endif"""
    text = replace_exact(text, old_locate_android, new_locate_android, "kspaths.cpp locate Android")

    old_locateall_android = """#ifdef ANDROID
    // If we are running Android, check the reserved-file area
    if (findings.isEmpty())
    {
        QFileInfo const rfile("/data/data/org.kde.kstars.lite/qt-reserved-files/share/kstars/" + fileName);
        if (rfile.exists())
            return { rfile.filePath() };
    }
#endif"""
    new_locateall_android = """#ifdef ANDROID
    // KSTARS_ANDROID: bundled data extracted from APK assets into internal app storage
    if (findings.isEmpty())
    {
        QStringList roots;
        const QString home = QString::fromLocal8Bit(qgetenv("HOME"));
        if (!home.isEmpty())
        {
            roots << QDir(home).filePath(QStringLiteral("kstars"))
                  << QDir(home).filePath(QStringLiteral("share"))
                  << home;
        }
        const QString appData = QStandardPaths::writableLocation(QStandardPaths::AppDataLocation);
        if (!appData.isEmpty())
            roots << QDir(appData).filePath(QStringLiteral("kstars")) << appData;
        for (const QString &root : roots)
        {
            const QString candidate = QDir(root).filePath(fileName);
            if (QFileInfo::exists(candidate))
                findings.append(candidate);
        }
    }
#endif"""
    text = replace_exact(text, old_locateall_android, new_locateall_android, "kspaths.cpp locateAll Android")

    old_writable = """QString KSPaths::writableLocation(QStandardPaths::StandardLocation type)
{
    switch (type)
    {
        case QStandardPaths::GenericDataLocation:
        case QStandardPaths::GenericCacheLocation:
        case QStandardPaths::GenericConfigLocation:
            qWarning("Call to writableLocation without an application-based location.");
            break;

        default:
            break;
    }

    //Q_ASSERT_X(type != QStandardPaths::GenericDataLocation, __FUNCTION__, "GenericDataLocation is not writable.");
    //Q_ASSERT_X(type != QStandardPaths::GenericConfigLocation, __FUNCTION__, "GenericConfigLocation is not writable.");
    //Q_ASSERT_X(type != QStandardPaths::GenericCacheLocation, __FUNCTION__, "GenericCacheLocation is not writable.");

#ifdef Q_OS_ANDROID
    // No more writableLocation calls on Generic(Data|Config|Cache)Location anymore in KStars
#endif

#ifdef Q_OS_WIN
    // As long as the application name on Windows and Linux is the same, no change here
#endif

    return QStandardPaths::writableLocation(type);
}"""
    new_writable = """QString KSPaths::writableLocation(QStandardPaths::StandardLocation type)
{
    switch (type)
    {
        case QStandardPaths::GenericDataLocation:
        case QStandardPaths::GenericCacheLocation:
        case QStandardPaths::GenericConfigLocation:
            qWarning("Call to writableLocation without an application-based location.");
            break;

        default:
            break;
    }

#ifdef Q_OS_ANDROID
    // KSTARS_ANDROID: map generic locations to writable app-private locations
    switch (type)
    {
        case QStandardPaths::GenericDataLocation:
            type = QStandardPaths::AppDataLocation;
            break;
        case QStandardPaths::GenericCacheLocation:
            type = QStandardPaths::CacheLocation;
            break;
        case QStandardPaths::GenericConfigLocation:
            type = QStandardPaths::AppConfigLocation;
            break;
        default:
            break;
    }
#endif

#ifdef Q_OS_WIN
    // As long as the application name on Windows and Linux is the same, no change here
#endif

    return QStandardPaths::writableLocation(type);
}"""
    text = replace_exact(text, old_writable, new_writable, "kspaths.cpp writableLocation Android")
    path.write_text(text, encoding="utf-8")
    print("kstars/auxiliary/kspaths.cpp: patched for Android")


def patch_thememanager(root: Path) -> None:
    path = root / "kstars/auxiliary/thememanager.cpp"
    text = path.read_text(encoding="utf-8")
    if "KSTARS_ANDROID_THEMEMANAGER" in text:
        print("kstars/auxiliary/thememanager.cpp: already patched")
        return
    text = replace_exact(
        text,
        "void Manager::slotChangePalette()\n{\n    updateCurrentDesktopDefaultThemePreview();\n",
        "void Manager::slotChangePalette()\n{\n    // KSTARS_ANDROID_THEMEMANAGER\n"
        "#ifdef Q_OS_ANDROID\n"
        "    // Preserve Plasma Breeze Dark palette, native Breeze 6 QStyle and breeze-dark icons\n"
        "    return;\n"
        "#endif\n"
        "    updateCurrentDesktopDefaultThemePreview();\n",
        "thememanager.cpp slotChangePalette",
    )
    old_pop = """void Manager::populateThemeMenu()
{
    if (!d->themeMenuAction)
    {
        return;
    }

    //QString theme(currentThemeName());"""
    new_pop = """void Manager::populateThemeMenu()
{
    if (!d->themeMenuAction)
    {
        return;
    }
#ifdef Q_OS_ANDROID
    d->themeMenuAction->clear();
    delete d->themeMenuActionGroup;
    d->themeMenuActionGroup = new QActionGroup(d->themeMenuAction);
    QAction *const androidDefaultAction = new QAction(defaultThemeName(), d->themeMenuActionGroup);
    androidDefaultAction->setCheckable(true);
    d->themeMenuAction->addAction(androidDefaultAction);
    return;
#endif

    //QString theme(currentThemeName());"""
    text = replace_exact(text, old_pop, new_pop, "thememanager.cpp populateThemeMenu")

    old_icon = """void Manager::setIconTheme(IconTheme theme)
{
    QString rccFile("breeze-icons.rcc");"""
    new_icon = """void Manager::setIconTheme(IconTheme theme)
{
#ifdef Q_OS_ANDROID
    Q_UNUSED(theme);
    QIcon::setThemeName(QStringLiteral("breeze-dark"));
    QIcon::setFallbackThemeName(QStringLiteral("breeze"));
    return;
#endif
    QString rccFile("breeze-icons.rcc");"""
    text = replace_exact(text, old_icon, new_icon, "thememanager.cpp setIconTheme")
    path.write_text(text, encoding="utf-8")
    print("kstars/auxiliary/thememanager.cpp: patched for Android")


def patch_ekos_h(root: Path) -> None:
    path = root / "kstars/ekos/ekos.h"
    text = path.read_text(encoding="utf-8")
    if "KSTARS_ANDROID_EKOS_H" in text:
        print("kstars/ekos/ekos.h: already patched")
        return
    text = replace_exact(
        text,
        "#include <QMetaType>\n"
        "#include <QtDBus/QDBusArgument>\n"
        "#include <QString>\n",
        "#include <QMetaType>\n"
        "// KSTARS_ANDROID_EKOS_H\n"
        "#ifndef Q_OS_ANDROID\n"
        "#include <QtDBus/QDBusArgument>\n"
        "#else\n"
        "class QDBusArgument;\n"
        "#endif\n"
        "#include <QString>\n",
        "ekos.h DBus include",
    )
    path.write_text(text, encoding="utf-8")
    print("kstars/ekos/ekos.h: patched for Android")


def patch_imageoverlay(root: Path) -> None:
    hpath = root / "kstars/skycomponents/imageoverlaycomponent.h"
    htext = hpath.read_text(encoding="utf-8")
    if "KSTARS_ANDROID_IMAGE_OVERLAY" not in htext:
        htext = replace_exact(
            htext,
            '#include "fitsviewer/fitsdata.h"\n',
            "// KSTARS_ANDROID_IMAGE_OVERLAY\n"
            "#ifndef Q_OS_ANDROID\n"
            '#include "fitsviewer/fitsdata.h"\n'
            "#endif\n",
            "imageoverlaycomponent.h fitsdata include",
        )
        htext = replace_exact(
            htext,
            "        void solverDone(bool timedOut, bool success, const FITSImage::Solution &solution, double elapsedSeconds);\n",
            "#ifndef Q_OS_ANDROID\n"
            "        void solverDone(bool timedOut, bool success, const FITSImage::Solution &solution, double elapsedSeconds);\n"
            "#endif\n",
            "imageoverlaycomponent.h solverDone decl",
        )
        hpath.write_text(htext, encoding="utf-8")
        print("kstars/skycomponents/imageoverlaycomponent.h: patched for Android")

    cpath = root / "kstars/skycomponents/imageoverlaycomponent.cpp"
    ctext = cpath.read_text(encoding="utf-8")
    if "KSTARS_ANDROID_IMAGE_OVERLAY" not in ctext:
        ctext = replace_exact(
            ctext,
            '#include "qtcompat.h"\n'
            '#include "ekos/auxiliary/solverutils.h"\n'
            '#include "ekos/auxiliary/stellarsolverprofile.h"\n',
            '#include "qtcompat.h"\n'
            "// KSTARS_ANDROID_IMAGE_OVERLAY\n"
            "#ifndef Q_OS_ANDROID\n"
            '#include "ekos/auxiliary/solverutils.h"\n'
            '#include "ekos/auxiliary/stellarsolverprofile.h"\n'
            "#endif\n",
            "imageoverlaycomponent.cpp solver includes",
        )
        ctext = replace_exact(
            ctext,
            "void ImageOverlayComponent::initSolverProfiles()\n"
            "{\n"
            "    const QList<SSolver::Parameters> optionsList = Ekos::loadAlignOptionsProfiles();\n"
            "\n"
            "    m_SolverProfile->clear();\n"
            "    for(auto &param : optionsList)\n"
            "        m_SolverProfile->addItem(param.listName);\n"
            "    m_SolverProfile->setCurrentIndex(Options::solveOptionsProfile());\n"
            "}\n",
            "void ImageOverlayComponent::initSolverProfiles()\n"
            "{\n"
            "#ifdef Q_OS_ANDROID\n"
            "    if (m_SolverProfile)\n"
            "    {\n"
            "        m_SolverProfile->clear();\n"
            "        m_SolverProfile->setEnabled(false);\n"
            "    }\n"
            "#else\n"
            "    const QList<SSolver::Parameters> optionsList = Ekos::loadAlignOptionsProfiles();\n"
            "\n"
            "    m_SolverProfile->clear();\n"
            "    for(auto &param : optionsList)\n"
            "        m_SolverProfile->addItem(param.listName);\n"
            "    m_SolverProfile->setCurrentIndex(Options::solveOptionsProfile());\n"
            "#endif\n"
            "}\n",
            "imageoverlaycomponent.cpp initSolverProfiles",
        )
        old_solve = """void ImageOverlayComponent::solveImage(const QString &filename)
{
    if (!m_Initialized) return;
    m_SolveButton->setText(i18n("Abort"));
    const int solverTimeout = Options::imageOverlayTimeout();

    auto profiles = Ekos::loadAlignOptionsProfiles();

    const int index = m_SolverProfile->currentIndex();
    auto parameters = index < profiles.size() ? profiles.at(index) : profiles.at(0);
    // Double search radius
    parameters.search_radius = parameters.search_radius * 2;

    m_Solver.reset(new SolverUtils(parameters, solverTimeout),  &QObject::deleteLater);
    connect(m_Solver.get(), &SolverUtils::done, this, &ImageOverlayComponent::solverDone, Qt::UniqueConnection);

    if (m_RowsToSolve.size() > 1)
        Q_EMIT updateLog(i18n("Solving: %1. %2 in queue.", filename, m_RowsToSolve.size()));
    else
        Q_EMIT updateLog(i18n("Solving: %1.", filename));

    // If the user added some RA/DEC/Scale values to the table, they will be used in the solve
    // (but aren't remembered in the DB unless the solve is successful).
    int row = m_RowsToSolve[0];
    QString raString = m_ImageOverlayTable->item(row, RA_COL)->text().toLatin1().data();
    QString decString = m_ImageOverlayTable->item(row, DEC_COL)->text().toLatin1().data();
    QString scaleString = m_ImageOverlayTable->item(row, ARCSEC_PER_PIXEL_COL)->text().toLatin1().data();

    dms raDMS, decDMS;
    const bool useHMS = isHMS(raString);
    const bool raOK = raDMS.setFromString(raString, !useHMS) && (raDMS.Degrees() != 0.00);
    const bool decOK = decDMS.setFromString(decString) && (decDMS.Degrees() != 0.00);
    bool scaleOK = false;
    double scale = scaleString.toDouble(&scaleOK);
    scaleOK = scaleOK && scale != 0.00;

    // Use the default scale if it is > 0 and scale was not specified in the UI table.
    if (!scaleOK && Options::imageOverlayDefaultScale() > 0.0001)
    {
        scale = Options::imageOverlayDefaultScale();
        scaleOK = true;
    }

    if (scaleOK)
    {
        // Search 25% around the scale
        m_Solver->useScale(true, scale, scale);
        m_Solver->setScaleTolerance(0.25);
    }
    if (raOK && decOK)
        m_Solver->usePosition(true, raDMS.Degrees(), decDMS.Degrees());

    m_Solver->runSolver(filename);
}"""
        new_solve = """void ImageOverlayComponent::solveImage(const QString &filename)
{
#ifdef Q_OS_ANDROID
    Q_UNUSED(filename);
    Q_EMIT updateLog(i18n("Plate solving is not available on Android."));
#else
    if (!m_Initialized) return;
    m_SolveButton->setText(i18n("Abort"));
    const int solverTimeout = Options::imageOverlayTimeout();

    auto profiles = Ekos::loadAlignOptionsProfiles();

    const int index = m_SolverProfile->currentIndex();
    auto parameters = index < profiles.size() ? profiles.at(index) : profiles.at(0);
    // Double search radius
    parameters.search_radius = parameters.search_radius * 2;

    m_Solver.reset(new SolverUtils(parameters, solverTimeout),  &QObject::deleteLater);
    connect(m_Solver.get(), &SolverUtils::done, this, &ImageOverlayComponent::solverDone, Qt::UniqueConnection);

    if (m_RowsToSolve.size() > 1)
        Q_EMIT updateLog(i18n("Solving: %1. %2 in queue.", filename, m_RowsToSolve.size()));
    else
        Q_EMIT updateLog(i18n("Solving: %1.", filename));

    // If the user added some RA/DEC/Scale values to the table, they will be used in the solve
    // (but aren't remembered in the DB unless the solve is successful).
    int row = m_RowsToSolve[0];
    QString raString = m_ImageOverlayTable->item(row, RA_COL)->text().toLatin1().data();
    QString decString = m_ImageOverlayTable->item(row, DEC_COL)->text().toLatin1().data();
    QString scaleString = m_ImageOverlayTable->item(row, ARCSEC_PER_PIXEL_COL)->text().toLatin1().data();

    dms raDMS, decDMS;
    const bool useHMS = isHMS(raString);
    const bool raOK = raDMS.setFromString(raString, !useHMS) && (raDMS.Degrees() != 0.00);
    const bool decOK = decDMS.setFromString(decString) && (decDMS.Degrees() != 0.00);
    bool scaleOK = false;
    double scale = scaleString.toDouble(&scaleOK);
    scaleOK = scaleOK && scale != 0.00;

    // Use the default scale if it is > 0 and scale was not specified in the UI table.
    if (!scaleOK && Options::imageOverlayDefaultScale() > 0.0001)
    {
        scale = Options::imageOverlayDefaultScale();
        scaleOK = true;
    }

    if (scaleOK)
    {
        // Search 25% around the scale
        m_Solver->useScale(true, scale, scale);
        m_Solver->setScaleTolerance(0.25);
    }
    if (raOK && decOK)
        m_Solver->usePosition(true, raDMS.Degrees(), decDMS.Degrees());

    m_Solver->runSolver(filename);
#endif
}"""
        ctext = replace_exact(ctext, old_solve, new_solve, "imageoverlaycomponent.cpp solveImage")

        old_abort = """void ImageOverlayComponent::abortSolving()
{
    if (!m_Initialized) return;
    m_RowsToSolve.clear();
    if (m_Solver)
        m_Solver->abort();
    Q_EMIT updateLog(i18n("Solving aborted."));
    m_SolveButton->setText(i18n("Solve"));
}"""
        new_abort = """void ImageOverlayComponent::abortSolving()
{
#ifdef Q_OS_ANDROID
    m_RowsToSolve.clear();
#else
    if (!m_Initialized) return;
    m_RowsToSolve.clear();
    if (m_Solver)
        m_Solver->abort();
    Q_EMIT updateLog(i18n("Solving aborted."));
    m_SolveButton->setText(i18n("Solve"));
#endif
}"""
        ctext = replace_exact(ctext, old_abort, new_abort, "imageoverlaycomponent.cpp abortSolving")

        old_start = """void ImageOverlayComponent::startSolving()
{
    if (!m_Initialized) return;"""
        new_start = """void ImageOverlayComponent::startSolving()
{
#ifdef Q_OS_ANDROID
    Q_EMIT updateLog(i18n("Plate solving is not available on Android."));
    return;
#else
    if (!m_Initialized) return;"""
        ctext = replace_exact(ctext, old_start, new_start, "imageoverlaycomponent.cpp startSolving head")

        # Close the #else at end of startSolving() right before reload() and guard solverDone
        old_start_end = """        auto img = getQImage(filename);
        m_Overlays[row].m_Width = img->width();
        m_Overlays[row].m_Height = img->height();
        solveImage(filename);
    }
}

void ImageOverlayComponent::reload()"""
        new_start_end = """        auto img = getQImage(filename);
        m_Overlays[row].m_Width = img->width();
        m_Overlays[row].m_Height = img->height();
        solveImage(filename);
    }
#endif
}

void ImageOverlayComponent::reload()"""
        ctext = replace_exact(ctext, old_start_end, new_start_end, "imageoverlaycomponent.cpp startSolving end")

        old_solver_done_marker = """void ImageOverlayComponent::solverDone(bool timedOut, bool success, const FITSImage::Solution &solution,
                                       double elapsedSeconds)
{
"""
        new_solver_done_marker = "#ifndef Q_OS_ANDROID\n" + old_solver_done_marker
        ctext = replace_exact(ctext, old_solver_done_marker, new_solver_done_marker, "imageoverlaycomponent.cpp solverDone start")
        # Append #endif at very end of file (solverDone is last function)
        if not ctext.rstrip().endswith("#endif"):
            ctext = ctext.rstrip() + "\n#endif // !Q_OS_ANDROID\n"

        cpath.write_text(ctext, encoding="utf-8")
        print("kstars/skycomponents/imageoverlaycomponent.cpp: patched for Android")

    opath = root / "kstars/options/opsimageoverlay.cpp"
    otext = opath.read_text(encoding="utf-8")
    if "KSTARS_ANDROID_IMAGE_OVERLAY" not in otext:
        otext = replace_exact(
            otext,
            '#include "opsimageoverlay.h"\n'
            '\n'
            '#include "ekos/auxiliary/stellarsolverprofileeditor.h"\n',
            '#include "opsimageoverlay.h"\n'
            '\n'
            "// KSTARS_ANDROID_IMAGE_OVERLAY\n"
            "#ifndef Q_OS_ANDROID\n"
            '#include "ekos/auxiliary/stellarsolverprofileeditor.h"\n'
            "#endif\n",
            "opsimageoverlay.cpp include",
        )
        old_editor = """    editAlignProfile->setIcon(QIcon::fromTheme("document-edit"));
    editAlignProfile->setAttribute(Qt::WA_LayoutUsesWidgetRect);

    KConfigDialog * m_EditorDialog = new KConfigDialog(this, "imageOverlayProfileEditor", Options::self());
    m_ProfileEditor.reset(new Ekos::StellarSolverProfileEditor(this, Ekos::AlignProfiles, m_EditorDialog));
    KPageWidgetItem *page = m_EditorDialog->addPage(m_ProfileEditor.get(), i18n("Image Overlay Align Options Profiles Editor"));

    connect(editAlignProfile, &QAbstractButton::clicked, this, [this, page]
    {
        m_ProfileEditor->loadProfile(imageOverlaySolverProfile->currentText());
        KConfigDialog * d = KConfigDialog::exists("imageOverlayProfileEditor");
        if(d)
        {
            d->setCurrentPage(page);
            d->show();
        }
    });
"""
        new_editor = """#ifndef Q_OS_ANDROID
    editAlignProfile->setIcon(QIcon::fromTheme("document-edit"));
    editAlignProfile->setAttribute(Qt::WA_LayoutUsesWidgetRect);

    KConfigDialog * m_EditorDialog = new KConfigDialog(this, "imageOverlayProfileEditor", Options::self());
    m_ProfileEditor.reset(new Ekos::StellarSolverProfileEditor(this, Ekos::AlignProfiles, m_EditorDialog));
    KPageWidgetItem *page = m_EditorDialog->addPage(m_ProfileEditor.get(), i18n("Image Overlay Align Options Profiles Editor"));

    connect(editAlignProfile, &QAbstractButton::clicked, this, [this, page]
    {
        m_ProfileEditor->loadProfile(imageOverlaySolverProfile->currentText());
        KConfigDialog * d = KConfigDialog::exists("imageOverlayProfileEditor");
        if(d)
        {
            d->setCurrentPage(page);
            d->show();
        }
    });
#else
    solveButton->setVisible(false);
    editAlignProfile->setVisible(false);
    imageOverlaySolverProfile->setVisible(false);
    if (kcfg_ImageOverlayTimeout) kcfg_ImageOverlayTimeout->setEnabled(false);
    if (kcfg_ImageOverlayDefaultScale) kcfg_ImageOverlayDefaultScale->setEnabled(false);
#endif
"""
        otext = replace_exact(otext, old_editor, new_editor, "opsimageoverlay.cpp editor block")
        opath.write_text(otext, encoding="utf-8")
        print("kstars/options/opsimageoverlay.cpp: patched for Android")


def patch_opsdeveloper(root: Path) -> None:
    path = root / "kstars/options/opsdeveloper.cpp"
    text = path.read_text(encoding="utf-8")
    if "KSTARS_ANDROID_OPS_DEVELOPER" in text:
        print("kstars/options/opsdeveloper.cpp: already patched")
        return
    text = replace_exact(
        text,
        '#include "kstarsdata.h"\n'
        '#include "../fitsviewer/bayerparameters.h"\n'
        '\n'
        'OpsDeveloper::OpsDeveloper() : QFrame(KStars::Instance())\n'
        '{\n'
        '    setupUi(this);\n'
        '\n'
        '    // Fill the engine combos\n'
        '    kcfg_ImageDebayerEngine->clear();\n'
        '    kcfg_StackDebayerEngine->clear();\n'
        '    for (int i = 0; i < static_cast<int>(DebayerEngine::MAX_ITEMS); i++)\n'
        '    {\n'
        '        kcfg_ImageDebayerEngine->addItem(BayerUtils::debayerEngineToString(static_cast<DebayerEngine>(i)), i);\n'
        '        kcfg_StackDebayerEngine->addItem(BayerUtils::debayerEngineToString(static_cast<DebayerEngine>(i)), i);\n'
        '    }\n'
        '    kcfg_ImageDebayerEngine->setToolTip(BayerUtils::debayerEngineToolTip());\n'
        '    kcfg_ImageDebayerEngine->setCurrentIndex(static_cast<int>(Options::imageDebayerEngine()));\n'
        '    kcfg_StackDebayerEngine->setToolTip(BayerUtils::debayerEngineToolTip());\n'
        '    kcfg_StackDebayerEngine->setCurrentIndex(static_cast<int>(Options::stackDebayerEngine()));\n'
        '    // Connection for Image Debayering\n'
        '    connect(kcfg_ImageDebayerEngine, QOverload<int>::of(&QComboBox::currentIndexChanged), [this]()\n'
        '    {\n'
        '        updateAlgoList(kcfg_ImageDebayerEngine, kcfg_ImageDebayerAlgo);\n'
        '    });\n'
        '\n'
        '    // Connection for Stack Debayering\n'
        '    connect(kcfg_StackDebayerEngine, QOverload<int>::of(&QComboBox::currentIndexChanged), [this]()\n'
        '    {\n'
        '        updateAlgoList(kcfg_StackDebayerEngine, kcfg_StackDebayerAlgo);\n'
        '    });\n'
        '\n'
        '    // Initial sync\n'
        '    updateAlgoList(kcfg_ImageDebayerEngine, kcfg_ImageDebayerAlgo);\n'
        '    updateAlgoList(kcfg_StackDebayerEngine, kcfg_StackDebayerAlgo);\n'
        '}\n',
        '#include "kstarsdata.h"\n'
        "// KSTARS_ANDROID_OPS_DEVELOPER\n"
        "#ifndef Q_OS_ANDROID\n"
        '#include "../fitsviewer/bayerparameters.h"\n'
        "#endif\n"
        '\n'
        'OpsDeveloper::OpsDeveloper() : QFrame(KStars::Instance())\n'
        '{\n'
        '    setupUi(this);\n'
        "#ifndef Q_OS_ANDROID\n"
        '    // Fill the engine combos\n'
        '    kcfg_ImageDebayerEngine->clear();\n'
        '    kcfg_StackDebayerEngine->clear();\n'
        '    for (int i = 0; i < static_cast<int>(DebayerEngine::MAX_ITEMS); i++)\n'
        '    {\n'
        '        kcfg_ImageDebayerEngine->addItem(BayerUtils::debayerEngineToString(static_cast<DebayerEngine>(i)), i);\n'
        '        kcfg_StackDebayerEngine->addItem(BayerUtils::debayerEngineToString(static_cast<DebayerEngine>(i)), i);\n'
        '    }\n'
        '    kcfg_ImageDebayerEngine->setToolTip(BayerUtils::debayerEngineToolTip());\n'
        '    kcfg_ImageDebayerEngine->setCurrentIndex(static_cast<int>(Options::imageDebayerEngine()));\n'
        '    kcfg_StackDebayerEngine->setToolTip(BayerUtils::debayerEngineToolTip());\n'
        '    kcfg_StackDebayerEngine->setCurrentIndex(static_cast<int>(Options::stackDebayerEngine()));\n'
        '    // Connection for Image Debayering\n'
        '    connect(kcfg_ImageDebayerEngine, QOverload<int>::of(&QComboBox::currentIndexChanged), [this]()\n'
        '    {\n'
        '        updateAlgoList(kcfg_ImageDebayerEngine, kcfg_ImageDebayerAlgo);\n'
        '    });\n'
        '\n'
        '    // Connection for Stack Debayering\n'
        '    connect(kcfg_StackDebayerEngine, QOverload<int>::of(&QComboBox::currentIndexChanged), [this]()\n'
        '    {\n'
        '        updateAlgoList(kcfg_StackDebayerEngine, kcfg_StackDebayerAlgo);\n'
        '    });\n'
        '\n'
        '    // Initial sync\n'
        '    updateAlgoList(kcfg_ImageDebayerEngine, kcfg_ImageDebayerAlgo);\n'
        '    updateAlgoList(kcfg_StackDebayerEngine, kcfg_StackDebayerAlgo);\n'
        "#else\n"
        "    // FITS debayer engines are disabled on Android\n"
        "    if (kcfg_ImageDebayerEngine) kcfg_ImageDebayerEngine->setEnabled(false);\n"
        "    if (kcfg_ImageDebayerAlgo) kcfg_ImageDebayerAlgo->setEnabled(false);\n"
        "    if (kcfg_StackDebayerEngine) kcfg_StackDebayerEngine->setEnabled(false);\n"
        "    if (kcfg_StackDebayerAlgo) kcfg_StackDebayerAlgo->setEnabled(false);\n"
        "    if (gridGroupBox) gridGroupBox->setEnabled(false);\n"
        "#endif\n"
        '}\n',
        "opsdeveloper.cpp constructor",
    )
    text = replace_exact(
        text,
        "void OpsDeveloper::updateAlgoList(QComboBox *engineCombo, QComboBox *algoCombo)\n"
        "{\n"
        "    if (!engineCombo || !algoCombo)\n"
        "        return;\n",
        "void OpsDeveloper::updateAlgoList(QComboBox *engineCombo, QComboBox *algoCombo)\n"
        "{\n"
        "#ifdef Q_OS_ANDROID\n"
        "    Q_UNUSED(engineCombo);\n"
        "    Q_UNUSED(algoCombo);\n"
        "    return;\n"
        "#else\n"
        "    if (!engineCombo || !algoCombo)\n"
        "        return;\n",
        "opsdeveloper.cpp updateAlgoList head",
    )
    # Close #else before the closing brace of updateAlgoList (last function)
    text = replace_exact(
        text,
        "    algoCombo->blockSignals(false);\n}",
        "    algoCombo->blockSignals(false);\n#endif\n}",
        "opsdeveloper.cpp updateAlgoList end",
    )
    path.write_text(text, encoding="utf-8")
    print("kstars/options/opsdeveloper.cpp: patched for Android")


def patch_kstarsinit(root: Path) -> None:
    path = root / "kstars/kstarsinit.cpp"
    text = path.read_text(encoding="utf-8")
    if "KSTARS_ANDROID_INIT" in text:
        print("kstars/kstarsinit.cpp: already patched")
        return
    # Hide disabled desktop actions at end of initActions()
    old_end = """    domeGroup->setEnabled(false);
#endif
}

void KStars::repopulateOrientation()"""
    new_end = """    domeGroup->setEnabled(false);
#endif
#ifdef Q_OS_ANDROID
    // KSTARS_ANDROID_INIT: hide disabled desktop-only actions cleanly
    for (const char *name : {"open_file", "open_recent", "blink_directory", "live_stacker",
                             "run_script", "scriptbuilder", "XPlanet", "ekos", "pushToAssistant",
                             "imagingPlanner", "device_manager", "custom_drivers", "indi_cpl",
                             "telescope_wizard", "moonphasetool", "glossary", "opengl"}) {
        if (QAction *a = actionCollection()->action(QString::fromLatin1(name))) {
            a->setVisible(false);
            a->setEnabled(false);
        }
    }
#endif
}

void KStars::repopulateOrientation()"""
    text = replace_exact(text, old_end, new_end, "kstarsinit.cpp hide actions")

    old_wiz = """    //If this is the first startup, show the wizard
    if (Options::runStartupWizard())
    {
        slotWizard();
    }

    // Update comets and asteroids if enabled.
    if (Options::orbitalElementsAutoUpdate())
    {
        slotUpdateComets(true);
        slotUpdateAsteroids(true);
    }
"""
    new_wiz = """#ifndef Q_OS_ANDROID
    //If this is the first startup, show the wizard
    if (Options::runStartupWizard())
    {
        slotWizard();
    }

    // Update comets and asteroids if enabled.
    if (Options::orbitalElementsAutoUpdate())
    {
        slotUpdateComets(true);
        slotUpdateAsteroids(true);
    }
#endif
"""
    text = replace_exact(text, old_wiz, new_wiz, "kstarsinit.cpp skip startup wizard/auto-update on Android")
    path.write_text(text, encoding="utf-8")
    print("kstars/kstarsinit.cpp: patched for Android")


def patch_wiview(root: Path) -> None:
    hpath = root / "kstars/tools/whatsinteresting/wiview.h"
    htext = hpath.read_text(encoding="utf-8")
    if "KSTARS_ANDROID_WIVIEW" not in htext:
        htext = replace_exact(
            htext,
            "class QQuickItem;\n"
            "class QQuickView;\n",
            "class QQuickItem;\n"
            "// KSTARS_ANDROID_WIVIEW\n"
            "#ifdef Q_OS_ANDROID\n"
            "class QQuickWidget;\n"
            "using WIBaseView = QQuickWidget;\n"
            "#else\n"
            "class QQuickView;\n"
            "using WIBaseView = QQuickView;\n"
            "#endif\n",
            "wiview.h QQuickView type",
        )
        htext = replace_exact(
            htext,
            "        inline QQuickView *getWIBaseView() const\n",
            "        inline WIBaseView *getWIBaseView() const\n",
            "wiview.h getWIBaseView return type",
        )
        htext = replace_exact(
            htext,
            "        QQuickView *m_BaseView { nullptr };\n",
            "        WIBaseView *m_BaseView { nullptr };\n",
            "wiview.h m_BaseView member type",
        )
        hpath.write_text(htext, encoding="utf-8")
        print("kstars/tools/whatsinteresting/wiview.h: patched for Android")

    cpath = root / "kstars/tools/whatsinteresting/wiview.cpp"
    ctext = cpath.read_text(encoding="utf-8")
    if "KSTARS_ANDROID_WIVIEW" not in ctext:
        ctext = replace_exact(
            ctext,
            "#include <QQuickItem>\n"
            "#include <QQuickView>\n",
            "#include <QQuickItem>\n"
            "// KSTARS_ANDROID_WIVIEW\n"
            "#ifdef Q_OS_ANDROID\n"
            "#include <QQmlEngine>\n"
            "#include <QQuickWidget>\n"
            "#else\n"
            "#include <QQuickView>\n"
            "#endif\n",
            "wiview.cpp QQuick include",
        )
        ctext = replace_exact(
            ctext,
            "    m_Ctxt = m_BaseView->rootContext();\n",
            "    m_Ctxt = m_BaseView->rootContext();\n"
            "#ifdef Q_OS_ANDROID\n"
            "    if (QQmlEngine *qmlEngine = m_BaseView->engine()) {\n"
            "        const QString homeDir = QString::fromLocal8Bit(qgetenv(\"HOME\"));\n"
            "        if (!homeDir.isEmpty()) {\n"
            "            qmlEngine->addImportPath(homeDir + QStringLiteral(\"/qml\"));\n"
            "            qmlEngine->addImportPath(homeDir + QStringLiteral(\"/imports\"));\n"
            "        }\n"
            "    }\n"
            "#endif\n",
            "wiview.cpp Android QML import path",
        )
        ctext = replace_exact(
            ctext,
            "    m_BaseView = new QQuickView();\n",
            "#ifdef Q_OS_ANDROID\n"
            "    m_BaseView = new QQuickWidget();\n"
            "#else\n"
            "    m_BaseView = new QQuickView();\n"
            "#endif\n",
            "wiview.cpp QQuick construction",
        )
        ctext = replace_exact(
            ctext,
            "    m_BaseView->setResizeMode(QQuickView::SizeRootObjectToView);\n"
            "    m_BaseView->show();\n",
            "#ifdef Q_OS_ANDROID\n"
            "    m_BaseView->setResizeMode(QQuickWidget::SizeRootObjectToView);\n"
            "#else\n"
            "    m_BaseView->setResizeMode(QQuickView::SizeRootObjectToView);\n"
            "    m_BaseView->show();\n"
            "#endif\n",
            "wiview.cpp resize/show",
        )
        cpath.write_text(ctext, encoding="utf-8")
        print("kstars/tools/whatsinteresting/wiview.cpp: patched for Android")


def patch_kstarsactions(root: Path) -> None:
    path = root / "kstars/kstarsactions.cpp"
    text = path.read_text(encoding="utf-8")
    if "KSTARS_ANDROID_ACTIONS" in text:
        print("kstars/kstarsactions.cpp: already patched")
        return
    text = replace_exact(
        text,
        "#include <QQuickWindow>\n"
        "#include <QQuickView>\n",
        "#include <QQuickWindow>\n"
        "#ifdef Q_OS_ANDROID\n"
        "#include <QQuickWidget>\n"
        "#else\n"
        "#include <QQuickView>\n"
        "#endif\n",
        "kstarsactions.cpp QQuickWidget include",
    )
    old = """        QWidget *container = QWidget::createWindowContainer(m_WIView->getWIBaseView());
        m_wiDock->setWidget(container);
"""
    new = """#ifdef Q_OS_ANDROID
        // KSTARS_ANDROID_ACTIONS: QQuickWidget embeds directly into the dock on Android
        m_wiDock->setWidget(m_WIView->getWIBaseView());
#else
        QWidget *container = QWidget::createWindowContainer(m_WIView->getWIBaseView());
        m_wiDock->setWidget(container);
#endif
"""
    text = replace_exact(text, old, new, "kstarsactions.cpp WIView dock embed")
    path.write_text(text, encoding="utf-8")
    print("kstars/kstarsactions.cpp: patched for Android")


def main() -> int:
    if len(sys.argv) != 2:
        print("Usage: patch_kstars.py <kstars-source-dir>", file=sys.stderr)
        return 2
    root = Path(sys.argv[1]).resolve()
    if not (root / "CMakeLists.txt").is_file() or not (root / "kstars/main.cpp").is_file():
        print(f"ERROR: {root} does not look like KStars source", file=sys.stderr)
        return 1

    patch_root_cmake(root)
    patch_datahandlers_cmake(root)
    patch_htmesh_cmake(root)
    patch_kstars_cmake(root)
    patch_kstars_ui_rc(root)
    patch_scrollbar_qml(root)
    patch_main_cpp(root)
    patch_kstars_h(root)
    patch_kstars_cpp(root)
    patch_kstarsdbus_cpp(root)
    patch_simclock(root)
    patch_fov(root)
    patch_skypoint(root)
    patch_kspaths(root)
    patch_thememanager(root)
    patch_ekos_h(root)
    patch_imageoverlay(root)
    patch_opsdeveloper(root)
    patch_kstarsinit(root)
    patch_wiview(root)
    patch_kstarsactions(root)
    print("KStars Android patches applied successfully.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
