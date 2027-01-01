#!/usr/bin/env python3
"""Idempotent Android patches for KDE LabPlot 3.0.80.

Makes upstream LabPlot build its full desktop QtWidgets / KXmlGui / QADS UI
on Android (arm64-v8a and x86_64) with:

  - Root CMakeLists.txt: drop Test / KCrash / KTextEditor / DocTools on Android,
    add Network+Xml, keep Qt6GuiPrivate optional (QADS X11-free), fix the
    upstream `-FITS_DISABLED` typo, allow local QADS without GuiPrivate, skip
    AppStream metadata and ki18n/kdoctools translation installs.
  - src/CMakeLists.txt: guard SharedMimeInfo/update_xdg_mimetypes & desktop icon
    embedding; enable AUTORCC for labplot.qrc (labplotui.rc); drop KCrash and
    KTextEditor links; add qt_add_executable(labplot) with android-labplot
    source dir + labplot_android_bridge.cpp; guard desktop installs.
  - Bundled Qt-Advanced-Docking-System: disable X11/XCB and Qt6::GuiPrivate
    dependencies on Android (all Q_OS_UNIX blocks guarded with !Q_OS_ANDROID).
  - Bundled dbc_parser_cpp: relax -Werror for Android clang builds.
  - LabPlot.cpp: call labplot_android::setupApplication(), guard KIconTheme /
    KStyleManager / KCrash / KColorSchemeManager overrides, skip CLI parsing
    on Android, validate splash file.
  - MainWin.cpp: attach Android Settings toolbar button after setupGUI/actions,
    lowercase `labplot` icon lookup.
  - SettingsNotebookPage.cpp: guard KTextEditor/KSyntaxHighlighting includes
    (only used when Cantor is enabled).
  - backend/lib/trace.h: stub print_callstack() on Android (no execinfo.h).
  - frontend/labplotui.rc: prune disabled desktop-only actions
    (new_python_script, edit_fits).
"""
from __future__ import annotations

import re
import sys
from pathlib import Path


def replace_exact(text: str, old: str, new: str, desc: str, marker: str | None = None) -> str:
    if marker and marker in text:
        print(f"  [skip] {desc} (already patched)")
        return text
    count = text.count(old)
    if count != 1:
        raise SystemExit(
            f"ERROR: {desc}: expected exactly 1 anchor match, found {count}.\n"
            f"Anchor was:\n{old[:600]}"
        )
    print(f"  [patch] {desc}")
    return text.replace(old, new, 1)


