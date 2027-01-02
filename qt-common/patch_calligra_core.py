#!/usr/bin/env python3
"""Idempotent Android (arm64-v8a / x86_64) patches for Calligra 4.x (27.03.70).

Applied once to the shared per-ABI Calligra core source tree before building
the reusable Calligra library/plugin/data prefix cached in qt-common.

What this patches:
  - Root CMakeLists.txt: drop Qt6::Test / Qt6::Quick / Qt6::QuickControls2
    from required check on Android, make KF6::Crash optional, skip
    Qt6Keychain, make Perl optional, skip desktop launcher/translations/
    clang-format/git hooks, enable PIC + AUTORCC, define deferred
    VERSION/SOVERSION stripping for all shared/module libraries, require
    CALLIGRA_ANDROID_RNG2CPP_HOST (host-built rng2cpp).
  - CalligraProducts.cmake: define ANDROID_CALLIGRA productset covering
    Words/Sheets/Stage/Karbon parts + shapes/tools/dockers + all core filters.
  - devtools/CMakeLists.txt + libs/odf/writeodf/CMakeLists.txt: run the
    host rng2cpp executable instead of trying to execute an Android binary.
  - words/sheets/stage/karbon CMake: skip desktop app executables on Android
    while keeping all part libraries, plugins, templates, styles and icons.
  - filters/words/CMakeLists.txt (+ wv2/src/CMakeLists.txt): avoid cross-compile
    try_run for iconv, guard msword-odf on iconv availability.
  - libs/main: guard KCrash, skip Qt command-line parser, add KoAndroidHooks,
    embed Calligra XMLGUI .rc files in a QRC resource, add
    KoApplication::openDocumentUrl(), Android local-file open checks,
    ui_standards.rc resource fallback, main toolbar visibility guard,
    KDirNotify guard.
  - libs/store/KoEncryptedStore.cpp: guard Qt6Keychain include/namespace.
  - libs/widgets/KoResourcePaths.cpp + all Calligra source: map
    QStandardPaths::GenericDataLocation to AppDataLocation (filesDir).
  - libs/widgetutils/KoFileDialog.cpp: default to /storage/emulated/0 and
    normalize "All files (*)" secondary filter.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path


def msg(text: str) -> None:
    print(f"[patch_calligra_core] {text}")


def write_if_changed(path: Path, text: str) -> bool:
    if path.is_file() and path.read_text(encoding="utf-8") == text:
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return True


def replace_exact(path: Path, old: str, new: str, desc: str, marker: str | None = None) -> None:
    text = path.read_text(encoding="utf-8")
    if marker and marker in text:
        return
    count = text.count(old)
    if count != 1:
        raise SystemExit(
            f"ERROR: {desc}: expected 1 anchor in {path}, found {count}\n--- anchor ---\n{old[:800]}"
        )
    path.write_text(text.replace(old, new, 1), encoding="utf-8")
    msg(f"patched {desc}: {path}")


def ensure_marker_block(path: Path, marker: str, block: str, desc: str) -> None:
    text = path.read_text(encoding="utf-8")
    if marker in text:
        return
    path.write_text(text + "\n" + block, encoding="utf-8")
    msg(f"appended {desc}: {path}")


def patch_root_cmake(root: Path) -> None:
    p = root / "CMakeLists.txt"

    replace_exact(
        p,
        'project(calligra VERSION ${RELEASE_SERVICE_VERSION})\n',
        '''project(calligra VERSION ${RELEASE_SERVICE_VERSION})

# CALLIGRA_ANDROID_DEFER
if(ANDROID)
    set(CMAKE_POSITION_INDEPENDENT_CODE ON)
    set(CMAKE_AUTORCC ON)
    function(calligra_android_strip_versions _dir)
        get_property(_targets DIRECTORY "${_dir}" PROPERTY BUILDSYSTEM_TARGETS)
        foreach(_t IN LISTS _targets)
            get_target_property(_type "${_t}" TYPE)
            if(_type MATCHES "SHARED_LIBRARY|MODULE_LIBRARY")
                set_property(TARGET "${_t}" PROPERTY VERSION)
                set_property(TARGET "${_t}" PROPERTY SOVERSION)
            endif()
        endforeach()
        get_property(_subdirs DIRECTORY "${_dir}" PROPERTY SUBDIRECTORIES)
        foreach(_sub IN LISTS _subdirs)
            calligra_android_strip_versions("${_sub}")
        endforeach()
    endfunction()
    cmake_language(DEFER CALL calligra_android_strip_versions "${CMAKE_SOURCE_DIR}")
endif()
''',
        "root Android PIC/AUTORCC/version-strip deferred hook",
        "# CALLIGRA_ANDROID_DEFER",
    )

    # Calligra unconditionally calls ecm_add_test() in several filter subdirs
    # (e.g. filters/sheets/xlsx) even with BUILD_TESTING=OFF; make them no-ops
    # on Android so Qt6::Test is not required and cross test binaries are not
    # generated.
    replace_exact(
        p,
        "include(ECMAddTests)\n",
        '''include(ECMAddTests)

# CALLIGRA_ANDROID_NO_TESTS
if(ANDROID)
    function(ecm_add_test)
    endfunction()
    function(ecm_add_tests)
    endfunction()
endif()
''',
        "root Android no-op ecm_add_test macros",
        "# CALLIGRA_ANDROID_NO_TESTS",
    )

    replace_exact(
        p,
        '''find_package(KF6 ${REQUIRED_KF6_VERSION} REQUIRED
    COMPONENTS
    Archive
    Completion
    Config
    ConfigWidgets
    CoreAddons
    Crash
    GuiAddons
    I18n
    IconThemes
    ItemViews
    JobWidgets
    KCMUtils
    KIO
    Notifications
    NotifyConfig
    Sonnet
    TextWidgets
    WidgetsAddons
    WindowSystem
    XmlGui
)
''',
        '''# CALLIGRA_ANDROID_KF6_COMPONENTS
if(ANDROID)
    find_package(KF6 ${REQUIRED_KF6_VERSION} REQUIRED
        COMPONENTS
        Archive
        Completion
        Config
        ConfigWidgets
        CoreAddons
        GuiAddons
        I18n
        IconThemes
        ItemViews
        JobWidgets
        KCMUtils
        KIO
        Notifications
        NotifyConfig
        Sonnet
        TextWidgets
        WidgetsAddons
        WindowSystem
        XmlGui
    )
else()
    find_package(KF6 ${REQUIRED_KF6_VERSION} REQUIRED
        COMPONENTS
        Archive
        Completion
        Config
        ConfigWidgets
        CoreAddons
        Crash
        GuiAddons
        I18n
        IconThemes
        ItemViews
        JobWidgets
        KCMUtils
        KIO
        Notifications
        NotifyConfig
        Sonnet
        TextWidgets
        WidgetsAddons
        WindowSystem
        XmlGui
    )
endif()
''',
        "root KF6 components",
        "# CALLIGRA_ANDROID_KF6_COMPONENTS",
    )

    replace_exact(
        p,
        '''find_package(Qt6 ${REQUIRED_QT_VERSION} REQUIRED
    COMPONENTS
    Core
    Gui
    Network
    PrintSupport
    Svg
    Test
    Widgets
    Xml
    Quick
    QuickControls2
)
''',
        '''# CALLIGRA_ANDROID_QT6_COMPONENTS
if(ANDROID)
    find_package(Qt6 ${REQUIRED_QT_VERSION} REQUIRED
        COMPONENTS
        Core
        Gui
        Network
        PrintSupport
        Svg
        Widgets
        Xml
    )
else()
    find_package(Qt6 ${REQUIRED_QT_VERSION} REQUIRED
        COMPONENTS
        Core
        Gui
        Network
        PrintSupport
        Svg
        Test
        Widgets
        Xml
        Quick
        QuickControls2
    )
endif()
''',
        "root Qt6 components",
        "# CALLIGRA_ANDROID_QT6_COMPONENTS",
    )

    replace_exact(
        p,
        '''find_package(OpenSSL)
set_package_properties(OpenSSL PROPERTIES
    TYPE REQUIRED
    PURPOSE "Encrypted communications"
)
''',
        '''# CALLIGRA_ANDROID_OPENSSL
if(ANDROID)
    find_package(OpenSSL REQUIRED)
else()
    find_package(OpenSSL)
endif()
set_package_properties(OpenSSL PROPERTIES
    TYPE REQUIRED
    PURPOSE "Encrypted communications"
)
''',
        "root OpenSSL required on Android",
        "# CALLIGRA_ANDROID_OPENSSL",
    )

    replace_exact(
        p,
        "set(HAVE_OPENGL ${Qt6OpenGL_FOUND})\n",
        '''# CALLIGRA_ANDROID_HAVE_OPENGL
if(ANDROID)
    set(HAVE_OPENGL FALSE)
else()
    set(HAVE_OPENGL ${Qt6OpenGL_FOUND})
endif()
''',
        "root disable legacy QGLWidget OpenGL path on Android",
        "# CALLIGRA_ANDROID_HAVE_OPENGL",
    )

    replace_exact(
        p,
        '''find_package(Perl REQUIRED)
find_package(ZLIB REQUIRED)

find_package(Qt6Keychain)
set_package_properties(Qt6Keychain PROPERTIES
    TYPE REQUIRED
    PURPOSE "Secure storage of account secrets"
)

add_definitions(-DBOOST_ALL_NO_LIB)
find_package(Boost REQUIRED) # for stage and sheets
if (NOT Boost_FOUND)
    message(FATAL_ERROR "Did not find Boost. Boost is required for the core libraries, stage, sheets.")
endif ()
''',
        '''# CALLIGRA_ANDROID_CORE_DEPS
if(ANDROID)
    find_package(Perl)
else()
    find_package(Perl REQUIRED)
endif()
find_package(ZLIB REQUIRED)

if(NOT ANDROID)
    find_package(Qt6Keychain)
    set_package_properties(Qt6Keychain PROPERTIES
        TYPE REQUIRED
        PURPOSE "Secure storage of account secrets"
    )
endif()

add_definitions(-DBOOST_ALL_NO_LIB)
find_package(Boost REQUIRED) # for stage and sheets
if(ANDROID AND Boost_FOUND AND NOT Boost_INCLUDE_DIR AND Boost_INCLUDE_DIRS)
    set(Boost_INCLUDE_DIR "${Boost_INCLUDE_DIRS}")
endif()
if (NOT Boost_FOUND)
    message(FATAL_ERROR "Did not find Boost. Boost is required for the core libraries, stage, sheets.")
endif ()
if(ANDROID AND NOT CALLIGRA_ANDROID_RNG2CPP_HOST)
    message(FATAL_ERROR "CALLIGRA_ANDROID_RNG2CPP_HOST must point to a host-built rng2cpp")
endif()
if(ANDROID AND NOT CALLIGRA_ANDROID_RECORDSXML2CPP_HOST)
    message(FATAL_ERROR "CALLIGRA_ANDROID_RECORDSXML2CPP_HOST must point to a host-built recordsxml2cpp")
endif()
''',
        "root Perl/Qt6Keychain/Boost deps",
        "# CALLIGRA_ANDROID_CORE_DEPS",
    )

    replace_exact(
        p,
        '''add_subdirectory(extras)
add_subdirectory(filters)
add_subdirectory(data)
add_subdirectory(launcher)
''',
        '''add_subdirectory(extras)
add_subdirectory(filters)
add_subdirectory(data)
if(NOT ANDROID)
    add_subdirectory(launcher)
endif()
''',
        "root skip launcher on Android",
        "if(NOT ANDROID)\n    add_subdirectory(launcher)",
    )

    replace_exact(
        p,
        '''ki18n_install(po)
if(KF6DocTools_FOUND)
    kdoctools_install(po)
endif()

file(GLOB_RECURSE ALL_CLANG_FORMAT_SOURCE_FILES *.cpp *.h)
kde_clang_format(${ALL_CLANG_FORMAT_SOURCE_FILES})

kde_configure_git_pre_commit_hook(CHECKS CLANG_FORMAT)
''',
        '''# CALLIGRA_ANDROID_SKIP_TOOLING
if(NOT ANDROID)
    ki18n_install(po)
    if(KF6DocTools_FOUND)
        kdoctools_install(po)
    endif()

    file(GLOB_RECURSE ALL_CLANG_FORMAT_SOURCE_FILES *.cpp *.h)
    kde_clang_format(${ALL_CLANG_FORMAT_SOURCE_FILES})

    kde_configure_git_pre_commit_hook(CHECKS CLANG_FORMAT)
endif()
''',
        "root skip translation/clang tooling",
        "# CALLIGRA_ANDROID_SKIP_TOOLING",
    )

    # CalligraProducts.cmake: register the Android productset.
    products = root / "CalligraProducts.cmake"
    ensure_marker_block(
        products,
        "# CALLIGRA_ANDROID_PRODUCTSET",
        '''# CALLIGRA_ANDROID_PRODUCTSET
calligra_define_productset(ANDROID_CALLIGRA "Calligra Suite for Android"
    OPTIONAL
        APP_WORDS
        APP_SHEETS
        APP_STAGE
        APP_KARBON
        PLUGIN_ARTISTICTEXTSHAPE
        PLUGIN_CHARTSHAPE
        PLUGIN_DEFAULTTOOLS
        PLUGIN_DOCKERS
        PLUGIN_FORMULASHAPE
        PLUGIN_KARBONPLUGINS
        PLUGIN_MUSICSHAPE
        PLUGIN_PATHSHAPES
        PLUGIN_PICTURESHAPE
        PLUGIN_PLUGINSHAPE
        PLUGIN_SHAPEFILTEREFFECTS
        PLUGIN_STENCILSDOCKER
        PLUGIN_TEXTEDITING
        PLUGIN_TEXTSHAPE
        PLUGIN_THREEDSHAPE
        PLUGIN_VARIABLES
        PLUGIN_VECTORSHAPE
        PLUGIN_VIDEOSHAPE
        FILTERS_SHEETS
        FILTERS_ODG
        FILTERS_STAGE
        FILTERS_WORDS
        FILTERS_KARBON
)
''',
        "Android productset definition",
    )

    # Calligra contains legacy <eigen3/Eigen/...> includes (e.g. Sheets
    # statistical module) that rely on /usr/include/eigen3 being a system
    # include directory on desktop Linux. Provide both the Eigen3 include dir
    # and its parent (so <Eigen/...> and <eigen3/Eigen/...> both resolve).
    replace_exact(
        p,
        '''macro_optional_find_package(Eigen3)
set_package_properties(Eigen3 PROPERTIES
    DESCRIPTION "C++ template library for linear algebra"
    URL "http://eigen.tuxfamily.org"
    PURPOSE "Required by Calligra Sheets"
    TYPE RECOMMENDED
    )
''',
        '''macro_optional_find_package(Eigen3)
set_package_properties(Eigen3 PROPERTIES
    DESCRIPTION "C++ template library for linear algebra"
    URL "http://eigen.tuxfamily.org"
    PURPOSE "Required by Calligra Sheets"
    TYPE RECOMMENDED
    )
# CALLIGRA_ANDROID_EIGEN_INCLUDE
if(ANDROID AND EIGEN3_INCLUDE_DIR)
    get_filename_component(_calligra_eigen_parent "${EIGEN3_INCLUDE_DIR}" DIRECTORY)
    include_directories(BEFORE "${_calligra_eigen_parent}" "${EIGEN3_INCLUDE_DIR}")
endif()
''',
        "root Eigen3 includes on Android",
        "# CALLIGRA_ANDROID_EIGEN_INCLUDE",
    )


def patch_subdir_cmake(root: Path) -> None:
    # devtools: skip building rng2cpp for Android (host binary is passed via CMake var).
    replace_exact(
        root / "devtools/CMakeLists.txt",
        '''if (SHOULD_BUILD_BUILDTOOL_RNG2CPP)
    add_subdirectory(rng2cpp)
endif ()
''',
        '''# CALLIGRA_ANDROID_HOST_RNG2CPP
if (SHOULD_BUILD_BUILDTOOL_RNG2CPP AND NOT ANDROID)
    add_subdirectory(rng2cpp)
endif ()
''',
        "devtools rng2cpp Android skip",
        "# CALLIGRA_ANDROID_HOST_RNG2CPP",
    )

    # libs/odf/writeodf: invoke host rng2cpp directly on Android.
    write_file = root / "libs/odf/writeodf/CMakeLists.txt"
    text = write_file.read_text(encoding="utf-8")
    if "# CALLIGRA_ANDROID_WRITEODF" not in text:
        old = '''set(RNGFILE ${CMAKE_SOURCE_DIR}/devtools/scripts/OpenDocument-v1.4-schema-calligra.rng)
set(RNGHEADERDIR ${CMAKE_BINARY_DIR}/libs/odf/writeodf)

add_custom_command(
    OUTPUT ${RNGHEADERDIR}/writeodf.h
    COMMAND rng2cpp
    ARGS ${RNGFILE} ${RNGHEADERDIR}
    DEPENDS rng2cpp ${RNGFILE}
    WORKING_DIRECTORY ${RNGHEADERDIR}
)
add_custom_target(writeodf.h-target DEPENDS writeodf.h)
'''
        new = '''# CALLIGRA_ANDROID_WRITEODF
set(RNGFILE ${CMAKE_SOURCE_DIR}/devtools/scripts/OpenDocument-v1.4-schema-calligra.rng)
set(RNGHEADERDIR ${CMAKE_BINARY_DIR}/libs/odf/writeodf)
file(MAKE_DIRECTORY ${RNGHEADERDIR})

if(ANDROID)
    add_custom_command(
        OUTPUT ${RNGHEADERDIR}/writeodf.h
        COMMAND ${CALLIGRA_ANDROID_RNG2CPP_HOST}
        ARGS ${RNGFILE} ${RNGHEADERDIR}
        DEPENDS ${CALLIGRA_ANDROID_RNG2CPP_HOST} ${RNGFILE}
        WORKING_DIRECTORY ${RNGHEADERDIR}
    )
else()
    add_custom_command(
        OUTPUT ${RNGHEADERDIR}/writeodf.h
        COMMAND rng2cpp
        ARGS ${RNGFILE} ${RNGHEADERDIR}
        DEPENDS rng2cpp ${RNGFILE}
        WORKING_DIRECTORY ${RNGHEADERDIR}
    )
endif()
add_custom_target(writeodf.h-target DEPENDS writeodf.h)
'''
        if old not in text:
            raise SystemExit("ERROR: writeodf CMake anchor not found")
        write_file.write_text(text.replace(old, new, 1), encoding="utf-8")
        msg("patched writeodf host rng2cpp")

    # filters/sheets/excel: run host recordsxml2cpp instead of cross-built tool.
    sidewinder_cmake = root / "filters/sheets/excel/sidewinder/CMakeLists.txt"
    stext = sidewinder_cmake.read_text(encoding="utf-8")
    if "# CALLIGRA_ANDROID_RECORDSXML2CPP" not in stext:
        old_side = '''add_executable(recordsxml2cpp recordsxml2cpp.cpp)
target_link_libraries(recordsxml2cpp Qt6::Core Qt6::Xml)

add_custom_command(
    OUTPUT records.cpp
    COMMAND recordsxml2cpp ${CMAKE_CURRENT_SOURCE_DIR}/records.xml
    DEPENDS ${CMAKE_CURRENT_SOURCE_DIR}/records.xml recordsxml2cpp
    WORKING_DIRECTORY ${CMAKE_CURRENT_BINARY_DIR}
    VERBATIM)
'''
        new_side = '''# CALLIGRA_ANDROID_RECORDSXML2CPP
if(ANDROID)
    add_custom_command(
        OUTPUT records.cpp
        COMMAND ${CALLIGRA_ANDROID_RECORDSXML2CPP_HOST} ${CMAKE_CURRENT_SOURCE_DIR}/records.xml
        DEPENDS ${CALLIGRA_ANDROID_RECORDSXML2CPP_HOST} ${CMAKE_CURRENT_SOURCE_DIR}/records.xml
        WORKING_DIRECTORY ${CMAKE_CURRENT_BINARY_DIR}
        VERBATIM)
else()
    add_executable(recordsxml2cpp recordsxml2cpp.cpp)
    target_link_libraries(recordsxml2cpp Qt6::Core Qt6::Xml)
    add_custom_command(
        OUTPUT records.cpp
        COMMAND recordsxml2cpp ${CMAKE_CURRENT_SOURCE_DIR}/records.xml
        DEPENDS ${CMAKE_CURRENT_SOURCE_DIR}/records.xml recordsxml2cpp
        WORKING_DIRECTORY ${CMAKE_CURRENT_BINARY_DIR}
        VERBATIM)
endif()
'''
        if old_side not in stext:
            raise SystemExit("ERROR: sidewinder recordsxml2cpp CMake anchor not found")
        stext = stext.replace(old_side, new_side, 1)
        old_exe = '''add_executable(sidewinder ${sidewinder_SRCS})

target_link_libraries(sidewinder mso calligrasheetscore Qt6::Core Qt6::Gui koodf)
'''
        new_exe = '''# CALLIGRA_ANDROID_SKIP_SIDEWINDER_EXE
if(NOT ANDROID)
    add_executable(sidewinder ${sidewinder_SRCS})
    target_link_libraries(sidewinder mso calligrasheetscore Qt6::Core Qt6::Gui koodf)
endif()
'''
        if old_exe not in stext:
            raise SystemExit("ERROR: sidewinder executable CMake anchor not found")
        stext = stext.replace(old_exe, new_exe, 1)
        sidewinder_cmake.write_text(stext, encoding="utf-8")
        msg("patched sidewinder host recordsxml2cpp + skip debug exe")

    for excel_sub in ("export", "import"):
        excel_cmake = root / f"filters/sheets/excel/{excel_sub}/CMakeLists.txt"
        etext = excel_cmake.read_text(encoding="utf-8")
        if "# CALLIGRA_ANDROID_RECORDSXML2CPP" in etext:
            continue
        old_cmd = '''add_custom_command(
    OUTPUT records.cpp
    COMMAND recordsxml2cpp ${CMAKE_CURRENT_SOURCE_DIR}/../sidewinder/records.xml
    DEPENDS ${CMAKE_CURRENT_SOURCE_DIR}/../sidewinder/records.xml recordsxml2cpp
    WORKING_DIRECTORY ${CMAKE_CURRENT_BINARY_DIR}
    VERBATIM)
'''
        new_cmd = '''# CALLIGRA_ANDROID_RECORDSXML2CPP
if(ANDROID)
    add_custom_command(
        OUTPUT records.cpp
        COMMAND ${CALLIGRA_ANDROID_RECORDSXML2CPP_HOST} ${CMAKE_CURRENT_SOURCE_DIR}/../sidewinder/records.xml
        DEPENDS ${CALLIGRA_ANDROID_RECORDSXML2CPP_HOST} ${CMAKE_CURRENT_SOURCE_DIR}/../sidewinder/records.xml
        WORKING_DIRECTORY ${CMAKE_CURRENT_BINARY_DIR}
        VERBATIM)
else()
    add_custom_command(
        OUTPUT records.cpp
        COMMAND recordsxml2cpp ${CMAKE_CURRENT_SOURCE_DIR}/../sidewinder/records.xml
        DEPENDS ${CMAKE_CURRENT_SOURCE_DIR}/../sidewinder/records.xml recordsxml2cpp
        WORKING_DIRECTORY ${CMAKE_CURRENT_BINARY_DIR}
        VERBATIM)
endif()
'''
        if old_cmd not in etext:
            raise SystemExit(f"ERROR: excel {excel_sub} recordsxml2cpp CMake anchor not found")
        excel_cmake.write_text(etext.replace(old_cmd, new_cmd, 1), encoding="utf-8")
        msg(f"patched excel/{excel_sub} host recordsxml2cpp")

    # Skip unused standalone ppttoodp debug executable on Android.
    ppt_cmake = root / "filters/stage/powerpoint/CMakeLists.txt"
    pt = ppt_cmake.read_text(encoding="utf-8")
    if "# CALLIGRA_ANDROID_SKIP_PPTTOODP_EXE" not in pt:
        old_ppt = '''add_executable(ppttoodp ppttoodpmain.cpp)
target_link_libraries(ppttoodp ppttoodplib)
'''
        new_ppt = '''# CALLIGRA_ANDROID_SKIP_PPTTOODP_EXE
if(NOT ANDROID)
    add_executable(ppttoodp ppttoodpmain.cpp)
    target_link_libraries(ppttoodp ppttoodplib)
endif()
'''
        if old_ppt not in pt:
            raise SystemExit("ERROR: ppttoodp CMake anchor not found")
        ppt_cmake.write_text(pt.replace(old_ppt, new_ppt, 1), encoding="utf-8")
        msg("patched skip unused ppttoodp executable")

    # Skip desktop application executables on Android (data/parts still built).
    replace_exact(
        root / "words/CMakeLists.txt",
        '''if (SHOULD_BUILD_APP_WORDS)
    add_subdirectory( app )
endif ()
''',
        '''# CALLIGRA_ANDROID_NO_DESKTOP_EXEC
if (SHOULD_BUILD_APP_WORDS AND NOT ANDROID)
    add_subdirectory( app )
endif ()
''',
        "words desktop app skip",
        "# CALLIGRA_ANDROID_NO_DESKTOP_EXEC",
    )
    replace_exact(
        root / "sheets/CMakeLists.txt",
        '''if (SHOULD_BUILD_APP_SHEETS)
add_subdirectory( app )
endif ()
''',
        '''# CALLIGRA_ANDROID_NO_DESKTOP_EXEC
if (SHOULD_BUILD_APP_SHEETS AND NOT ANDROID)
add_subdirectory( app )
endif ()
''',
        "sheets desktop app skip",
        "# CALLIGRA_ANDROID_NO_DESKTOP_EXEC",
    )
    replace_exact(
        root / "stage/CMakeLists.txt",
        '''if (SHOULD_BUILD_APP_STAGE)
    add_subdirectory( app )
endif ()
''',
        '''# CALLIGRA_ANDROID_NO_DESKTOP_EXEC
if (SHOULD_BUILD_APP_STAGE AND NOT ANDROID)
    add_subdirectory( app )
endif ()
''',
        "stage desktop app skip",
        "# CALLIGRA_ANDROID_NO_DESKTOP_EXEC",
    )

    # Karbon: keep all part/plugin/data/icon installs, drop desktop executable.
    karbon_cmake = root / "karbon/CMakeLists.txt"
    ktext = karbon_cmake.read_text(encoding="utf-8")
    if "# CALLIGRA_ANDROID_KARBON_APP" not in ktext:
        old_tail = '''set(karbon_KDEINIT_SRCS main.cpp )

file(GLOB karbon_icons "${CMAKE_CURRENT_SOURCE_DIR}/pics/action/*-actions-*.png")
ecm_install_icons(ICONS ${karbon_icons} DESTINATION ${KDE_INSTALL_DATADIR}/karbon/icons)

file(GLOB karbon_app_icons "${CMAKE_CURRENT_SOURCE_DIR}/pics/app/*-apps-calligrakarbon.png")
ecm_add_app_icon(kdeinit_app_ICONS_SRCS ICONS ${karbon_app_icons})
if(WIN32)
    set(_resourcefile "${CMAKE_CURRENT_BINARY_DIR}/kdeinit_app_ICONS_SRCS.rc")
endif()
ecm_install_icons(ICONS
    ${karbon_app_icons}
    "${CMAKE_CURRENT_SOURCE_DIR}/pics/app/sc-apps-calligrakarbon.svgz"
    DESTINATION ${KDE_INSTALL_ICONDIR}
)

add_executable( karbon ${karbon_KDEINIT_SRCS})

if (APPLE)
   set_target_properties(karbon PROPERTIES MACOSX_BUNDLE_INFO_PLIST ${CMAKE_CURRENT_SOURCE_DIR}/Info.plist.template)
   set_target_properties(karbon PROPERTIES MACOSX_BUNDLE_GUI_IDENTIFIER "org.calligra.karbon")
   set_target_properties(karbon PROPERTIES MACOSX_BUNDLE_BUNDLE_NAME "Karbon")
   install( FILES ${CMAKE_CURRENT_BINARY_DIR}/karbon_KDEINIT_SRCS.icns DESTINATION ${KDE_INSTALL_BUNDLEDIR}/karbon.app/Contents/Resources)
endif()

target_link_libraries(karbon karbonui)

install(TARGETS karbon  ${KDE_INSTALL_TARGETS_DEFAULT_ARGS})
'''
        new_tail = '''# CALLIGRA_ANDROID_KARBON_APP
file(GLOB karbon_icons "${CMAKE_CURRENT_SOURCE_DIR}/pics/action/*-actions-*.png")
ecm_install_icons(ICONS ${karbon_icons} DESTINATION ${KDE_INSTALL_DATADIR}/karbon/icons)

file(GLOB karbon_app_icons "${CMAKE_CURRENT_SOURCE_DIR}/pics/app/*-apps-calligrakarbon.png")
ecm_install_icons(ICONS
    ${karbon_app_icons}
    "${CMAKE_CURRENT_SOURCE_DIR}/pics/app/sc-apps-calligrakarbon.svgz"
    DESTINATION ${KDE_INSTALL_ICONDIR}
)

if(NOT ANDROID)
    set(karbon_KDEINIT_SRCS main.cpp )
    ecm_add_app_icon(kdeinit_app_ICONS_SRCS ICONS ${karbon_app_icons})
    if(WIN32)
        set(_resourcefile "${CMAKE_CURRENT_BINARY_DIR}/kdeinit_app_ICONS_SRCS.rc")
    endif()
    add_executable( karbon ${karbon_KDEINIT_SRCS})
    if (APPLE)
       set_target_properties(karbon PROPERTIES MACOSX_BUNDLE_INFO_PLIST ${CMAKE_CURRENT_SOURCE_DIR}/Info.plist.template)
       set_target_properties(karbon PROPERTIES MACOSX_BUNDLE_GUI_IDENTIFIER "org.calligra.karbon")
       set_target_properties(karbon PROPERTIES MACOSX_BUNDLE_BUNDLE_NAME "Karbon")
       install( FILES ${CMAKE_CURRENT_BINARY_DIR}/karbon_KDEINIT_SRCS.icns DESTINATION ${KDE_INSTALL_BUNDLEDIR}/karbon.app/Contents/Resources)
    endif()
    target_link_libraries(karbon karbonui)
    install(TARGETS karbon  ${KDE_INSTALL_TARGETS_DEFAULT_ARGS})
endif()
'''
        if old_tail not in ktext:
            raise SystemExit("ERROR: karbon CMake app tail anchor not found")
        karbon_cmake.write_text(ktext.replace(old_tail, new_tail, 1), encoding="utf-8")
        msg("patched karbon desktop app skip")

    # filters/words: cross-compile safe iconv try_run + guard wv2.
    fw = root / "filters/words/CMakeLists.txt"
    replace_exact(
        fw,
        '''try_run( MODERN_ICONV_RUN MODERN_ICONV_COMPILE
         ${CMAKE_CURRENT_BINARY_DIR}/CMakeTmp
         ${CMAKE_SOURCE_DIR}/cmake/TestModernIconv.c
         CMAKE_FLAGS "-DLINK_LIBRARIES:STRING=${ICONV_LIBRARIES}"
                     "-DINCLUDE_DIRECTORIES:STRING=${ICONV_INCLUDE_DIR}"
         COMPILE_DEFINITIONS ${ICONV_COMPILE_DEFINITIONS} )
''',
        '''# CALLIGRA_ANDROID_ICONV_TRYRUN
if(ANDROID)
    if(ICONV_FOUND)
        set(MODERN_ICONV_RUN 1)
        set(MODERN_ICONV_COMPILE TRUE)
    else()
        set(MODERN_ICONV_RUN 0)
        set(MODERN_ICONV_COMPILE FALSE)
    endif()
else()
    try_run( MODERN_ICONV_RUN MODERN_ICONV_COMPILE
             ${CMAKE_CURRENT_BINARY_DIR}/CMakeTmp
             ${CMAKE_SOURCE_DIR}/cmake/TestModernIconv.c
             CMAKE_FLAGS "-DLINK_LIBRARIES:STRING=${ICONV_LIBRARIES}"
                         "-DINCLUDE_DIRECTORIES:STRING=${ICONV_INCLUDE_DIR}"
             COMPILE_DEFINITIONS ${ICONV_COMPILE_DEFINITIONS} )
endif()
''',
        "filters/words iconv try_run",
        "# CALLIGRA_ANDROID_ICONV_TRYRUN",
    )
    replace_exact(
        fw,
        "macro_optional_find_package(Iconv)\n",
        """# CALLIGRA_ANDROID_ICONV_ALIAS