def patch_root_cmake(root: Path) -> None:
    p = root / "CMakeLists.txt"
    text = p.read_text(encoding="utf-8")

    text = replace_exact(
        text,
        """find_package(Qt${QT_MAJOR_VERSION} ${QT_MIN_VERSION} NO_MODULE REQUIRED COMPONENTS
    Core
    Concurrent
    Gui
#     Qml
#     Quick
#     QuickWidgets
    PrintSupport
    Sql
    Widgets
    Test
)""",
        """# LABPLOT_ANDROID_QT_COMPONENTS
if(ANDROID)
    find_package(Qt${QT_MAJOR_VERSION} ${QT_MIN_VERSION} NO_MODULE REQUIRED COMPONENTS
        Core
        Concurrent
        Gui
        Network
        PrintSupport
        Sql
        Widgets
        Xml
    )
else()
    find_package(Qt${QT_MAJOR_VERSION} ${QT_MIN_VERSION} NO_MODULE REQUIRED COMPONENTS
        Core
        Concurrent
        Gui
#         Qml
#         Quick
#         QuickWidgets
        PrintSupport
        Sql
        Widgets
        Test
    )
endif()""",
        "root CMake Qt6 components (drop Test, add Network+Xml on Android)",
        "# LABPLOT_ANDROID_QT_COMPONENTS",
    )

    text = replace_exact(
        text,
        """# building QADS or Xlsx requires Qt${QT_VERSION_MAJOR}GuiPrivate (QADS is required, Xlsx is optional)
if (Qt6Gui_VERSION VERSION_GREATER_EQUAL 6.10.0)
    find_package(Qt6GuiPrivate ${QT_MIN_VERSION} CONFIG REQUIRED)
else()
    find_package(Qt${QT_MAJOR_VERSION}Gui ${QT_MIN_VERSION} CONFIG REQUIRED Private)
endif()""",
        """# building QADS or Xlsx requires Qt${QT_VERSION_MAJOR}GuiPrivate (QADS is required, Xlsx is optional)
# LABPLOT_ANDROID_QT_PRIVATE: optional on Android (X11/XCB QADS code is disabled)
if (Qt6Gui_VERSION VERSION_GREATER_EQUAL 6.10.0)
    if (ANDROID)
        find_package(Qt6GuiPrivate ${QT_MIN_VERSION} CONFIG QUIET)
    else()
        find_package(Qt6GuiPrivate ${QT_MIN_VERSION} CONFIG REQUIRED)
    endif()
else()
    if (ANDROID)
        find_package(Qt${QT_MAJOR_VERSION}Gui ${QT_MIN_VERSION} CONFIG QUIET Private)
    else()
        find_package(Qt${QT_MAJOR_VERSION}Gui ${QT_MIN_VERSION} CONFIG REQUIRED Private)
    endif()
endif()""",
        "root CMake Qt6GuiPrivate optional on Android",
        "# LABPLOT_ANDROID_QT_PRIVATE",
    )

    text = replace_exact(
        text,
        """find_package(KF${KF_MAJOR_VERSION} ${KF_MIN_VERSION} REQUIRED COMPONENTS
    Archive
    Completion
    Config
    ConfigWidgets
    CoreAddons
    Crash
    I18n
    IconThemes
    TextWidgets
    WidgetsAddons
    XmlGui
    # NewStuffCore
    # NewStuff
    TextEditor
    SyntaxHighlighting
OPTIONAL_COMPONENTS
    DocTools
    Purpose
)""",
        """# LABPLOT_ANDROID_KF6_COMPONENTS: omit KCrash, KTextEditor, DocTools on Android
if(ANDROID)
    find_package(KF${KF_MAJOR_VERSION} ${KF_MIN_VERSION} REQUIRED COMPONENTS
        Archive
        Completion
        Config
        ConfigWidgets
        CoreAddons
        I18n
        IconThemes
        TextWidgets
        WidgetsAddons
        XmlGui
        SyntaxHighlighting
    OPTIONAL_COMPONENTS
        Purpose
    )
    # Ensure KIO/KIOFileWidgets imported targets exist on Android even when Purpose is absent
    find_package(KF6KIO ${KF_MIN_VERSION} NO_MODULE REQUIRED)
else()
    find_package(KF${KF_MAJOR_VERSION} ${KF_MIN_VERSION} REQUIRED COMPONENTS
        Archive
        Completion
        Config
        ConfigWidgets
        CoreAddons
        Crash
        I18n
        IconThemes
        TextWidgets
        WidgetsAddons
        XmlGui
        # NewStuffCore
        # NewStuff
        TextEditor
        SyntaxHighlighting
    OPTIONAL_COMPONENTS
        DocTools
        Purpose
    )
endif()""",
        "root CMake KF6 required components",
        "# LABPLOT_ANDROID_KF6_COMPONENTS",
    )

    text = replace_exact(
        text,
        """find_package(KF${KF_MAJOR_VERSION}UserFeedback QUIET)
if(KF${KF_MAJOR_VERSION}UserFeedback_FOUND)""",
        """# LABPLOT_ANDROID_NO_FEEDBACK: omitted on Android
if(NOT ANDROID)
    find_package(KF${KF_MAJOR_VERSION}UserFeedback QUIET)
endif()
if(KF${KF_MAJOR_VERSION}UserFeedback_FOUND)""",
        "root CMake KF6UserFeedback omitted on Android",
        "# LABPLOT_ANDROID_NO_FEEDBACK",
    )

    text = replace_exact(
        text,
        "    add_definitions(-FITS_DISABLED)\n",
        "    add_definitions(-DFITS_DISABLED) # LABPLOT_ANDROID_FITS_DEFINE\n",
        "root CMake fix -FITS_DISABLED typo",
        "# LABPLOT_ANDROID_FITS_DEFINE",
    )

    text = replace_exact(
        text,
        """    if(TARGET Qt${QT_VERSION_MAJOR}::GuiPrivate)
        message(STATUS "Building local version of Qt-Advanced-Docking-System.")
    else ()
        message(FATAL_ERROR "Missing Qt${QT_VERSION_MAJOR}::GuiPrivate to build local version of Qt-Advanced-Docking-System.")
    endif()""",
        """    # LABPLOT_ANDROID_QADS: local QADS is X11/GuiPrivate-free on Android
    if(TARGET Qt${QT_VERSION_MAJOR}::GuiPrivate OR ANDROID)
        message(STATUS "Building local version of Qt-Advanced-Docking-System (Android X11-free).")
    else ()
        message(FATAL_ERROR "Missing Qt${QT_VERSION_MAJOR}::GuiPrivate to build local version of Qt-Advanced-Docking-System.")
    endif()""",
        "root CMake local QADS GuiPrivate check",
        "# LABPLOT_ANDROID_QADS",
    )

    text = replace_exact(
        text,
        """if(KF${KF_MAJOR_VERSION}DocTools_FOUND)
    add_subdirectory(doc)
endif()""",
        """# LABPLOT_ANDROID_DOC: no DocTools on Android
if(KF${KF_MAJOR_VERSION}DocTools_FOUND AND NOT ANDROID)
    add_subdirectory(doc)
endif()""",
        "root CMake DocTools doc subdir",
        "# LABPLOT_ANDROID_DOC",
    )

    text = replace_exact(
        text,
        "install(FILES org.kde.labplot.appdata.xml DESTINATION ${KDE_INSTALL_METAINFODIR})\n",
        """# LABPLOT_ANDROID_APPSTREAM
if(NOT ANDROID)
    install(FILES org.kde.labplot.appdata.xml DESTINATION ${KDE_INSTALL_METAINFODIR})
endif()
""",
        "root CMake AppStream install guard",
        "# LABPLOT_ANDROID_APPSTREAM",
    )

    text = replace_exact(
        text,
        """if(KF${KF_MAJOR_VERSION}I18n_FOUND)
    ki18n_install(po)
endif()
if(KF${KF_MAJOR_VERSION}DocTools_FOUND)
    kdoctools_install(po)
endif()""",
        """# LABPLOT_ANDROID_PO: skip translation catalog installation on Android
if(KF${KF_MAJOR_VERSION}I18n_FOUND AND NOT ANDROID)
    ki18n_install(po)
endif()
if(KF${KF_MAJOR_VERSION}DocTools_FOUND AND NOT ANDROID)
    kdoctools_install(po)
endif()""",
        "root CMake ki18n/kdoctools install guard",
        "# LABPLOT_ANDROID_PO",
    )

    p.write_text(text, encoding="utf-8")


def patch_src_cmake(root: Path) -> None:
    p = root / "src" / "CMakeLists.txt"
    text = p.read_text(encoding="utf-8")

    text = replace_exact(
        text,
        """find_package(SharedMimeInfo REQUIRED)
set(FRONTEND_DIR "${CMAKE_CURRENT_LIST_DIR}/frontend")
set(BACKEND_DIR "${CMAKE_CURRENT_LIST_DIR}/backend")
set(CANTOR_DIR "${CMAKE_CURRENT_LIST_DIR}/cantor")
set(TOOLS_DIR "${CMAKE_CURRENT_LIST_DIR}/tools")
set(CMAKE_AUTOMOC ON)""",
        """# LABPLOT_ANDROID_SRC_CMAKE: SharedMimeInfo/XDG MIME update not needed on Android;
# AUTORCC compiles labplot.qrc (:/kxmlgui5/labplot/labplotui.rc) into the target.
if(NOT ANDROID)
    find_package(SharedMimeInfo REQUIRED)
endif()
set(FRONTEND_DIR "${CMAKE_CURRENT_LIST_DIR}/frontend")
set(BACKEND_DIR "${CMAKE_CURRENT_LIST_DIR}/backend")
set(CANTOR_DIR "${CMAKE_CURRENT_LIST_DIR}/cantor")
set(TOOLS_DIR "${CMAKE_CURRENT_LIST_DIR}/tools")
set(CMAKE_AUTOMOC ON)
set(CMAKE_AUTORCC ON)""",
        "src/CMakeLists SharedMimeInfo guard + AUTORCC",
        "# LABPLOT_ANDROID_SRC_CMAKE",
    )

    text = replace_exact(
        text,
        """    KF${KF_MAJOR_VERSION}::Completion
    KF${KF_MAJOR_VERSION}::Crash
    KF${KF_MAJOR_VERSION}::IconThemes""",
        """    KF${KF_MAJOR_VERSION}::Completion
    # LABPLOT_ANDROID_NO_CRASH_LINK
    KF${KF_MAJOR_VERSION}::IconThemes""",
        "src/CMakeLists drop KF6::Crash link",
        "# LABPLOT_ANDROID_NO_CRASH_LINK",
    )

    text = replace_exact(
        text,
        """    qtadvanceddocking-qt${QT_VERSION_MAJOR}
    KF${KF_MAJOR_VERSION}::TextEditor
    KF${KF_MAJOR_VERSION}::SyntaxHighlighting""",
        """    qtadvanceddocking-qt${QT_VERSION_MAJOR}
    # LABPLOT_ANDROID_NO_TEXTEDITOR_LINK
    KF${KF_MAJOR_VERSION}::SyntaxHighlighting""",
        "src/CMakeLists drop KF6::TextEditor link",
        "# LABPLOT_ANDROID_NO_TEXTEDITOR_LINK",
    )

    text = replace_exact(
        text,
        """if(Discount_FOUND)
    target_link_libraries(labplotlib Discount::Lib)
endif()""",
        """if(Discount_FOUND)
    # LABPLOT_ANDROID_DISCOUNT_INCLUDE: propagate Discount headers to backend object libs too
    foreach(_labplot_discount_obj labplot_core_obj labplot_data_obj labplot_worksheet_obj labplot_datasources_obj)
        target_include_directories(${_labplot_discount_obj} PRIVATE ${Discount_INCLUDE_DIR})
    endforeach()
    target_include_directories(labplotbackendlib PUBLIC ${Discount_INCLUDE_DIR})
    target_link_libraries(labplotlib Discount::Lib)
endif()""",
        "src/CMakeLists propagate Discount_INCLUDE_DIR to object libs",
        "# LABPLOT_ANDROID_DISCOUNT_INCLUDE",
    )

    text = replace_exact(
        text,
        """# create icon files on WIN/MAC and add icons to the executable
if(${ECM_VERSION} VERSION_GREATER "5.48.0")
    # creates LABPLOT_ICONS.ico/LABPLOT_ICONS.icns
    ecm_add_app_icon(LABPLOT_SOURCE ICONS ${LABPLOT_ICONS} OUTFILE_BASENAME LABPLOT_ICONS)
else()
    # creates LABPLOT_SOURCE.ico/LABPLOT_SOURCE.icns
    ecm_add_app_icon(LABPLOT_SOURCE ICONS ${LABPLOT_ICONS})
endif()

# create LML_ICONS.icns on MACOSX
if(APPLE AND ${ECM_VERSION} VERSION_GREATER "5.48.0")
    ecm_add_app_icon(LABPLOT_SOURCE ICONS ${LML_ICONS} OUTFILE_BASENAME LML_ICONS)
endif()

add_executable(labplot ${LABPLOT_SOURCE} ${GUI_QRC} ${qml_QRC})
target_link_libraries(labplot labplotbackendlib labplotlib labplotnsllib)""",
        """# LABPLOT_ANDROID_TARGET: desktop icon embedding skipped on Android; qt_add_executable APK target
if(NOT ANDROID)
    # create icon files on WIN/MAC and add icons to the executable
    if(${ECM_VERSION} VERSION_GREATER "5.48.0")
        # creates LABPLOT_ICONS.ico/LABPLOT_ICONS.icns
        ecm_add_app_icon(LABPLOT_SOURCE ICONS ${LABPLOT_ICONS} OUTFILE_BASENAME LABPLOT_ICONS)
    else()
        # creates LABPLOT_SOURCE.ico/LABPLOT_SOURCE.icns
        ecm_add_app_icon(LABPLOT_SOURCE ICONS ${LABPLOT_ICONS})
    endif()

    # create LML_ICONS.icns on MACOSX
    if(APPLE AND ${ECM_VERSION} VERSION_GREATER "5.48.0")
        ecm_add_app_icon(LABPLOT_SOURCE ICONS ${LML_ICONS} OUTFILE_BASENAME LML_ICONS)
    endif()
endif()

if(ANDROID)
    qt_add_executable(labplot
        ${LABPLOT_SOURCE}
        ${GUI_QRC}
        ${CMAKE_SOURCE_DIR}/src/android/labplot_android_bridge.cpp
    )
    set_target_properties(labplot PROPERTIES
        PREFIX "lib"
        OUTPUT_NAME "labplot"
        QT_ANDROID_PACKAGE_SOURCE_DIR "${CMAKE_SOURCE_DIR}/android-labplot"
        QT_ANDROID_MIN_SDK_VERSION 28
        QT_ANDROID_TARGET_SDK_VERSION 36
    )
    target_link_libraries(labplot PRIVATE labplotbackendlib labplotlib labplotnsllib)
else()
    add_executable(labplot ${LABPLOT_SOURCE} ${GUI_QRC} ${qml_QRC})
    target_link_libraries(labplot labplotbackendlib labplotlib labplotnsllib)
endif()""",
        "src/CMakeLists Android qt_add_executable target",
        "# LABPLOT_ANDROID_TARGET",
    )

    text = replace_exact(
        text,
        """############## installation ################################
install(TARGETS labplot ${KDE_INSTALL_TARGETS_DEFAULT_ARGS})
install(FILES ${FRONTEND_DIR}/splash.png ${FRONTEND_DIR}/labplot.ico ${CMAKE_CURRENT_SOURCE_DIR}/../icons/application-x-labplot.ico DESTINATION ${KDE_INSTALL_DATADIR}/${PROJECT_NAME})
install(FILES org.kde.labplot.desktop DESTINATION ${KDE_INSTALL_APPDIR})
install(FILES labplot.xml DESTINATION ${KDE_INSTALL_MIMEDIR})""",
        """############## installation ################################
# LABPLOT_ANDROID_INSTALL: desktop binary/desktop-file/MIME XML are not installed on Android;
# labplot data files (splash.png etc.) still install into share/labplot for APK assets.
if(NOT ANDROID)
    install(TARGETS labplot ${KDE_INSTALL_TARGETS_DEFAULT_ARGS})
    install(FILES org.kde.labplot.desktop DESTINATION ${KDE_INSTALL_APPDIR})
    install(FILES labplot.xml DESTINATION ${KDE_INSTALL_MIMEDIR})
endif()
install(FILES ${FRONTEND_DIR}/splash.png ${FRONTEND_DIR}/labplot.ico ${CMAKE_CURRENT_SOURCE_DIR}/../icons/application-x-labplot.ico DESTINATION ${KDE_INSTALL_DATADIR}/${PROJECT_NAME})""",
        "src/CMakeLists install rules",
        "# LABPLOT_ANDROID_INSTALL",
    )

    text = replace_exact(
        text,
        "update_xdg_mimetypes(${KDE_INSTALL_MIMEDIR})",
        """# LABPLOT_ANDROID_MIME
if(NOT ANDROID)
    update_xdg_mimetypes(${KDE_INSTALL_MIMEDIR})
endif()""",
        "src/CMakeLists update_xdg_mimetypes guard",
        "# LABPLOT_ANDROID_MIME",
    )

    p.write_text(text, encoding="utf-8")