macro_optional_find_package(Iconv)
if(ANDROID AND Iconv_FOUND)
    set(ICONV_FOUND TRUE)
    set(ICONV_INCLUDE_DIR "${Iconv_INCLUDE_DIRS}")
    set(ICONV_LIBRARIES "${Iconv_LIBRARIES}")
endif()
""",
        "filters/words iconv alias",
        "# CALLIGRA_ANDROID_ICONV_ALIAS",
    )
    replace_exact(
        fw,
        '''if(SHOULD_BUILD_FILTER_DOC_TO_ODT)
\tif(NOT WIN32 AND NOT BSD) # FIXME
     add_subdirectory(msword-odf)
  endif()
endif()
''',
        '''if(SHOULD_BUILD_FILTER_DOC_TO_ODT)
    # CALLIGRA_ANDROID_DOC_FILTER_ICONV
    if(NOT WIN32 AND NOT BSD AND (NOT ANDROID OR (ICONV_FOUND AND TARGET Iconv::Iconv)))
        add_subdirectory(msword-odf)
    endif()
endif()
''',
        "filters/words msword-odf iconv guard",
        "# CALLIGRA_ANDROID_DOC_FILTER_ICONV",
    )
    replace_exact(
        root / "filters/words/msword-odf/wv2/src/CMakeLists.txt",
        "target_link_libraries( kowv2 mso ZLIB::ZLIB Iconv::Iconv)\n",
        '''# CALLIGRA_ANDROID_WV2_ICONV
if(TARGET Iconv::Iconv)
    target_link_libraries( kowv2 mso ZLIB::ZLIB Iconv::Iconv)
else()
    target_link_libraries( kowv2 mso ZLIB::ZLIB)
endif()
''',
        "wv2 conditional Iconv link",
        "# CALLIGRA_ANDROID_WV2_ICONV",
    )

    # filters/sheets/latex: upstream unconditionally compiles a
    # QDBusAbstractAdaptor even on Android (where Qt6DBus is unavailable).
    # Skip the adaptor and its DBus registration on Android; LaTeX export
    # itself remains functional.
    latex_cm = root / "filters/sheets/latex/export/CMakeLists.txt"
    replace_exact(
        latex_cm,
        "   latexexportAdaptor.cc\x20\n",
        "# CALLIGRA_ANDROID_LATEX_REMOVED_ADAPTOR\n",
        "filters/sheets/latex/export drop adaptor source on Android",
        "CALLIGRA_ANDROID_LATEX_REMOVED_ADAPTOR",
    )
    replace_exact(
        latex_cm,
        "ki18n_wrap_ui(kspread2tex_PART_SRCS latexexportwidget.ui )\n",
        '''ki18n_wrap_ui(kspread2tex_PART_SRCS latexexportwidget.ui )

# CALLIGRA_ANDROID_LATEX_NO_DBUS_CMAKE
if(NOT ANDROID)
   list(APPEND kspread2tex_PART_SRCS latexexportAdaptor.cc)
endif()
''',
        "filters/sheets/latex/export skip QDBusAbstractAdaptor on Android",
        "CALLIGRA_ANDROID_LATEX_NO_DBUS_CMAKE",
    )
    latex_dlg = root / "filters/sheets/latex/export/latexexportdialog.cc"
    replace_exact(
        latex_dlg,
        '''#include <QDir>
#include <QApplication>
#include <QDBusConnection>
''',
        '''#include <QDir>
#include <QApplication>
#ifndef Q_OS_ANDROID
#include <QDBusConnection>
#endif
''',
        "latexexportdialog.cc guard QDBusConnection include",
        "#ifndef Q_OS_ANDROID\n#include <QDBusConnection>",
    )
    replace_exact(
        latex_dlg,
        '''#include "LatexDebug.h"
#include "latexexportAdaptor.h"
''',
        '''#include "LatexDebug.h"
// CALLIGRA_ANDROID_LATEX_NO_DBUS_INCLUDE
#ifndef Q_OS_ANDROID
#include "latexexportAdaptor.h"
#endif
''',
        "latexexportdialog.cc guard latexexportAdaptor include",
        "CALLIGRA_ANDROID_LATEX_NO_DBUS_INCLUDE",
    )
    replace_exact(
        latex_dlg,
        '''    new LatexExportAdaptor(this);
    QDBusConnection::sessionBus().registerObject("/filter/latex", this);
''',
        '''    // CALLIGRA_ANDROID_LATEX_NO_DBUS_CALL
#ifndef Q_OS_ANDROID
    new LatexExportAdaptor(this);
    QDBusConnection::sessionBus().registerObject("/filter/latex", this);
#endif
''',
        "latexexportdialog.cc guard LatexExportAdaptor registration",
        "CALLIGRA_ANDROID_LATEX_NO_DBUS_CALL",
    )


def patch_libs_main(root: Path) -> None:
    # CMake: remove KCrash link on Android; add hooks + rc qrc.
    cm = root / "libs/main/CMakeLists.txt"
    replace_exact(
        cm,
        '''        KF6::IconThemes
        KF6::IconWidgets
        KF6::Crash
)
''',
        '''        KF6::IconThemes
        KF6::IconWidgets
)
# CALLIGRA_ANDROID_NO_KCRASH
if(NOT ANDROID)
    target_link_libraries(komain PRIVATE KF6::Crash)
endif()
''',
        "komain KCrash link",
        "# CALLIGRA_ANDROID_NO_KCRASH",
    )
    replace_exact(
        cm,
        '''qt_wrap_cpp(komain_HEADERS_MOC KoDocumentSectionPropertyAction_p.h)

add_library(komain SHARED ${komain_HEADERS_MOC}  ${komain_LIB_SRCS})
''',
        '''qt_wrap_cpp(komain_HEADERS_MOC KoDocumentSectionPropertyAction_p.h)

# CALLIGRA_ANDROID_HOOKS
if(ANDROID)
    list(APPEND komain_LIB_SRCS KoAndroidHooks.cpp)
    list(APPEND komain_LIB_SRCS calligra_android_rc.qrc)
endif()

add_library(komain SHARED ${komain_HEADERS_MOC}  ${komain_LIB_SRCS})
''',
        "komain Android hooks + qrc",
        "# CALLIGRA_ANDROID_HOOKS",
    )

    # Android hooks implementation.
    hooks_h = '''/* SPDX-License-Identifier: LGPL-2.0-or-later */
#ifndef KO_ANDROID_HOOKS_H
#define KO_ANDROID_HOOKS_H

#include "komain_export.h"

class QMainWindow;

namespace KoAndroidHooks {
using MainWindowHook = void (*)(QMainWindow *);
KOMAIN_EXPORT void setMainWindowHook(MainWindowHook hook);
KOMAIN_EXPORT void notifyMainWindowShown(QMainWindow *window);
}

#endif
'''
    hooks_cpp = '''/* SPDX-License-Identifier: LGPL-2.0-or-later */
#include "KoAndroidHooks.h"

#include <QMainWindow>

namespace {
KoAndroidHooks::MainWindowHook s_mainWindowHook = nullptr;
}

namespace KoAndroidHooks {

void setMainWindowHook(MainWindowHook hook)
{
    s_mainWindowHook = hook;
}

void notifyMainWindowShown(QMainWindow *window)
{
    if (window && s_mainWindowHook) {
        s_mainWindowHook(window);
    }
}

}
'''
    write_if_changed(root / "libs/main/KoAndroidHooks.h", hooks_h)
    write_if_changed(root / "libs/main/KoAndroidHooks.cpp", hooks_cpp)
    msg("wrote KoAndroidHooks.h/.cpp")

    # XMLGUI .rc resources embedded for KXMLGUIClient on Android.
    qrc = '''<!DOCTYPE RCC>
<RCC version="1.0">
    <qresource prefix="/kxmlgui5/calligrawords">
        <file alias="calligrawords.rc">../../words/part/calligrawords.rc</file>
        <file alias="calligrawords_readonly.rc">../../words/part/calligrawords_readonly.rc</file>
    </qresource>
    <qresource prefix="/kxmlgui5/calligrasheets">
        <file alias="calligrasheets.rc">../../sheets/part/calligrasheets.rc</file>
        <file alias="calligrasheets_readonly.rc">../../sheets/part/calligrasheets_readonly.rc</file>
    </qresource>
    <qresource prefix="/kxmlgui5/calligrastage">
        <file alias="calligrastage.rc">../../stage/part/calligrastage.rc</file>
        <file alias="calligrastage_readonly.rc">../../stage/part/calligrastage_readonly.rc</file>
    </qresource>
    <qresource prefix="/kxmlgui5/karbon">
        <file alias="karbon.rc">../../karbon/data/karbon.rc</file>
        <file alias="karbon_readonly.rc">../../karbon/data/karbon_readonly.rc</file>
    </qresource>
    <qresource prefix="/calligra">
        <file alias="calligra_shell.rc">calligra_shell.rc</file>
    </qresource>
</RCC>
'''
    write_if_changed(root / "libs/main/calligra_android_rc.qrc", qrc)
    msg("wrote calligra_android_rc.qrc")

    # KoApplication.h: declare openDocumentUrl.
    replace_exact(
        root / "libs/main/KoApplication.h",
        '''class QWidget;

#include <KoFilterManager.h>
''',
        '''class QWidget;
class QUrl;

#include <KoFilterManager.h>
''',
        "KoApplication.h forward declare QUrl",
        "class QUrl;",
    )
    replace_exact(
        root / "libs/main/KoApplication.h",
        "    QList<KoPart *> partList() const;\n",
        '''    QList<KoPart *> partList() const;

    // CALLIGRA_ANDROID_OPEN_URL
    bool openDocumentUrl(const QUrl &url);
''',
        "KoApplication.h openDocumentUrl decl",
        "CALLIGRA_ANDROID_OPEN_URL",
    )

    # KoApplication.cpp: KCrash, command line, openDocumentUrl.
    replace_exact(
        root / "libs/main/KoApplication.cpp",
        '''#include <KCrash>
''',
        '''#ifndef Q_OS_ANDROID
#include <KCrash>
#endif
''',
        "KoApplication.cpp KCrash include",
        "#ifndef Q_OS_ANDROID\n#include <KCrash>",
    )
    replace_exact(
        root / "libs/main/KoApplication.cpp",
        "    KCrash::initialize();\n",
        '''#ifndef Q_OS_ANDROID
    KCrash::initialize();
#endif
''',
        "KoApplication.cpp KCrash initialize",
        "#ifndef Q_OS_ANDROID\n    KCrash::initialize();",
    )
    replace_exact(
        root / "libs/main/KoApplication.cpp",
        '''    parser.process(*this);

    aboutData.processCommandLine(&parser);
''',
        '''    // CALLIGRA_ANDROID_NO_CMDLINE
#ifndef Q_OS_ANDROID
    parser.process(*this);

    aboutData.processCommandLine(&parser);
#endif
''',
        "KoApplication.cpp skip parser.process on Android",
        "// CALLIGRA_ANDROID_NO_CMDLINE",
    )
    replace_exact(
        root / "libs/main/KoApplication.cpp",
        '''KoApplication::~KoApplication()
{
    delete d;
}
''',
        '''bool KoApplication::openDocumentUrl(const QUrl &url)
{
    if (!url.isValid() || url.isEmpty()) {
        return false;
    }
    KoMainWindow *target = nullptr;
    const auto topWidgets = QApplication::topLevelWidgets();
    for (QWidget *w : topWidgets) {
        if (auto *mw = qobject_cast<KoMainWindow *>(w)) {
            target = mw;
            break;
        }
    }
    if (target) {
        return target->openDocument(url);
    }
    if (!d->partList.isEmpty() && d->partList.first()) {
        KoPart *part = d->partList.first();
        KoMainWindow *mw = part->createMainWindow();
        if (!mw) {
            return false;
        }
        mw->show();
        part->addMainWindow(mw);
        return mw->openDocument(url);
    }
    return false;
}

KoApplication::~KoApplication()
{
    delete d;
}
''',
        "KoApplication.cpp openDocumentUrl implementation",
        "KoApplication::openDocumentUrl(const QUrl &url)",
    )

    # KoMainWindow.h: showEvent override.
    replace_exact(
        root / "libs/main/KoMainWindow.h",
        '''class KoDockerManager;
class QUrl;
''',
        '''class KoDockerManager;
class QUrl;
class QShowEvent;
''',
        "KoMainWindow.h declare QShowEvent",
        "class QShowEvent;",
    )
    replace_exact(
        root / "libs/main/KoMainWindow.h",
        "    void setReadWrite(bool readwrite);\n",
        '''    void setReadWrite(bool readwrite);

    // CALLIGRA_ANDROID_SHOW_EVENT
    void showEvent(QShowEvent *event) override;
''',
        "KoMainWindow.h showEvent decl",
        "CALLIGRA_ANDROID_SHOW_EVENT",
    )

    # KoMainWindow.cpp: includes, local open checks, hooks, ui_standards fallback.
    replace_exact(
        root / "libs/main/KoMainWindow.cpp",
        '''#include "KoApplication.h"
#include "KoComponentData.h"
''',
        '''#include "KoApplication.h"
#include "KoAndroidHooks.h"
#include "KoComponentData.h"
''',
        "KoMainWindow.cpp hooks include",
        '#include "KoAndroidHooks.h"',
    )
    replace_exact(
        root / "libs/main/KoMainWindow.cpp",
        '''#include <QFontDatabase>
#include <QLabel>
''',
        '''#include <QFileInfo>
#include <QFontDatabase>
#include <QLabel>
#include <QShowEvent>
''',
        "KoMainWindow.cpp QFileInfo/QShowEvent includes",
        "#include <QShowEvent>",
    )
    replace_exact(
        root / "libs/main/KoMainWindow.cpp",
        '''bool KoMainWindow::openDocument(const QUrl &url)
{
    if (!KIO::NetAccess::exists(url, KIO::NetAccess::SourceSide, nullptr)) {
        KMessageBox::error(nullptr, i18n("The file %1 does not exist.", url.url()));
        d->recent->removeUrl(url); // remove the file from the recent-opened-file-list
        saveRecentFiles();
        return false;
    }
    return openDocumentInternal(url);
}
''',
        '''bool KoMainWindow::openDocument(const QUrl &url)
{
    // CALLIGRA_ANDROID_OPEN_EXISTS_1
#ifdef Q_OS_ANDROID
    const bool exists = url.isLocalFile() ? QFileInfo::exists(url.toLocalFile())
                                          : KIO::NetAccess::exists(url, KIO::NetAccess::SourceSide, nullptr);
#else
    const bool exists = KIO::NetAccess::exists(url, KIO::NetAccess::SourceSide, nullptr);
#endif
    if (!exists) {
        KMessageBox::error(nullptr, i18n("The file %1 does not exist.", url.url()));
        d->recent->removeUrl(url); // remove the file from the recent-opened-file-list
        saveRecentFiles();
        return false;
    }
    return openDocumentInternal(url);
}
''',
        "KoMainWindow.cpp openDocument local exists",
        "CALLIGRA_ANDROID_OPEN_EXISTS_1",
    )
    replace_exact(
        root / "libs/main/KoMainWindow.cpp",
        '''    KoDocument *newdoc = newPart->document();
    if (!KIO::NetAccess::exists(url, KIO::NetAccess::SourceSide, nullptr)) {
''',
        '''    KoDocument *newdoc = newPart->document();
    // CALLIGRA_ANDROID_OPEN_EXISTS_2
#ifdef Q_OS_ANDROID
    const bool exists = url.isLocalFile() ? QFileInfo::exists(url.toLocalFile())
                                          : KIO::NetAccess::exists(url, KIO::NetAccess::SourceSide, nullptr);
    if (!exists) {
#else
    if (!KIO::NetAccess::exists(url, KIO::NetAccess::SourceSide, nullptr)) {
#endif
''',
        "KoMainWindow.cpp openDocument(KoPart*) local exists",
        "CALLIGRA_ANDROID_OPEN_EXISTS_2",
    )
    replace_exact(
        root / "libs/main/KoMainWindow.cpp",
        '''    KFileItem file(url, newdoc->mimeType(), KFileItem::Unknown);
    if (!file.isWritable()) {
        setReadWrite(false);
    }
''',
        '''    // CALLIGRA_ANDROID_FILEITEM_WRITABLE
#ifdef Q_OS_ANDROID
    if (url.isLocalFile()) {
        if (!QFileInfo(url.toLocalFile()).isWritable()) {
            setReadWrite(false);
        }
    }
#else
    KFileItem file(url, newdoc->mimeType(), KFileItem::Unknown);
    if (!file.isWritable()) {
        setReadWrite(false);
    }
#endif
''',
        "KoMainWindow.cpp KFileItem writable",
        "CALLIGRA_ANDROID_FILEITEM_WRITABLE",
    )
    replace_exact(
        root / "libs/main/KoMainWindow.cpp",
        '''    QString f = xmlFile();
    setXMLFile(QStandardPaths::locate(QStandardPaths::ConfigLocation, QStringLiteral("ui/ui_standards.rc")));
''',
        '''    QString f = xmlFile();
    // CALLIGRA_ANDROID_STANDARDS_RC
#ifdef Q_OS_ANDROID
    QString standardsFile = QStandardPaths::locate(QStandardPaths::ConfigLocation, QStringLiteral("ui/ui_standards.rc"));
    if (standardsFile.isEmpty()) {
        standardsFile = QStringLiteral(":/kxmlgui5/ui_standards.rc");
    }
    setXMLFile(standardsFile);
#else
    setXMLFile(QStandardPaths::locate(QStandardPaths::ConfigLocation, QStringLiteral("ui/ui_standards.rc")));
#endif
''',
        "KoMainWindow.cpp ui_standards fallback",
        "CALLIGRA_ANDROID_STANDARDS_RC",
    )
    replace_exact(
        root / "libs/main/KoMainWindow.cpp",
        '''    guiFactory()->addClient(this);
}
''',
        '''    guiFactory()->addClient(this);
#ifdef Q_OS_ANDROID
    KoAndroidHooks::notifyMainWindowShown(this);
#endif
}
''',
        "KoMainWindow.cpp notify after createMainwindowGUI",
        "guiFactory()->addClient(this);\n#ifdef Q_OS_ANDROID",
    )
    replace_exact(
        root / "libs/main/KoMainWindow.cpp",
        '''    if (d->activeView) {
        d->activeView->guiActivateEvent(true);
    }
}
''',
        '''    if (d->activeView) {
        d->activeView->guiActivateEvent(true);
    }
#ifdef Q_OS_ANDROID
    KoAndroidHooks::notifyMainWindowShown(this);
#endif
}

void KoMainWindow::showEvent(QShowEvent *event)
{
    KXmlGuiWindow::showEvent(event);
#ifdef Q_OS_ANDROID
    KoAndroidHooks::notifyMainWindowShown(this);
#endif
}
''',
        "KoMainWindow.cpp showEvent + notify",
        "void KoMainWindow::showEvent(QShowEvent *event)",
    )

    # KoPart.cpp: keep main toolbar visible on Android startup pane.
    replace_exact(
        root / "libs/main/KoPart.cpp",
        '''    mainWindow->factory()->container("mainToolBar", mainWindow)->hide();
''',
        '''    // CALLIGRA_ANDROID_KEEP_TOOLBAR
#ifndef Q_OS_ANDROID
    mainWindow->factory()->container("mainToolBar", mainWindow)->hide();
#endif
''',
        "KoPart.cpp keep toolbar visible on Android",
        "CALLIGRA_ANDROID_KEEP_TOOLBAR",
    )

    # KoDocument.cpp: guard KDirNotify (DBus/desktop only) on Android.
    replace_exact(
        root / "libs/main/KoDocument.cpp",
        '''#ifndef Q_OS_WIN
#include <kdirnotify.h>
#endif
''',
        '''#if !defined(Q_OS_WIN) && !defined(Q_OS_ANDROID)
#include <kdirnotify.h>
#endif
''',
        "KoDocument.cpp KDirNotify include guard",
        "#if !defined(Q_OS_WIN) && !defined(Q_OS_ANDROID)\n#include <kdirnotify.h>",
    )
    replace_exact(
        root / "libs/main/KoDocument.cpp",
        '''#ifndef Q_OS_WIN
            ::org::kde::KDirNotify::emitFilesAdded(QUrl::fromLocalFile(m_url.adjusted(QUrl::RemoveFilename | QUrl::StripTrailingSlash).path()));
#endif
''',
        '''#if !defined(Q_OS_WIN) && !defined(Q_OS_ANDROID)
            ::org::kde::KDirNotify::emitFilesAdded(QUrl::fromLocalFile(m_url.adjusted(QUrl::RemoveFilename | QUrl::StripTrailingSlash).path()));
#endif
''',
        "KoDocument.cpp KDirNotify call guard",
        "#if !defined(Q_OS_WIN) && !defined(Q_OS_ANDROID)\n            ::org::kde::KDirNotify",
    )

    # KoEncryptedStore.cpp: Qt6Keychain unavailable on Android.
    replace_exact(
        root / "libs/main/KoDocument.cpp",
        """    QString typeName = mimeType();

    if (typeName.isEmpty()) {
        typeName = QMimeDatabase().mimeTypeForUrl(u).name();
    }

    // for images, always check content.