def patch_qads(root: Path) -> None:
    qads = root / "src" / "3rdparty" / "Qt-Advanced-Docking-System" / "src"

    cm = qads / "CMakeLists.txt"
    text = cm.read_text(encoding="utf-8")
    if "# LABPLOT_ANDROID_QADS_CMAKE" not in text:
        if text.count("if (UNIX AND NOT APPLE)") != 2:
            raise SystemExit("ERROR: QADS src/CMakeLists.txt expected 2 UNIX guards")
        text = text.replace("if (UNIX AND NOT APPLE)", "if (UNIX AND NOT APPLE AND NOT ANDROID)")
        text = text.replace(
            'if(UNIX AND NOT APPLE AND QT_VERSION_MAJOR STREQUAL "6")',
            'if(UNIX AND NOT APPLE AND NOT ANDROID AND QT_VERSION_MAJOR STREQUAL "6")',
        )
        text = "# LABPLOT_ANDROID_QADS_CMAKE\n" + text
        cm.write_text(text, encoding="utf-8")
        print("  [patch] QADS src/CMakeLists.txt X11/xcb/GuiPrivate guards")
    else:
        print("  [skip] QADS src/CMakeLists.txt (already patched)")

    old_cond = "#if defined(Q_OS_UNIX) && !defined(Q_OS_MACOS)"
    new_cond = "#if defined(Q_OS_UNIX) && !defined(Q_OS_MACOS) && !defined(Q_OS_ANDROID)"
    pattern = re.compile(r"#if defined\(Q_OS_UNIX\) && !defined\(Q_OS_MACOS\)(?![^\n]*defined\(Q_OS_ANDROID\))")
    for name in [
        "ads_globals.h",
        "ads_globals.cpp",
        "DockFocusController.cpp",
        "DockManager.cpp",
        "DockOverlay.cpp",
        "FloatingDockContainer.cpp",
        "FloatingDockContainer.h",
        "FloatingDragPreview.cpp",
    ]:
        f = qads / name
        txt = f.read_text(encoding="utf-8")
        new_txt, n = pattern.subn(new_cond, txt)
        if new_txt != txt:
            f.write_text(new_txt, encoding="utf-8")
            print(f"  [patch] QADS {name}: {n} Q_OS_UNIX guards disabled on Android")
        else:
            print(f"  [skip] QADS {name} (already patched)")

    # FloatingDockContainer.h declares moveEvent/resizeEvent/event under
    # `#elif defined(Q_OS_UNIX)`; guard that too so Android uses QWidget defaults
    # (matching the disabled Unix definitions in FloatingDockContainer.cpp).
    fh = qads / "FloatingDockContainer.h"
    txt = fh.read_text(encoding="utf-8")
    if "LABPLOT_ANDROID_QADS_HEADER" not in txt:
        old_elif = "#elif defined(Q_OS_UNIX)"
        if txt.count(old_elif) != 1:
            raise SystemExit("ERROR: QADS FloatingDockContainer.h #elif Q_OS_UNIX anchor mismatch")
        txt = txt.replace(
            old_elif,
            "#elif defined(Q_OS_UNIX) && !defined(Q_OS_ANDROID) // LABPLOT_ANDROID_QADS_HEADER",
            1,
        )
        fh.write_text(txt, encoding="utf-8")
        print("  [patch] QADS FloatingDockContainer.h: Android guard on #elif Q_OS_UNIX")
    else:
        print("  [skip] QADS FloatingDockContainer.h #elif guard (already patched)")


def patch_3rdparty_cmake(root: Path) -> None:
    p = root / "src" / "3rdparty" / "CMakeLists.txt"
    text = p.read_text(encoding="utf-8")
    text = replace_exact(
        text,
        """### Vector BLF ###############################
FIND_PACKAGE(PkgConfig REQUIRED)""",
        """### Vector BLF ###############################
# LABPLOT_ANDROID_PKGCONFIG: PkgConfig is optional on Android when using local 3rdparty copies
if(NOT ANDROID)
    FIND_PACKAGE(PkgConfig REQUIRED)
endif()""",
        "3rdparty CMake PkgConfig optional on Android",
        "# LABPLOT_ANDROID_PKGCONFIG",
    )
    text = replace_exact(
        text,
        """      target_compile_options(dbc PRIVATE
          $<$<CXX_COMPILER_ID:GNU,Clang,AppleClang>:-Wno-undef>
      )""",
        """      target_compile_options(dbc PRIVATE
          $<$<CXX_COMPILER_ID:GNU,Clang,AppleClang>:-Wno-undef>
      )
      # LABPLOT_ANDROID_DBC_NO_WERROR: dbc enables -Werror; relax for Android Clang
      if(ANDROID)
          target_compile_options(dbc PRIVATE -Wno-error)
      endif()""",
        "3rdparty CMake dbc Android -Wno-error",
        "# LABPLOT_ANDROID_DBC_NO_WERROR",
    )
    p.write_text(text, encoding="utf-8")