""",
        """    QString typeName = mimeType();

    if (typeName.isEmpty()) {
        typeName = QMimeDatabase().mimeTypeForUrl(u).name();
    }

#ifdef Q_OS_ANDROID
    // CALLIGRA_ANDROID_MIME_FALLBACK
    if (typeName.isEmpty() || typeName == QLatin1String("application/octet-stream")) {
        struct AndroidExtMime { const char *ext; const char *mime; };
        static const AndroidExtMime kAndroidExtMimes[] = {
            {".odt", "application/vnd.oasis.opendocument.text"},
            {".ott", "application/vnd.oasis.opendocument.text-template"},
            {".docx", "application/vnd.openxmlformats-officedocument.wordprocessingml.document"},
            {".doc", "application/msword"},
            {".rtf", "application/rtf"},
            {".txt", "text/plain"},
            {".ods", "application/vnd.oasis.opendocument.spreadsheet"},
            {".ots", "application/vnd.oasis.opendocument.spreadsheet-template"},
            {".xlsx", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"},
            {".xls", "application/vnd.ms-excel"},
            {".csv", "text/csv"},
            {".odp", "application/vnd.oasis.opendocument.presentation"},
            {".otp", "application/vnd.oasis.opendocument.presentation-template"},
            {".pptx", "application/vnd.openxmlformats-officedocument.presentationml.presentation"},
            {".ppt", "application/vnd.ms-powerpoint"},
            {".odg", "application/vnd.oasis.opendocument.graphics"},
            {".otg", "application/vnd.oasis.opendocument.graphics-template"},
            {".svg", "image/svg+xml"},
            {".svgz", "image/svg+xml-compressed"},
            {".karbon", "application/x-karbon"},
            {".kpr", "application/x-kpresenter"},
            {".ksp", "application/x-kspread"},
            {".kwd", "application/x-kword"},
            {".html", "text/html"},
            {".htm", "text/html"},
        };
        const QString fnLower = u.fileName().toLower();
        for (const AndroidExtMime &entry : kAndroidExtMimes) {
            if (fnLower.endsWith(QLatin1String(entry.ext))) {
                typeName = QString::fromLatin1(entry.mime);
                break;
            }
        }
    }
#endif

    // for images, always check content.
""",
        "KoDocument.cpp Android MIME extension fallback",
        "CALLIGRA_ANDROID_MIME_FALLBACK",
    )

    replace_exact(
        root / "libs/store/KoEncryptedStore.cpp",
        "#include <qt6keychain/keychain.h>\n",
        '''#ifndef Q_OS_ANDROID
#include <qt6keychain/keychain.h>
#endif
''',
        "KoEncryptedStore.cpp keychain include guard",
        "#ifndef Q_OS_ANDROID\n#include <qt6keychain/keychain.h>",
    )
    replace_exact(
        root / "libs/store/KoEncryptedStore.cpp",
        "using namespace QKeychain;\n",
        '''#ifndef Q_OS_ANDROID
using namespace QKeychain;
#endif
''',
        "KoEncryptedStore.cpp QKeychain namespace guard",
        "#ifndef Q_OS_ANDROID\nusing namespace QKeychain;",
    )
    # Guard KWallet/Qt6Keychain password job bodies on Android.
    enc_path = root / "libs/store/KoEncryptedStore.cpp"
    enc_text = enc_path.read_text(encoding="utf-8")
    if "CALLIGRA_ANDROID_KEYCHAIN_JOBS" not in enc_text:
        for fname in ("findPasswordInKWallet", "savePasswordInKWallet"):
            pat = re.compile(
                r"(void KoEncryptedStore::" + fname + r"\(\)\s*\n\{\n)(.*?)(\n\}\n)",
                re.S,
            )
            m = pat.search(enc_text)
            if not m:
                raise SystemExit(f"ERROR: KoEncryptedStore::{fname} anchor not found")
            body = m.group(2)
            replacement = (
                m.group(1)
                + "#ifndef Q_OS_ANDROID\n"
                + "    // CALLIGRA_ANDROID_KEYCHAIN_JOBS\n"
                + body
                + "\n#else\n    return;\n#endif"
                + m.group(3)
            )
            enc_text = enc_text[:m.start()] + replacement + enc_text[m.end():]
        enc_path.write_text(enc_text, encoding="utf-8")
        msg("guarded KoEncryptedStore KWallet jobs on Android")

    # KoFileDialog.cpp: default /storage/emulated/0 + All files (*) label.
    replace_exact(
        root / "libs/widgetutils/KoFileDialog.cpp",
        '''KoFileDialog::KoFileDialog(QWidget *parent, KoFileDialog::DialogType type, const QString &dialogName)
    : d(new Private(parent, type, QLatin1String(""), getUsedDir(dialogName), dialogName))
{
}
''',
        '''KoFileDialog::KoFileDialog(QWidget *parent, KoFileDialog::DialogType type, const QString &dialogName)
#ifdef Q_OS_ANDROID
    : d(new Private(parent, type, QLatin1String(""), QStringLiteral("/storage/emulated/0"), dialogName))
#else
    : d(new Private(parent, type, QLatin1String(""), getUsedDir(dialogName), dialogName))
#endif
{
}
''',
        "KoFileDialog.cpp Android default dir",
        "CALLIGRA_ANDROID_FILEDIALOG_CONSTRUCTOR",
    )
    replace_exact(
        root / "libs/widgetutils/KoFileDialog.cpp",
        '''KoFileDialog::KoFileDialog(QWidget *parent, KoFileDialog::DialogType type, const QString &dialogName)
#ifdef Q_OS_ANDROID
''',
        '''// CALLIGRA_ANDROID_FILEDIALOG_CONSTRUCTOR
KoFileDialog::KoFileDialog(QWidget *parent, KoFileDialog::DialogType type, const QString &dialogName)
#ifdef Q_OS_ANDROID
''',
        "KoFileDialog.cpp constructor marker",
        "// CALLIGRA_ANDROID_FILEDIALOG_CONSTRUCTOR\nKoFileDialog::KoFileDialog",
    )
    replace_exact(
        root / "libs/widgetutils/KoFileDialog.cpp",
        """const QStringList KoFileDialog::getFilterStringListFromMime(const QStringList &mimeList, bool withAllSupportedEntry)
{
    QStringList mimeSeen;
""",
        """const QStringList KoFileDialog::getFilterStringListFromMime(const QStringList &mimeList, bool withAllSupportedEntry)
{
    QStringList mimeSeen;
#ifdef Q_OS_ANDROID
    // CALLIGRA_ANDROID_MIME_FILTER_FALLBACK
    struct AndroidMimeFilter { const char *mime; const char *label; const char *glob; };
    static const AndroidMimeFilter kAndroidMimeFilters[] = {
        {"application/vnd.oasis.opendocument.text", "ODF Text Document", "*.odt"},
        {"application/vnd.oasis.opendocument.text-template", "ODF Text Template", "*.ott"},
        {"application/vnd.oasis.opendocument.text-master", "ODF Master Document", "*.odm"},
        {"application/vnd.openxmlformats-officedocument.wordprocessingml.document", "Word 2007+ Document", "*.docx"},
        {"application/msword", "Word Document", "*.doc"},
        {"application/rtf", "Rich Text Format", "*.rtf"},
        {"text/rtf", "Rich Text Format", "*.rtf"},
        {"text/plain", "Plain Text", "*.txt"},
        {"application/vnd.oasis.opendocument.spreadsheet", "ODF Spreadsheet", "*.ods"},
        {"application/vnd.oasis.opendocument.spreadsheet-template", "ODF Spreadsheet Template", "*.ots"},
        {"application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", "Excel 2007+ Spreadsheet", "*.xlsx"},
        {"application/vnd.ms-excel", "Excel Spreadsheet", "*.xls"},
        {"text/csv", "Comma Separated Values", "*.csv"},
        {"text/comma-separated-values", "Comma Separated Values", "*.csv"},
        {"application/vnd.oasis.opendocument.presentation", "ODF Presentation", "*.odp"},
        {"application/vnd.oasis.opendocument.presentation-template", "ODF Presentation Template", "*.otp"},
        {"application/vnd.openxmlformats-officedocument.presentationml.presentation", "PowerPoint 2007+ Presentation", "*.pptx"},
        {"application/vnd.ms-powerpoint", "PowerPoint Presentation", "*.ppt"},
        {"application/vnd.oasis.opendocument.graphics", "ODF Drawing", "*.odg"},
        {"application/vnd.oasis.opendocument.graphics-template", "ODF Drawing Template", "*.otg"},
        {"image/svg+xml", "SVG Image", "*.svg"},
        {"image/svg+xml-compressed", "Compressed SVG Image", "*.svgz"},
        {"application/x-karbon", "Karbon Drawing", "*.karbon"},
        {"application/x-kpresenter", "KPresenter Presentation", "*.kpr"},
        {"application/x-kspread", "KSpread Spreadsheet", "*.ksp"},
        {"application/x-kword", "KWord Document", "*.kwd"},
        {"application/pdf", "PDF Document", "*.pdf"},
        {"application/epub+zip", "EPUB Book", "*.epub"},
        {"text/html", "HTML Document", "*.html"},
    };
#endif
""",
        "KoFileDialog.cpp Android MIME filter table",
        "// CALLIGRA_ANDROID_MIME_FILTER_FALLBACK",
    )
    replace_exact(
        root / "libs/widgetutils/KoFileDialog.cpp",
        """        QMimeDatabase db;
        QMimeType mimeType = db.mimeTypeForName(*it);
        if (!mimeType.isValid()) {
            continue;
        }
""",
        """        QMimeDatabase db;
        QMimeType mimeType = db.mimeTypeForName(*it);
#ifdef Q_OS_ANDROID
        if (!mimeType.isValid() || mimeType.globPatterns().isEmpty()) {
            for (const AndroidMimeFilter &f : kAndroidMimeFilters) {
                if (*it == QLatin1String(f.mime)) {
                    if (!mimeSeen.contains(*it)) {
                        if (withAllSupportedEntry) {
                            if (d->swapExtensionOrder) {
                                ret[0].prepend(QString::fromLatin1(f.glob) + QLatin1Char(' '));
                            } else {
                                ret[0].append(QString::fromLatin1(f.glob) + QLatin1Char(' '));
                            }
                        }
                        QString oneFilter = QString::fromUtf8(f.label) + QStringLiteral(" (") + QString::fromLatin1(f.glob) + QLatin1Char(')');
                        ret << oneFilter;
                        mimeSeen << *it;
                    }
                    break;
                }
            }
            continue;
        }
#endif
        if (!mimeType.isValid()) {
            continue;
        }
""",
        "KoFileDialog.cpp Android MIME filter fallback",
        "for (const AndroidMimeFilter &f : kAndroidMimeFilters)",
    )

    replace_exact(
        root / "libs/widgetutils/KoFileDialog.cpp",
        '''void KoFileDialog::setDefaultDir(const QString &defaultDir, bool override)
{
    if (override || d->defaultDirectory.isEmpty() || !QFile(d->defaultDirectory).exists()) {
        QFileInfo f(defaultDir);
        d->defaultDirectory = f.absoluteFilePath();
    }
}
''',
        '''void KoFileDialog::setDefaultDir(const QString &defaultDir, bool override)
{
    // CALLIGRA_ANDROID_FILEDIALOG_DEFAULTDIR
#ifdef Q_OS_ANDROID
    if (!override && d->defaultDirectory == QLatin1String("/storage/emulated/0")) {
        return;
    }
#endif
    if (override || d->defaultDirectory.isEmpty() || !QFile(d->defaultDirectory).exists()) {
        QFileInfo f(defaultDir);
        d->defaultDirectory = f.absoluteFilePath();
    }
}
''',
        "KoFileDialog.cpp keep /storage/emulated/0 default",
        "CALLIGRA_ANDROID_FILEDIALOG_DEFAULTDIR",
    )
    replace_exact(
        root / "libs/widgetutils/KoFileDialog.cpp",
        '    ret << i18n("All files") + " ( * )";\n',
        '''    // CALLIGRA_ANDROID_ALL_FILES_FILTER
    ret << i18n("All files") + " (*)";
''',
        "KoFileDialog.cpp All files (*) label",
        "CALLIGRA_ANDROID_ALL_FILES_FILTER",
    )


def patch_standard_paths(root: Path) -> None:
    """Map QStandardPaths::GenericDataLocation to AppDataLocation (filesDir) on Android."""
    changed = 0
    for base in ("libs", "words", "sheets", "stage", "karbon", "plugins", "filters"):
        d = root / base
        if not d.is_dir():
            continue
        for path in d.rglob("*"):
            if path.suffix not in (".cpp", ".h", ".cc", ".hpp"):
                continue
            text = path.read_text(encoding="utf-8", errors="replace")
            if "QStandardPaths::GenericDataLocation" not in text:
                continue
            new = text.replace("QStandardPaths::GenericDataLocation", "QStandardPaths::AppDataLocation")
            path.write_text(new, encoding="utf-8")
            changed += 1
    msg(f"mapped GenericDataLocation -> AppDataLocation in {changed} source files")


def patch_ko_mode_box(root: Path) -> None:
    """Parent KTitleWidget before setText()/show() on Android.

    KoModeBox::setOptionWidgets() creates 'new KTitleWidget' without a parent and
    calls setText(), which calls show() on a transient top-level window before the
    widget is added to the layout. On Android each top-level window creates a new
    QtWindow/SurfaceView asynchronously; the immediate QWidget/QWindow expose flush
    then asks Qt's OpenGL platform window for its EGL surface while the Android UI
    thread may be blocked in QAndroidInputContext::runOnQtThread(), tripping Qt's
    Android deadlock protector and aborting the app on tool switches. Giving the
    title widget its future parent layout owner first keeps it a child widget so no
    transient native window/EGL surface is created.
    """
    p = root / "libs/widgets/KoModeBox.cpp"
    text = p.read_text(encoding="utf-8")
    if "CALLIGRA_ANDROID_PARENTED_TITLE" in text:
        return
    pat = re.compile(r"(?m)^([ \t]*)auto title = new KTitleWidget;[ \t]*$")
    matches = list(pat.finditer(text))
    if len(matches) != 1:
        raise SystemExit(
            f"ERROR: KoModeBox parent KTitleWidget: expected 1 anchor in {p}, found {len(matches)}"
        )
    m = matches[0]
    indent = m.group(1)
    replacement = (
        f"{indent}// CALLIGRA_ANDROID_PARENTED_TITLE\n"
        f"{indent}auto title = new KTitleWidget(d->addedWidgets[d->activeId]);"
    )
    p.write_text(text[: m.start()] + replacement + text[m.end() :], encoding="utf-8")
    msg(f"patched KoModeBox parent KTitleWidget before setText/show: {p}")


def main() -> None:
    if len(sys.argv) != 2:
        raise SystemExit("Usage: patch_calligra_core.py <calligra-source-dir>")
    root = Path(sys.argv[1]).resolve()
    if not (root / "CMakeLists.txt").is_file():
        raise SystemExit(f"ERROR: {root} does not look like a Calligra source tree")
    msg(f"patching Calligra source tree at {root}")
    patch_root_cmake(root)
    patch_subdir_cmake(root)
    patch_libs_main(root)
    patch_standard_paths(root)
    patch_ko_mode_box(root)
    msg("done")


if __name__ == "__main__":
    main()