def patch_labplot_cpp(root: Path) -> None:
    p = root / "src" / "frontend" / "LabPlot.cpp"
    text = p.read_text(encoding="utf-8")

    text = replace_exact(
        text,
        """#include <KAboutData>
#include <KColorSchemeManager>
#include <KConfigGroup>
#include <KCrash>
#include <KIconTheme>
#include <KLocalizedString>
#include <KMessageBox>""",
        """#include <KAboutData>
#include <KColorSchemeManager>
#include <KConfigGroup>
#ifndef Q_OS_ANDROID
#include <KCrash>
#endif
#include <KIconTheme>
#include <KLocalizedString>
#include <KMessageBox>
#ifdef Q_OS_ANDROID
#include "android/labplot_android_bridge.h"
#endif""",
        "LabPlot.cpp Android bridge/KCrash include guard",
        'labplot_android_bridge.h"',
    )

    text = replace_exact(
        text,
        """\t// trigger initialisation of proper icon theme
\tKIconTheme::initTheme();

\tQApplication app(argc, argv);""",
        """\t// trigger initialisation of proper icon theme
#ifndef Q_OS_ANDROID
\tKIconTheme::initTheme();
#endif

\tQApplication app(argc, argv);
#ifdef Q_OS_ANDROID
\t// LABPLOT_ANDROID_SETUP: Breeze Dark icons, native Breeze 6 QStyle, PlasmaPopupWM
\tlabplot_android::setupApplication(app);
#endif""",
        "LabPlot.cpp setupApplication + KIconTheme guard",
        "labplot_android::setupApplication(app);",
    )

    text = replace_exact(
        text,
        """#if HAVE_STYLE_MANAGER
\t//trigger initialisation of proper application style
\tKStyleManager::initStyle();
#else""",
        """#if HAVE_STYLE_MANAGER && !defined(Q_OS_ANDROID)
\t//trigger initialisation of proper application style
\tKStyleManager::initStyle();
#else""",
        "LabPlot.cpp KStyleManager guard on Android",
        "#if HAVE_STYLE_MANAGER && !defined(Q_OS_ANDROID)",
    )

    text = replace_exact(
        text,
        '\taboutData.setProgramLogo(QIcon::fromTheme(QStringLiteral("labplot")));',
        """\tQIcon labplotLogo = QIcon::fromTheme(QStringLiteral("labplot"));
\tif (labplotLogo.isNull())
\t\tlabplotLogo = QGuiApplication::windowIcon();
\taboutData.setProgramLogo(labplotLogo);""",
        "LabPlot.cpp programLogo fallback",
        "labplotLogo = QGuiApplication::windowIcon();",
    )

    text = replace_exact(
        text,
        "\tKCrash::initialize();",
        """#ifndef Q_OS_ANDROID
\tKCrash::initialize();
#endif""",
        "LabPlot.cpp KCrash::initialize guard",
        "KCrash::initialize();\n#endif",
    )

    text = replace_exact(
        text,
        """\tQCommandLineParser parser;

\t// configure all CLI options
\tconfigureCLI(parser);

\taboutData.setupCommandLine(&parser);
\tparser.process(app);
\taboutData.processCommandLine(&parser);

\t// check if we should run in headless mode (CLI-only, no GUI)
\tif (isHeadlessMode(parser))
\t\treturn processCLI(parser); // exit with its return code of the processor in the headless mode

\t// GUI mode: get input file from CLI
\tQString fileName = getInputFile(parser);""",
        """\tQCommandLineParser parser;

\t// configure all CLI options
\tconfigureCLI(parser);

#ifndef Q_OS_ANDROID
\taboutData.setupCommandLine(&parser);
\tparser.process(app);
\taboutData.processCommandLine(&parser);

\t// check if we should run in headless mode (CLI-only, no GUI)
\tif (isHeadlessMode(parser))
\t\treturn processCLI(parser); // exit with its return code of the processor in the headless mode

\t// GUI mode: get input file from CLI
\tQString fileName = getInputFile(parser);
#else
\t// LABPLOT_ANDROID_CLI: skip CLI parser on Android; launch GUI normally
\tQString fileName;
#endif""",
        "LabPlot.cpp CLI parsing skipped on Android",
        "// LABPLOT_ANDROID_CLI",
    )

    text = replace_exact(
        text,
        """\tQSplashScreen* splash = nullptr;
\tif (!parser.isSet(CLI_NO_SPLASH)) {
\t\tconst QString& file = QStandardPaths::locate(QStandardPaths::AppDataLocation, QStringLiteral("splash.png"));
\t\tsplash = new QSplashScreen(QPixmap(file));
\t\tsplash->show();
\t}""",
        """\tQSplashScreen* splash = nullptr;
#ifdef Q_OS_ANDROID
\tconst bool showSplash = false; // LABPLOT_ANDROID_NO_SPLASH: avoid native QSplashScreen window on Android
#else
\tconst bool showSplash = !parser.isSet(CLI_NO_SPLASH);
#endif
\tif (showSplash) {
\t\tconst QString file = QStandardPaths::locate(QStandardPaths::AppDataLocation, QStringLiteral("splash.png"));
\t\tif (!file.isEmpty()) {
\t\t\tsplash = new QSplashScreen(QPixmap(file));
\t\t\tsplash->show();
\t\t}
\t}""",
        "LabPlot.cpp splash guard/skip on Android",
        "LABPLOT_ANDROID_NO_SPLASH",
    )

    text = replace_exact(
        text,
        """\tif (parser.isSet(CLI_PRESENTER))
\t\twindow->showPresenter();""",
        """#ifndef Q_OS_ANDROID
\tif (parser.isSet(CLI_PRESENTER))
\t\twindow->showPresenter();
#endif""",
        "LabPlot.cpp presenter CLI guard on Android",
        "#ifndef Q_OS_ANDROID\n\tif (parser.isSet(CLI_PRESENTER))",
    )

    text = replace_exact(
        text,
        """\tQString schemeName = group.readEntry("ColorScheme");
\tKColorSchemeManager manager;
\tmanager.activateScheme(manager.indexForScheme(schemeName));""",
        """#ifndef Q_OS_ANDROID
\tQString schemeName = group.readEntry("ColorScheme");
\tKColorSchemeManager manager;
\tmanager.activateScheme(manager.indexForScheme(schemeName));
#endif""",
        "LabPlot.cpp skip KColorSchemeManager startup override on Android",
        "#ifndef Q_OS_ANDROID\n\tQString schemeName",
    )

    p.write_text(text, encoding="utf-8")


def patch_mainwin_cpp(root: Path) -> None:
    p = root / "src" / "frontend" / "MainWin.cpp"
    text = p.read_text(encoding="utf-8")

    text = replace_exact(
        text,
        '#include "MainWin.h"\n',
        """#include "MainWin.h"
#ifdef Q_OS_ANDROID
#include "android/labplot_android_bridge.h"
#endif
""",
        "MainWin.cpp bridge include",
        '#include "android/labplot_android_bridge.h"',
    )

    text = replace_exact(
        text,
        """\tm_actionsManager = new ActionsManager(this);
\tsetupGUI();
\tm_actionsManager->init();""",
        """\tm_actionsManager = new ActionsManager(this);
\tsetupGUI();
\tm_actionsManager->init();
#ifdef Q_OS_ANDROID
\t// LABPLOT_ANDROID_TOOLBAR: Android Settings button (immersive mode, right-click hold, All Files Access)
\tlabplot_android::attachToolbarButton(this);
#endif""",
        "MainWin.cpp Android Settings toolbar button",
        "// LABPLOT_ANDROID_TOOLBAR",
    )

    text = replace_exact(
        text,
        '\tsetWindowIcon(QIcon::fromTheme(QLatin1String("LabPlot"), QGuiApplication::windowIcon()));',
        '\t// LABPLOT_ANDROID_ICON: lowercase hicolor icon name\n\tsetWindowIcon(QIcon::fromTheme(QLatin1String("labplot"), QGuiApplication::windowIcon()));',
        "MainWin.cpp lowercase labplot theme icon lookup",
        "// LABPLOT_ANDROID_ICON",
    )

    p.write_text(text, encoding="utf-8")


def patch_settings_notebook(root: Path) -> None:
    p = root / "src" / "frontend" / "SettingsNotebookPage.cpp"
    text = p.read_text(encoding="utf-8")
    text = replace_exact(
        text,
        """#include <KPageWidgetItem>
#include <KTextEditor/Editor>
#include <KSyntaxHighlighting/Repository>
#include <KSyntaxHighlighting/Theme>""",
        """#include <KPageWidgetItem>
#ifdef HAVE_CANTOR_LIBS
#include <KTextEditor/Editor>
#include <KSyntaxHighlighting/Repository>
#include <KSyntaxHighlighting/Theme>
#endif""",
        "SettingsNotebookPage.cpp KTextEditor include guard",
        "#ifdef HAVE_CANTOR_LIBS\n#include <KTextEditor/Editor>",
    )
    p.write_text(text, encoding="utf-8")


def patch_trace_header(root: Path) -> None:
    p = root / "src" / "backend" / "lib" / "trace.h"
    text = p.read_text(encoding="utf-8")
    text = replace_exact(
        text,
        """#ifndef HAVE_WINDOWS

#include <cxxabi.h> //__cxa_demangle""",
        """#if defined(Q_OS_ANDROID) || defined(__ANDROID__)
// LABPLOT_ANDROID_TRACE: bionic does not provide glibc backtrace/execinfo.h
static inline void print_callstack() {
}
#elif !defined(HAVE_WINDOWS)

#include <cxxabi.h> //__cxa_demangle""",
        "trace.h Android print_callstack stub",
        "// LABPLOT_ANDROID_TRACE",
    )
    p.write_text(text, encoding="utf-8")


def patch_nsl_exp10(root: Path) -> None:
    p = root / "src" / "backend" / "nsl" / "nsl_sf_basic.c"
    text = p.read_text(encoding="utf-8")
    text = replace_exact(
        text,
        """double nsl_sf_exp10(double x) {
\tNSL_SF_CHECK_1(x);
#ifdef __linux__
\treturn exp10(x);""",
        """double nsl_sf_exp10(double x) {
\tNSL_SF_CHECK_1(x);
/* LABPLOT_ANDROID_EXP10: Android bionic API 28 lacks exp10 */
#if defined(__linux__) && !defined(__ANDROID__)
\treturn exp10(x);""",
        "nsl_sf_basic.c avoid exp10 on Android",
        "LABPLOT_ANDROID_EXP10",
    )
    p.write_text(text, encoding="utf-8")


def patch_tex_renderer(root: Path) -> None:
    p = root / "src" / "tools" / "TeXRenderer.cpp"
    text = p.read_text(encoding="utf-8")
    text = replace_exact(
        text,
        """#ifdef Q_OS_LINUX
\t// on linux try to use shared memory device first if available""",
        """#if defined(Q_OS_LINUX) && !defined(Q_OS_ANDROID)
\t// LABPLOT_ANDROID_NO_DEV_SHM: Android has no /dev/shm
\t// on linux try to use shared memory device first if available""",
        "TeXRenderer.cpp skip /dev/shm on Android",
        "LABPLOT_ANDROID_NO_DEV_SHM",
    )
    p.write_text(text, encoding="utf-8")


def patch_ui_rc(root: Path) -> None:
    p = root / "src" / "frontend" / "labplotui.rc"
    text = p.read_text(encoding="utf-8")
    if "<!-- LABPLOT_ANDROID_RC -->" in text:
        print("  [skip] labplotui.rc (already patched)")
        return
    new_text, n1 = re.subn(r'^[ \t]*<Action name="new_python_script" />\n', "", text, flags=re.MULTILINE)
    new_text, n2 = re.subn(r'^[ \t]*<Action name="edit_fits" />\n', "", new_text, flags=re.MULTILINE)
    if n1 < 1:
        raise SystemExit("ERROR: labplotui.rc anchor new_python_script not found")
    new_text = new_text.replace('<gui name="LabPlot" version="3">',
                                '<gui name="LabPlot" version="3"><!-- LABPLOT_ANDROID_RC -->', 1)
    p.write_text(new_text, encoding="utf-8")
    print(f"  [patch] labplotui.rc pruned new_python_script x{n1}, edit_fits x{n2}")


def patch_import_file_widget(root: Path) -> None:
    p = root / "src" / "frontend" / "datasources" / "ImportFileWidget.cpp"
    text = p.read_text(encoding="utf-8")
    text = replace_exact(
        text,
        """#ifdef Q_OS_LINUX
\t\tconst QString fileFullPath = safeExecutableName(QStringLiteral("file"));""",
        """#if defined(Q_OS_LINUX) && !defined(Q_OS_ANDROID)
\t\tconst QString fileFullPath = safeExecutableName(QStringLiteral("file"));""",
        "ImportFileWidget.cpp skip desktop file(1) probe on Android",
        "#if defined(Q_OS_LINUX) && !defined(Q_OS_ANDROID)\n\t\tconst QString fileFullPath",
    )
    p.write_text(text, encoding="utf-8")


def patch_color_scheme_override(root: Path) -> None:
    p = root / "src" / "frontend" / "MainWin.cpp"
    text = p.read_text(encoding="utf-8")
    text = replace_exact(
        text,
        """MainWin::MainWin(QWidget* parent, const QString& fileName)
\t: KXmlGuiWindow(parent)
\t, m_schemeManager(new KColorSchemeManager(this)) {""",
        """MainWin::MainWin(QWidget* parent, const QString& fileName)
\t: KXmlGuiWindow(parent)
#ifndef Q_OS_ANDROID
\t, m_schemeManager(new KColorSchemeManager(this))
#endif
{""",
        "MainWin.cpp skip KColorSchemeManager automatic override on Android",
        "#ifndef Q_OS_ANDROID\n\t, m_schemeManager(new KColorSchemeManager(this))",
    )
    p.write_text(text, encoding="utf-8")

    p = root / "src" / "frontend" / "ActionsManager.cpp"
    text = p.read_text(encoding="utf-8")
    text = replace_exact(
        text,
        """\tauto* schemesMenu = KColorSchemeMenu::createMenu(m_mainWindow->m_schemeManager, m_mainWindow);
\tschemesMenu->setText(i18n("Color Scheme"));
\tschemesMenu->setIcon(QIcon::fromTheme(QStringLiteral("preferences-desktop-color")));
\tconnect(schemesMenu->menu(), &QMenu::triggered, m_mainWindow, &MainWin::colorSchemeChanged);

\tQMenu* settingsMenu = dynamic_cast<QMenu*>(factory->container(QStringLiteral("settings"), m_mainWindow));
\tif (settingsMenu) {
\t\tauto* action = settingsMenu->insertSeparator(settingsMenu->actions().constFirst());
\t\tsettingsMenu->insertMenu(action, schemesMenu->menu());""",
        """#ifndef Q_OS_ANDROID
\tauto* schemesMenu = KColorSchemeMenu::createMenu(m_mainWindow->m_schemeManager, m_mainWindow);
\tschemesMenu->setText(i18n("Color Scheme"));
\tschemesMenu->setIcon(QIcon::fromTheme(QStringLiteral("preferences-desktop-color")));
\tconnect(schemesMenu->menu(), &QMenu::triggered, m_mainWindow, &MainWin::colorSchemeChanged);
#endif

\tQMenu* settingsMenu = dynamic_cast<QMenu*>(factory->container(QStringLiteral("settings"), m_mainWindow));
\tif (settingsMenu) {
#ifndef Q_OS_ANDROID
\t\tauto* action = settingsMenu->insertSeparator(settingsMenu->actions().constFirst());
\t\tsettingsMenu->insertMenu(action, schemesMenu->menu());
#endif""",
        "ActionsManager.cpp skip Color Scheme menu on Android",
        "#ifndef Q_OS_ANDROID\n\tauto* schemesMenu",
    )
    p.write_text(text, encoding="utf-8")


def main() -> int:
    if len(sys.argv) != 2:
        print(f"Usage: {sys.argv[0]} <labplot-source-dir>", file=sys.stderr)
        return 2
    root = Path(sys.argv[1]).resolve()
    if not (root / "CMakeLists.txt").is_file():
        print(f"ERROR: {root} does not look like a LabPlot source tree", file=sys.stderr)
        return 1
    print(f"Patching LabPlot source tree at {root}")
    patch_root_cmake(root)
    patch_src_cmake(root)
    patch_qads(root)
    patch_3rdparty_cmake(root)
    patch_labplot_cpp(root)
    patch_mainwin_cpp(root)
    patch_color_scheme_override(root)
    patch_settings_notebook(root)
    patch_trace_header(root)
    patch_nsl_exp10(root)
    patch_tex_renderer(root)
    patch_ui_rc(root)
    patch_import_file_widget(root)
    print("LabPlot Android patches applied successfully.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
