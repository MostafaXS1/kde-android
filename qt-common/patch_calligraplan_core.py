#!/usr/bin/env python3
"""Idempotent Android (arm64-v8a / x86_64) patches for Calligra Plan 4.0.1.

Applied once to a shallow Calligra Plan source tree before building the shared
per-ABI Plan core prefix cached in qt-common.

What this patches:
  - Root CMakeLists.txt: PIC + AUTORCC + QT_NO_DBUS on Android, deferred
    VERSION/SOVERSION stripping for all shared/module libraries, no-op
    ecm_add_test/ecm_add_tests macros, optional Desktop-only dependencies
    (DBusAddons/Parts/Qt6::Test/KF6DocTools/SharedMimeInfo), skip translations,
    docs and desktop tests, require host-built rng2cpp.
  - devtools + libs/odf/writeodf: use host rng2cpp on Android.
  - src/CMakeLists.txt: skip desktop workpackage/portfolio companions and tests.
  - libs/main: no Qt6DBus/DBusAddons, add KoAndroidHooks + XMLGUI .rc QRC,
    add KoApplication::openDocumentUrl(), skip Qt commandline parser, guard
    KDBusService/KCrash-free startup, avoid native-MIME qFatal for plan MIME,
    Android local writable checks, MIME extension fallback, KDirNotify guard.
  - libs/widgets/KoResourcePaths.cpp + all Plan sources: map
    QStandardPaths::GenericDataLocation to AppDataLocation (filesDir).
  - libs/widgetutils/KoFileDialog.cpp: default /storage/emulated/0, Plan MIME
    filter/glob fallback table, default suffix for save dialogs, All files (*).
  - plan CMake: keep libraries/parts/templates/icons/rc installs, skip desktop
    calligraplan executable and drop unused KParts link from calligraplanpart.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path


def msg(text: str) -> None:
    print(f"[patch_calligraplan_core] {text}")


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
        "project(calligraplan VERSION 4.0.1)\n",
        '''project(calligraplan VERSION 4.0.1)

# CALLIGRAPLAN_ANDROID_DEFER
if(ANDROID)
    set(CMAKE_POSITION_INDEPENDENT_CODE ON)
    set(CMAKE_AUTORCC ON)
    add_compile_definitions(QT_NO_DBUS)
    function(calligraplan_android_strip_versions _dir)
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
            calligraplan_android_strip_versions("${_sub}")
        endforeach()
    endfunction()
    cmake_language(DEFER CALL calligraplan_android_strip_versions "${CMAKE_SOURCE_DIR}")
endif()
''',
        "root Android PIC/AUTORCC/QT_NO_DBUS/version-strip deferred hook",
        "# CALLIGRAPLAN_ANDROID_DEFER",
    )

    replace_exact(
        p,
        "include(ECMAddTests)\n",
        '''include(ECMAddTests)

# CALLIGRAPLAN_ANDROID_NO_TESTS
if(ANDROID)
    function(ecm_add_test)
    endfunction()
    function(ecm_add_tests)
    endfunction()
endif()
''',
        "root no-op ecm_add_test macros",
        "# CALLIGRAPLAN_ANDROID_NO_TESTS",
    )

    replace_exact(
        p,
        '''find_package(KF6 ${KF_MIN_VERSION} REQUIRED
    COMPONENTS
        Archive
#             Codecs
#             Completion
        Config
        ConfigWidgets
        CoreAddons
        DBusAddons
        GuiAddons
        I18n
        IconThemes
        ItemViews
        ItemModels
        JobWidgets
        KIO
        Notifications
#             NotifyConfig
        Parts
        Sonnet
        TextWidgets
        WidgetsAddons
        WindowSystem
        XmlGui
#         Kross
)
''',
        '''# CALLIGRAPLAN_ANDROID_KF6_COMPONENTS
if(ANDROID)
    find_package(KF6 ${KF_MIN_VERSION} REQUIRED
        COMPONENTS
            Archive
            Config
            ConfigWidgets
            CoreAddons
            GuiAddons
            I18n
            IconThemes
            ItemViews
            ItemModels
            JobWidgets
            KIO
            Notifications
            Sonnet
            TextWidgets
            WidgetsAddons
            WindowSystem
            XmlGui
    )
else()
    find_package(KF6 ${KF_MIN_VERSION} REQUIRED
        COMPONENTS
            Archive
#             Codecs
#             Completion
            Config
            ConfigWidgets
            CoreAddons
            DBusAddons
            GuiAddons
            I18n
            IconThemes
            ItemViews
            ItemModels
            JobWidgets
            KIO
            Notifications
#             NotifyConfig
            Parts
            Sonnet
            TextWidgets
            WidgetsAddons
            WindowSystem
            XmlGui
#         Kross
    )
endif()
''',
        "root KF6 components",
        "# CALLIGRAPLAN_ANDROID_KF6_COMPONENTS",
    )

    replace_exact(
        p,
        '''find_package(Qt6 ${REQUIRED_QT_VERSION} REQUIRED
    COMPONENTS
        Core
        Gui
        PrintSupport
        Test
        Widgets
        Xml
)
''',
        '''# CALLIGRAPLAN_ANDROID_QT6_COMPONENTS
if(ANDROID)
    find_package(Qt6 ${REQUIRED_QT_VERSION} REQUIRED
        COMPONENTS
            Core
            Gui
            PrintSupport
            Widgets
            Xml
    )
else()
    find_package(Qt6 ${REQUIRED_QT_VERSION} REQUIRED
        COMPONENTS
            Core
            Gui
            PrintSupport
            Test
            Widgets
            Xml
    )
endif()
''',
        "root Qt6 components",
        "# CALLIGRAPLAN_ANDROID_QT6_COMPONENTS",
    )

    replace_exact(
        p,
        '''macro_optional_find_package(SharedMimeInfo 1.3)
set_package_properties(SharedMimeInfo PROPERTIES
    PURPOSE "Required by Calligra Plan Portfolio Manager and Import/Export filters."
    TYPE REQUIRED
)
''',
        '''# CALLIGRAPLAN_ANDROID_SHAREDMIME
macro_optional_find_package(SharedMimeInfo 1.3)
set_package_properties(SharedMimeInfo PROPERTIES
    PURPOSE "Required by Calligra Plan Portfolio Manager and Import/Export filters."
    TYPE OPTIONAL
)
''',
        "root SharedMimeInfo optional",
        "# CALLIGRAPLAN_ANDROID_SHAREDMIME",
    )

    replace_exact(
        p,
        '''macro_optional_find_package(KF6DocTools ${KF_MIN_VERSION} QUIET)
set_package_properties(KF6DocTools PROPERTIES
    DESCRIPTION "Library to generate offline documentation"
    URL "https://www.kde.org/"
    TYPE REQUIRED
)
''',
        '''# CALLIGRAPLAN_ANDROID_DOCTOOLS
macro_optional_find_package(KF6DocTools ${KF_MIN_VERSION} QUIET)
set_package_properties(KF6DocTools PROPERTIES
    DESCRIPTION "Library to generate offline documentation"
    URL "https://www.kde.org/"
    TYPE OPTIONAL
)
''',
        "root KF6DocTools optional",
        "# CALLIGRAPLAN_ANDROID_DOCTOOLS",
    )

    replace_exact(
        p,
        "find_package(Perl REQUIRED)\n",
        '''# CALLIGRAPLAN_ANDROID_PERL
if(ANDROID)
    find_package(Perl)
else()
    find_package(Perl REQUIRED)
endif()
''',
        "root Perl optional on Android",
        "# CALLIGRAPLAN_ANDROID_PERL",
    )

    replace_exact(
        p,
        '''add_subdirectory(src)
add_subdirectory(devtools)
add_subdirectory(data)

ki18n_install(po)
if(KF6DocTools_FOUND)
    add_subdirectory(doc)
    kdoctools_install(po)
endif()
''',
        '''# CALLIGRAPLAN_ANDROID_SKIP_TOOLING
if(ANDROID AND NOT CALLIGRAPLAN_ANDROID_RNG2CPP_HOST)
    message(FATAL_ERROR "CALLIGRAPLAN_ANDROID_RNG2CPP_HOST must point to a host-built rng2cpp")
endif()
add_subdirectory(src)
add_subdirectory(devtools)
add_subdirectory(data)

if(NOT ANDROID)
    ki18n_install(po)
    if(KF6DocTools_FOUND)
        add_subdirectory(doc)
        kdoctools_install(po)
    endif()
endif()
''',
        "root rng2cpp check and skip doc/translations",
        "# CALLIGRAPLAN_ANDROID_SKIP_TOOLING",
    )


def patch_subdir_cmake(root: Path) -> None:
    replace_exact(
        root / "devtools/CMakeLists.txt",
        "add_subdirectory(rng2cpp)\n",
        '''# CALLIGRAPLAN_ANDROID_HOST_RNG2CPP
if(NOT ANDROID)
    add_subdirectory(rng2cpp)
endif()
''',
        "devtools rng2cpp Android skip",
        "# CALLIGRAPLAN_ANDROID_HOST_RNG2CPP",
    )

    write_file = root / "src/libs/odf/writeodf/CMakeLists.txt"
    text = write_file.read_text(encoding="utf-8")
    if "# CALLIGRAPLAN_ANDROID_WRITEODF" not in text:
        old = '''set(RNGFILE ${RNG_SOURCE_DIR}/OpenDocument-v1.2-cs01-schema-calligra.rng)
set(RNGHEADERDIR ${CMAKE_CURRENT_BINARY_DIR})

#message(STATUS "RNG 'plan_rng2cpp' custom command: ${RNGFILE} to ${RNGHEADERDIR}")
add_custom_command(
    OUTPUT ${RNGHEADERDIR}/writeodf.h
    COMMAND plan_rng2cpp
    ARGS ${RNGFILE} ${RNGHEADERDIR}
    DEPENDS plan_rng2cpp ${RNGFILE}
    WORKING_DIRECTORY ${RNGHEADERDIR}
)
add_custom_target(plan_writeodf.h-target DEPENDS writeodf.h)
'''
        new = '''# CALLIGRAPLAN_ANDROID_WRITEODF
set(RNGFILE ${RNG_SOURCE_DIR}/OpenDocument-v1.2-cs01-schema-calligra.rng)
set(RNGHEADERDIR ${CMAKE_CURRENT_BINARY_DIR})
file(MAKE_DIRECTORY ${RNGHEADERDIR})
if(ANDROID)
    add_custom_command(
        OUTPUT ${RNGHEADERDIR}/writeodf.h
        COMMAND ${CALLIGRAPLAN_ANDROID_RNG2CPP_HOST}
        ARGS ${RNGFILE} ${RNGHEADERDIR}
        DEPENDS ${CALLIGRAPLAN_ANDROID_RNG2CPP_HOST} ${RNGFILE}
        WORKING_DIRECTORY ${RNGHEADERDIR}
    )
else()
    add_custom_command(
        OUTPUT ${RNGHEADERDIR}/writeodf.h
        COMMAND plan_rng2cpp
        ARGS ${RNGFILE} ${RNGHEADERDIR}
        DEPENDS plan_rng2cpp ${RNGFILE}
        WORKING_DIRECTORY ${RNGHEADERDIR}
    )
endif()
add_custom_target(plan_writeodf.h-target DEPENDS writeodf.h)
'''
        if old not in text:
            raise SystemExit("ERROR: plan writeodf CMake anchor not found")
        write_file.write_text(text.replace(old, new, 1), encoding="utf-8")
        msg("patched writeodf host rng2cpp")

    replace_exact(
        root / "src/CMakeLists.txt",
        '''add_subdirectory( plan )
add_subdirectory( workpackage )
add_subdirectory(portfolio)

add_subdirectory(convert)

# FIXME Fix tests on Windows
if (NOT CMAKE_SYSTEM_NAME STREQUAL "Windows")
    add_subdirectory(tests)
endif()
''',
        '''# CALLIGRAPLAN_ANDROID_SUBDIRS
add_subdirectory( plan )
if(NOT ANDROID)
    add_subdirectory( workpackage )
    add_subdirectory(portfolio)
endif()

add_subdirectory(convert)

# FIXME Fix tests on Windows
if (NOT ANDROID AND NOT CMAKE_SYSTEM_NAME STREQUAL "Windows")
    add_subdirectory(tests)
endif()
''',
        "src skip desktop workpackage/portfolio/tests on Android",
        "# CALLIGRAPLAN_ANDROID_SUBDIRS",
    )

    main_cm = root / "src/libs/main/CMakeLists.txt"
    replace_exact(
        main_cm,
        "if( Qt6DBus_FOUND )\n",
        "if( Qt6DBus_FOUND AND NOT ANDROID )\n",
        "main skip Qt6DBus adaptors on Android",
        "if( Qt6DBus_FOUND AND NOT ANDROID )",
    )
    replace_exact(
        main_cm,
        '''add_library(calligraplanmain SHARED  ${komain_LIB_SRCS})
''',
        '''# CALLIGRAPLAN_ANDROID_HOOKS
if(ANDROID)
    list(APPEND komain_LIB_SRCS KoAndroidHooks.cpp)
    list(APPEND komain_LIB_SRCS calligraplan_android_rc.qrc)
endif()

add_library(calligraplanmain SHARED  ${komain_LIB_SRCS})
''',
        "main Android hooks + qrc",
        "# CALLIGRAPLAN_ANDROID_HOOKS",
    )
    replace_exact(
        main_cm,
        '''        KF6::KIOFileWidgets
        KF6::IconThemes
        KF6::IconWidgets
        KF6::DBusAddons
)
''',
        '''        KF6::KIOFileWidgets
        KF6::IconThemes
        KF6::IconWidgets
)
''',
        "main drop KF6::DBusAddons link",
        "KF6::IconWidgets\n)",
    )

    plan_cm = root / "src/plan/CMakeLists.txt"
    replace_exact(
        plan_cm,
        "target_link_libraries(calligraplanpart PUBLIC KF6::Parts KF6::CoreAddons PRIVATE calligraplanprivate)\n",
        "target_link_libraries(calligraplanpart PUBLIC KF6::CoreAddons PRIVATE calligraplanprivate)\n",
        "planpart drop KF6::Parts link",
        "target_link_libraries(calligraplanpart PUBLIC KF6::CoreAddons PRIVATE calligraplanprivate)",
    )
    plan_text = plan_cm.read_text(encoding="utf-8")
    if "# CALLIGRAPLAN_ANDROID_NO_DESKTOP_EXEC" not in plan_text:
        old_exec = '''########### KPlato executable ###############

set(calligraplan_SRCS main.cpp )

file(GLOB ICONS_SRCS "icons/*-apps-calligraplan.*")
ecm_add_app_icon(calligraplan_SRCS ICONS ${ICONS_SRCS})
if(WIN32)
    set(_resourcefile "${CMAKE_CURRENT_BINARY_DIR}/calligraplan_SRCS.rc")
endif()

add_executable( calligraplan ${calligraplan_SRCS})

if (APPLE)
   set(PLAN_VERSION_NUMBER_STRING "${PLAN_STABLE_VERSION_MAJOR}.${PLAN_STABLE_VERSION_MINOR}.${PLAN_VERSION_RELEASE}")
   set_target_properties(calligraplan PROPERTIES MACOSX_BUNDLE_INFO_PLIST ${CMAKE_CURRENT_SOURCE_DIR}/Info.plist.template)
   set_target_properties(calligraplan PROPERTIES MACOSX_BUNDLE_GUI_IDENTIFIER "org.kde.calligraplan")
   set_target_properties(calligraplan PROPERTIES MACOSX_BUNDLE_BUNDLE_NAME "Plan")
   set_target_properties(calligraplan PROPERTIES MACOSX_BUNDLE_ICON_FILE "calligraplan_SRCS.icns")
   set_target_properties(calligraplan PROPERTIES MACOSX_BUNDLE_LONG_VERSION_STRING ${PLAN_VERSION_STRING})
   set_target_properties(calligraplan PROPERTIES MACOSX_BUNDLE_SHORT_VERSION_STRING ${PLAN_VERSION_NUMBER_STRING})
   set_target_properties(calligraplan PROPERTIES MACOSX_BUNDLE_BUNDLE_VERSION ${PLAN_VERSION_NUMBER_STRING})
   set_target_properties(calligraplan PROPERTIES MACOSX_BUNDLE_COPYRIGHT "GNU Public License, V2 or, at your option, any later version.")
endif ()

target_link_libraries(calligraplan calligraplanmain calligraplanprivate)

install(TARGETS calligraplan  ${KDE_INSTALL_TARGETS_DEFAULT_ARGS})
'''
        new_exec = '''########### KPlato executable ###############

# CALLIGRAPLAN_ANDROID_NO_DESKTOP_EXEC
if(NOT ANDROID)
    set(calligraplan_SRCS main.cpp )

    file(GLOB ICONS_SRCS "icons/*-apps-calligraplan.*")
    ecm_add_app_icon(calligraplan_SRCS ICONS ${ICONS_SRCS})
    if(WIN32)
        set(_resourcefile "${CMAKE_CURRENT_BINARY_DIR}/calligraplan_SRCS.rc")
    endif()

    add_executable( calligraplan ${calligraplan_SRCS})

    if (APPLE)
       set(PLAN_VERSION_NUMBER_STRING "${PLAN_STABLE_VERSION_MAJOR}.${PLAN_STABLE_VERSION_MINOR}.${PLAN_VERSION_RELEASE}")
       set_target_properties(calligraplan PROPERTIES MACOSX_BUNDLE_INFO_PLIST ${CMAKE_CURRENT_SOURCE_DIR}/Info.plist.template)
       set_target_properties(calligraplan PROPERTIES MACOSX_BUNDLE_GUI_IDENTIFIER "org.kde.calligraplan")
       set_target_properties(calligraplan PROPERTIES MACOSX_BUNDLE_BUNDLE_NAME "Plan")
       set_target_properties(calligraplan PROPERTIES MACOSX_BUNDLE_ICON_FILE "calligraplan_SRCS.icns")
       set_target_properties(calligraplan PROPERTIES MACOSX_BUNDLE_LONG_VERSION_STRING ${PLAN_VERSION_STRING})
       set_target_properties(calligraplan PROPERTIES MACOSX_BUNDLE_SHORT_VERSION_STRING ${PLAN_VERSION_NUMBER_STRING})
       set_target_properties(calligraplan PROPERTIES MACOSX_BUNDLE_BUNDLE_VERSION ${PLAN_VERSION_NUMBER_STRING})
       set_target_properties(calligraplan PROPERTIES MACOSX_BUNDLE_COPYRIGHT "GNU Public License, V2 or, at your option, any later version.")
    endif ()

    target_link_libraries(calligraplan calligraplanmain calligraplanprivate)

    install(TARGETS calligraplan  ${KDE_INSTALL_TARGETS_DEFAULT_ARGS})
endif()
'''
        if old_exec not in plan_text:
            raise SystemExit("ERROR: plan executable CMake block anchor not found")
        plan_cm.write_text(plan_text.replace(old_exec, new_exec, 1), encoding="utf-8")
        msg("patched plan desktop executable skip")

    replace_exact(
        root / "src/plugins/filters/mpxj/import/CMakeLists.txt",
        "if (SharedMimeInfo_FOUND)\n",
        "if (SharedMimeInfo_FOUND AND NOT ANDROID)\n",
        "mpxj skip update_xdg_mimetypes on Android",
        "if (SharedMimeInfo_FOUND AND NOT ANDROID)",
    )


def patch_libs_main(root: Path) -> None:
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
    write_if_changed(root / "src/libs/main/KoAndroidHooks.h", hooks_h)
    write_if_changed(root / "src/libs/main/KoAndroidHooks.cpp", hooks_cpp)
    msg("wrote KoAndroidHooks.h/.cpp")

    # Construct XMLGUI resource bundle from all Plan main/view .rc files.
    qrc_dir = root / "src/libs/main"
    rc_files: list[Path] = []
    plan_dir = root / "src/plan"
    if plan_dir.is_dir():
        rc_files.extend(sorted(plan_dir.glob("*.rc")))
    ui_dir = root / "src/libs/ui"
    if ui_dir.is_dir():
        rc_files.extend(sorted(ui_dir.rglob("*.rc")))
    seen_aliases: set[str] = set()
    entries: list[str] = []
    for rc in rc_files:
        alias = rc.name
        if alias in seen_aliases:
            # Keep directory-qualified alias if two rc files share a basename.
            alias = rc.relative_to(root / "src/libs/ui").as_posix()
        seen_aliases.add(alias)
        rel = os.path.relpath(rc, qrc_dir).replace(os.sep, "/")
        entries.append(f'        <file alias="{alias}">{rel}</file>')
    qrc = (
        '<!DOCTYPE RCC>\n'
        '<RCC version="1.0">\n'
        '    <qresource prefix="/kxmlgui5/calligraplan">\n'
        + "\n".join(entries)
        + "\n    </qresource>\n"
        "</RCC>\n"
    )
    write_if_changed(qrc_dir / "calligraplan_android_rc.qrc", qrc)
    msg(f"wrote calligraplan_android_rc.qrc ({len(entries)} entries)")

    # KoApplication.h: openDocumentUrl declaration.
    replace_exact(
        root / "src/libs/main/KoApplication.h",
        "class QWidget;\nclass QDir;\n",
        "class QWidget;\nclass QDir;\nclass QUrl;\n",
        "KoApplication.h forward declare QUrl",
        "class QUrl;",
    )
    replace_exact(
        root / "src/libs/main/KoApplication.h",
        "    QList<KoPart*> partList() const;\n",
        '''    QList<KoPart*> partList() const;

    // CALLIGRAPLAN_ANDROID_OPEN_URL
    bool openDocumentUrl(const QUrl &url);
''',
        "KoApplication.h openDocumentUrl decl",
        "CALLIGRAPLAN_ANDROID_OPEN_URL",
    )

    app_cpp = root / "src/libs/main/KoApplication.cpp"
    replace_exact(
        app_cpp,
        "#include <KDBusService>\n",
        "#ifndef Q_OS_ANDROID\n#include <KDBusService>\n#endif\n",
        "KoApplication.cpp KDBusService include guard",
        "#ifndef Q_OS_ANDROID\n#include <KDBusService>",
    )
    replace_exact(
        app_cpp,
        '''    parser.process(*this);

    aboutData.processCommandLine(&parser);

    const QStringList fileUrls = parser.positionalArguments();
''',
        '''    // CALLIGRAPLAN_ANDROID_NO_CMDLINE
#ifndef Q_OS_ANDROID
    parser.process(*this);

    aboutData.processCommandLine(&parser);
#endif

#ifdef Q_OS_ANDROID
    const QStringList fileUrls;
#else
    const QStringList fileUrls = parser.positionalArguments();
#endif
''',
        "KoApplication.cpp skip parser.process on Android",
        "// CALLIGRAPLAN_ANDROID_NO_CMDLINE",
    )
    replace_exact(
        app_cpp,
        '''        QMimeType mimeType = QMimeDatabase().mimeTypeForName(QString::fromLatin1(d->nativeMimeType));
        if (!mimeType.isValid()) {
            qFatal("It seems your installation is broken/incomplete because we failed to load the native mimetype \\"%s\\".", d->nativeMimeType.constData());
        }
        QStringList filters;
        filters << QStringLiteral(".%1-%2-%3-autosave%4").arg(applicationName()).arg(QLatin1Char('*')).arg(QLatin1Char('*')).arg(mimeType.preferredSuffix());
''',
        '''        QMimeType mimeType = QMimeDatabase().mimeTypeForName(QString::fromLatin1(d->nativeMimeType));
#ifdef Q_OS_ANDROID
        // CALLIGRAPLAN_ANDROID_AUTOSAVE_MIME
        const QString nativeSuffix = (mimeType.isValid() && !mimeType.preferredSuffix().isEmpty())
            ? mimeType.preferredSuffix() : QStringLiteral("plan");
#else
        if (!mimeType.isValid()) {
            qFatal("It seems your installation is broken/incomplete because we failed to load the native mimetype \\"%s\\".", d->nativeMimeType.constData());
        }
        const QString nativeSuffix = mimeType.preferredSuffix();
#endif
        QStringList filters;
        filters << QStringLiteral(".%1-%2-%3-autosave%4").arg(applicationName()).arg(QLatin1Char('*')).arg(QLatin1Char('*')).arg(nativeSuffix);
''',
        "KoApplication.cpp autosave MIME fallback",
        "// CALLIGRAPLAN_ANDROID_AUTOSAVE_MIME",
    )
    replace_exact(
        app_cpp,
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
    KoPart *part = getPart(applicationName(), QString::fromLatin1(d->nativeMimeType));
    if (!part) {
        return false;
    }
    KoMainWindow *mw = part->createMainWindow();
    if (!mw) {
        return false;
    }
    mw->show();
    part->addMainWindow(mw);
    return mw->openDocument(url);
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
    mw_h = root / "src/libs/main/KoMainWindow.h"
    replace_exact(
        mw_h,
        "class QPrinter;\n",
        "class QPrinter;\nclass QShowEvent;\n",
        "KoMainWindow.h forward declare QShowEvent",
        "class QShowEvent;",
    )
    replace_exact(
        mw_h,
        '''    void closeEvent(QCloseEvent * e) override;
    void resizeEvent(QResizeEvent * e) override;
''',
        '''    void closeEvent(QCloseEvent * e) override;
    void resizeEvent(QResizeEvent * e) override;
    void showEvent(QShowEvent * e) override;
''',
        "KoMainWindow.h showEvent declaration",
        "void showEvent(QShowEvent * e) override;",
    )

    mw_cpp = root / "src/libs/main/KoMainWindow.cpp"
    replace_exact(
        mw_cpp,
        '#include "KoApplication.h"\n',
        '#include "KoApplication.h"\n#include "KoAndroidHooks.h"\n',
        "KoMainWindow.cpp include KoAndroidHooks",
        '#include "KoAndroidHooks.h"',
    )
    replace_exact(
        mw_cpp,
        "#include <KFileItem>\n",
        "#include <KFileItem>\n#include <QFileInfo>\n#include <QShowEvent>\n",
        "KoMainWindow.cpp QFileInfo/QShowEvent includes",
        "#include <QFileInfo>\n#include <QShowEvent>",
    )
    replace_exact(
        mw_cpp,
        '''    if (!KIO::NetAccess::exists(url, KIO::NetAccess::SourceSide, nullptr)) {
        KMessageBox::error(nullptr, i18n("The file %1 does not exist.", url.url()));
        d->recent->removeUrl(url); //remove the file from the recent-opened-file-list
        saveRecentFiles();
        return false;
    }
''',
        '''#ifdef Q_OS_ANDROID
    // CALLIGRAPLAN_ANDROID_OPEN_EXISTS_1
    const bool exists = url.isLocalFile() ? QFileInfo::exists(url.toLocalFile())
                                          : KIO::NetAccess::exists(url, KIO::NetAccess::SourceSide, nullptr);
#else
    const bool exists = KIO::NetAccess::exists(url, KIO::NetAccess::SourceSide, nullptr);
#endif
    if (!exists) {
        KMessageBox::error(nullptr, i18n("The file %1 does not exist.", url.url()));
        d->recent->removeUrl(url); //remove the file from the recent-opened-file-list
        saveRecentFiles();
        return false;
    }
''',
        "KoMainWindow.cpp openDocument Android local exists fast path",
        "CALLIGRAPLAN_ANDROID_OPEN_EXISTS_1",
    )
    replace_exact(
        mw_cpp,
        '''    if (!KIO::NetAccess::exists(url, KIO::NetAccess::SourceSide, nullptr)) {
        newdoc->initEmpty(); //create an empty document
''',
        '''#ifdef Q_OS_ANDROID
    // CALLIGRAPLAN_ANDROID_OPEN_EXISTS_2
    const bool exists = url.isLocalFile() ? QFileInfo::exists(url.toLocalFile())
                                          : KIO::NetAccess::exists(url, KIO::NetAccess::SourceSide, nullptr);
#else
    const bool exists = KIO::NetAccess::exists(url, KIO::NetAccess::SourceSide, nullptr);
#endif
    if (!exists) {
        newdoc->initEmpty(); //create an empty document
''',
        "KoMainWindow.cpp openDocument(part,url) Android local exists fast path",
        "CALLIGRAPLAN_ANDROID_OPEN_EXISTS_2",
    )
    replace_exact(
        mw_cpp,
        '''    guiFactory()->addClient(this);
}

// PartManager
''',
        '''    guiFactory()->addClient(this);
#ifdef Q_OS_ANDROID
    KoAndroidHooks::notifyMainWindowShown(this);
#endif
}

// PartManager
''',
        "KoMainWindow.cpp notify after createMainwindowGUI",
        '''    guiFactory()->addClient(this);
#ifdef Q_OS_ANDROID
    KoAndroidHooks::notifyMainWindowShown(this);
#endif
}

// PartManager''',
    )
    replace_exact(
        mw_cpp,
        '''    if (d->activeView) {
        d->activeView->guiActivateEvent(true);
    }
}

void KoMainWindow::slotWidgetDestroyed()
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

void KoMainWindow::slotWidgetDestroyed()
''',
        "KoMainWindow.cpp showEvent + setActivePart notify",
        "void KoMainWindow::showEvent(QShowEvent *event)",
    )
    replace_exact(
        mw_cpp,
        '''    KFileItem file(url, QLatin1String(newdoc->mimeType()), KFileItem::Unknown);
    if (!file.isWritable()) {
        newdoc->setReadWrite(false);
    }
''',
        '''    // CALLIGRAPLAN_ANDROID_FILEITEM_WRITABLE
#ifdef Q_OS_ANDROID
    if (url.isLocalFile()) {
        if (!QFileInfo(url.toLocalFile()).isWritable()) {
            newdoc->setReadWrite(false);
        }
    }
#else
    KFileItem file(url, QLatin1String(newdoc->mimeType()), KFileItem::Unknown);
    if (!file.isWritable()) {
        newdoc->setReadWrite(false);
    }
#endif
''',
        "KoMainWindow.cpp KFileItem writable",
        "CALLIGRAPLAN_ANDROID_FILEITEM_WRITABLE",
    )
    replace_exact(
        mw_cpp,
        '''            QString ext = mime.preferredSuffix();
''',
        '''#ifdef Q_OS_ANDROID
            // CALLIGRAPLAN_ANDROID_SAVE_EXT
            QString ext = (mime.isValid() && !mime.isDefault() && !mime.preferredSuffix().isEmpty())
                ? mime.preferredSuffix()
                : (QString::fromLatin1(_native_format) == QLatin1String("application/x-vnd.kde.plan") ? QStringLiteral("plan") : QString());
#else
            QString ext = mime.preferredSuffix();
#endif
''',
        "KoMainWindow.cpp save as extension fallback",
        "CALLIGRAPLAN_ANDROID_SAVE_EXT",
    )
    replace_exact(
        mw_cpp,
        '''            QByteArray outputFormat = _native_format;

            if (!specialOutputFlag) {
                QMimeType mime = QMimeDatabase().mimeTypeForUrl(newURL);
                outputFormat = mime.name().toLatin1();
            }
''',
        '''            QByteArray outputFormat = _native_format;

            if (!specialOutputFlag) {
                QMimeType mime = QMimeDatabase().mimeTypeForUrl(newURL);
                outputFormat = mime.name().toLatin1();
#ifdef Q_OS_ANDROID
                // CALLIGRAPLAN_ANDROID_SAVE_MIME
                if (!mime.isValid() || mime.isDefault() || outputFormat == QByteArrayLiteral("application/octet-stream")) {
                    const QString fn = newURL.fileName().toLower();
                    if (fn.endsWith(QLatin1String(".plan"))) {
                        outputFormat = QByteArrayLiteral("application/x-vnd.kde.plan");
                    } else if (fn.endsWith(QLatin1String(".kplato"))) {
                        outputFormat = QByteArrayLiteral("application/x-vnd.kde.kplato");
                    } else if (fn.endsWith(QLatin1String(".planner"))) {
                        outputFormat = QByteArrayLiteral("application/x-planner");
                    } else {
                        outputFormat = _native_format;
                    }
                }
#endif
            }
''',
        "KoMainWindow.cpp save output MIME fallback",
        "CALLIGRAPLAN_ANDROID_SAVE_MIME",
    )

    doc_cpp = root / "src/libs/main/KoDocument.cpp"
    replace_exact(
        doc_cpp,
        '''#define HAVE_KDIRNOTIFY __has_include(<KDirNotify>)
#if HAVE_KDIRNOTIFY
#include <KDirNotify>
#endif
''',
        '''#define HAVE_KDIRNOTIFY __has_include(<KDirNotify>)
#if HAVE_KDIRNOTIFY && !defined(Q_OS_ANDROID)
#include <KDirNotify>
#endif
''',
        "KoDocument.cpp KDirNotify include guard",
        "#if HAVE_KDIRNOTIFY && !defined(Q_OS_ANDROID)",
    )
    replace_exact(
        doc_cpp,
        '''#if HAVE_KDIRNOTIFY
            ::org::kde::KDirNotify::emitFilesAdded(QUrl::fromLocalFile(m_url.adjusted(QUrl::RemoveFilename|QUrl::StripTrailingSlash).path()));
#endif
''',
        '''#if HAVE_KDIRNOTIFY && !defined(Q_OS_ANDROID)
            ::org::kde::KDirNotify::emitFilesAdded(QUrl::fromLocalFile(m_url.adjusted(QUrl::RemoveFilename|QUrl::StripTrailingSlash).path()));
#endif
''',
        "KoDocument.cpp KDirNotify call guard",
        "#if HAVE_KDIRNOTIFY && !defined(Q_OS_ANDROID)\n            ::org::kde::KDirNotify",
    )
    replace_exact(
        doc_cpp,
        '''        // Detect readonly local-files; remote files are assumed to be writable, unless we add a KIO::stat here (async).
        KFileItem file(url, QString::fromLatin1(mimeType()), KFileItem::Unknown);
        setReadWrite(file.isWritable());
''',
        '''        // Detect readonly local-files; remote files are assumed to be writable, unless we add a KIO::stat here (async).
#ifdef Q_OS_ANDROID
        // CALLIGRAPLAN_ANDROID_DOC_WRITABLE
        setReadWrite(url.isLocalFile() ? QFileInfo(url.toLocalFile()).isWritable() : true);
#else
        KFileItem file(url, QString::fromLatin1(mimeType()), KFileItem::Unknown);
        setReadWrite(file.isWritable());
#endif
''',
        "KoDocument.cpp read-only writable check",
        "CALLIGRAPLAN_ANDROID_DOC_WRITABLE",
    )
    replace_exact(
        doc_cpp,
        '''    QMimeType mime = QMimeDatabase().mimeTypeForName(QString::fromLatin1(nativeFormatMimeType()));
    if (! mime.isValid()) {
        qFatal("It seems your installation is broken/incomplete because we failed to load the native mimetype \\"%s\\".", nativeFormatMimeType().constData());
    }
    const QString extension = mime.preferredSuffix();
''',
        '''    QMimeType mime = QMimeDatabase().mimeTypeForName(QString::fromLatin1(nativeFormatMimeType()));
#ifdef Q_OS_ANDROID
    // CALLIGRAPLAN_ANDROID_AUTOSAVE_SUFFIX
    const QString extension = (mime.isValid() && !mime.preferredSuffix().isEmpty()) ? mime.preferredSuffix() : QStringLiteral("plan");
#else
    if (! mime.isValid()) {
        qFatal("It seems your installation is broken/incomplete because we failed to load the native mimetype \\"%s\\".", nativeFormatMimeType().constData());
    }
    const QString extension = mime.preferredSuffix();
#endif
''',
        "KoDocument.cpp autosave suffix fallback",
        "CALLIGRAPLAN_ANDROID_AUTOSAVE_SUFFIX",
    )
    replace_exact(
        doc_cpp,
        '''    if (typeName.isEmpty()) {
        typeName = QMimeDatabase().mimeTypeForUrl(u).name();
    }

    // for images, always check content.
''',
        '''    if (typeName.isEmpty()) {
        typeName = QMimeDatabase().mimeTypeForUrl(u).name();
    }

#ifdef Q_OS_ANDROID
    // CALLIGRAPLAN_ANDROID_MIME_FALLBACK
    if (typeName.isEmpty() || typeName == QLatin1String("application/octet-stream") || typeName == QLatin1String("application/zip")) {
        const QString fnLower = u.fileName().toLower();
        if (fnLower.endsWith(QLatin1String(".plan")) || fnLower.endsWith(QLatin1String(".plant"))) {
            typeName = QStringLiteral("application/x-vnd.kde.plan");
        } else if (fnLower.endsWith(QLatin1String(".kplato"))) {
            typeName = QStringLiteral("application/x-vnd.kde.kplato");
        } else if (fnLower.endsWith(QLatin1String(".planner"))) {
            typeName = QStringLiteral("application/x-planner");
        } else if (fnLower.endsWith(QLatin1String(".mpp"))) {
            typeName = QStringLiteral("application/vnd.ms-project");
        } else if (fnLower.endsWith(QLatin1String(".pod"))) {
            typeName = QStringLiteral("application/x-projectlibre");
        } else if (fnLower.endsWith(QLatin1String(".gan"))) {
            typeName = QStringLiteral("application/x-ganttproject");
        }
    }
#endif

    // for images, always check content.
''',
        "KoDocument.cpp Android MIME extension fallback",
        "CALLIGRAPLAN_ANDROID_MIME_FALLBACK",
    )

    # KoFileDialog.cpp: Android default dir, MIME/glob fallback, suffix, All files (*).
    fd = root / "src/libs/widgetutils/KoFileDialog.cpp"
    replace_exact(
        fd,
        '''KoFileDialog::KoFileDialog(QWidget *parent,
                           KoFileDialog::DialogType type,
                           const QString &dialogName)
    : d(new Private(parent, type, QString(), getUsedDir(dialogName).toString(QUrl::FullyEncoded), dialogName))
{
}
''',
        '''// CALLIGRAPLAN_ANDROID_FILEDIALOG_CONSTRUCTOR
KoFileDialog::KoFileDialog(QWidget *parent,
                           KoFileDialog::DialogType type,
                           const QString &dialogName)
#ifdef Q_OS_ANDROID
    : d(new Private(parent, type, QString(), QStringLiteral("/storage/emulated/0"), dialogName))
#else
    : d(new Private(parent, type, QString(), getUsedDir(dialogName).toString(QUrl::FullyEncoded), dialogName))
#endif
{
}
''',
        "KoFileDialog.cpp Android default dir",
        "CALLIGRAPLAN_ANDROID_FILEDIALOG_CONSTRUCTOR",
    )
    replace_exact(
        fd,
        '''void KoFileDialog::setDefaultDir(const QString &defaultDir, bool override)
{
    if (override || d->defaultDirectory.isEmpty()) {
''',
        '''void KoFileDialog::setDefaultDir(const QString &defaultDir, bool override)
{
    // CALLIGRAPLAN_ANDROID_FILEDIALOG_DEFAULTDIR
#ifdef Q_OS_ANDROID
    if (!override && d->defaultDirectory == QLatin1String("/storage/emulated/0")) {
        return;
    }
#endif
    if (override || d->defaultDirectory.isEmpty()) {
''',
        "KoFileDialog.cpp keep /storage/emulated/0 default",
        "CALLIGRAPLAN_ANDROID_FILEDIALOG_DEFAULTDIR",
    )
    replace_exact(
        fd,
        '''    d->fileDialog->setNameFilters(d->filterList);
    if (!d->defaultFilter.isEmpty()) {
''',
        '''    d->fileDialog->setNameFilters(d->filterList);
#ifdef Q_OS_ANDROID
    // CALLIGRAPLAN_ANDROID_DEFAULT_SUFFIX
    if (d->type == SaveFile && !d->filterList.isEmpty()) {
        QString suffix;
        const QStringList candidates = { d->defaultFilter, d->filterList.first() };
        for (const QString &filter : candidates) {
            const int star = filter.indexOf(QStringLiteral("*."));
            if (star >= 0) {
                int end = star + 2;
                while (end < filter.size()
                       && (filter.at(end).isLetterOrNumber()
                           || filter.at(end) == QLatin1Char('_')
                           || filter.at(end) == QLatin1Char('-'))) {
                    ++end;
                }
                if (end > star + 2) {
                    suffix = filter.mid(star + 2, end - (star + 2));
                    break;
                }
            }
        }
        if (!suffix.isEmpty()) {
            d->fileDialog->setDefaultSuffix(suffix);
        }
    }
#endif
    if (!d->defaultFilter.isEmpty()) {
''',
        "KoFileDialog.cpp default suffix for Android save dialog",
        "CALLIGRAPLAN_ANDROID_DEFAULT_SUFFIX",
    )
    replace_exact(
        fd,
        '''const QStringList KoFileDialog::getFilterStringListFromMime(const QStringList &mimeList,
                                                            bool withAllSupportedEntry)
{
    QStringList mimeSeen;
''',
        '''const QStringList KoFileDialog::getFilterStringListFromMime(const QStringList &mimeList,
                                                            bool withAllSupportedEntry)
{
    QStringList mimeSeen;
#ifdef Q_OS_ANDROID
    // CALLIGRAPLAN_ANDROID_MIME_FILTER_FALLBACK
    struct PlanAndroidMimeFilter { const char *mime; const char *label; const char *glob; };
    static const PlanAndroidMimeFilter kPlanAndroidMimeFilters[] = {
        {"application/x-vnd.kde.plan", "Plan Project", "*.plan"},
        {"application/x-vnd.kde.kplato", "KPlato Project", "*.kplato"},
        {"application/x-planner", "Planner Project", "*.planner"},
        {"application/vnd.ms-project", "MS Project", "*.mpp"},
        {"application/x-ms-project-db", "MS Project Database", "*.mpd"},
        {"application/x-project", "MS Project Exchange", "*.mpx *.mspdi"},
        {"application/x-project-template", "MS Project Template", "*.mpt"},
        {"application/x-mspdi", "MS Project mspdi", "*.xml"},
        {"application/x-ganttproject", "GanttProject", "*.gan"},
        {"application/x-projectlibre", "ProjectLibre", "*.pod"},
        {"application/x-primavera-xer", "Primavera XER", "*.xer"},
        {"application/x-primavera-pmxml", "Primavera PMXML", "*.pmxml"},
        {"application/x-asta", "Asta", "*.pp"},
        {"application/x-fasttrack", "FastTrack", "*.fts"},
        {"application/x-phoenix", "Phoenix", "*.ppx"},
        {"application/x-conceptdraw-cdpx", "ConceptDraw CDPX", "*.cdpx"},
        {"application/x-conceptdraw-cdpz", "ConceptDraw CDPZ", "*.cdpz"},
        {"application/x-conceptdraw-cdptz", "ConceptDraw CDPTZ", "*.cdptz"},
        {"application/x-syncroscheduler", "Synchro Scheduler", "*.sp"},
        {"application/x-ganttdesigner", "Gantt Designer", "*.gnt"},
        {"application/x-projectcommander", "Project Commander", "*.pc"},
        {"application/x-turboproject", "Turbo Project", "*.pep"},
        {"application/x-sdef", "Standard Data Exchange Format", "*.sdef"},
        {"text/calendar", "iCalendar", "*.ics"},
    };
#endif
''',
        "KoFileDialog.cpp Android MIME filter table",
        "CALLIGRAPLAN_ANDROID_MIME_FILTER_FALLBACK",
    )
    replace_exact(
        fd,
        '''        QMimeDatabase db;
        QMimeType mimeType = db.mimeTypeForName(*it);
        if (!mimeType.isValid()) {
            continue;
        }
        if (!mimeSeen.contains(mimeType.name())) {
''',
        '''        QMimeDatabase db;
        QMimeType mimeType = db.mimeTypeForName(*it);
#ifdef Q_OS_ANDROID
        if (!mimeType.isValid() || mimeType.globPatterns().isEmpty()) {
            for (const PlanAndroidMimeFilter &f : kPlanAndroidMimeFilters) {
                if (*it == QLatin1String(f.mime)) {
                    if (!mimeSeen.contains(*it)) {
                        if (withAllSupportedEntry) {
                            if (d->swapExtensionOrder) {
                                ret[0].prepend(QString::fromLatin1(f.glob) + QLatin1Char(' '));
                            } else {
                                ret[0].append(QString::fromLatin1(f.glob) + QLatin1Char(' '));
                            }
                        }
                        ret << QString::fromUtf8(f.label) + QStringLiteral(" (") + QString::fromLatin1(f.glob) + QLatin1Char(')');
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
        if (!mimeSeen.contains(mimeType.name())) {
''',
        "KoFileDialog.cpp Android MIME filter fallback",
        "for (const PlanAndroidMimeFilter &f : kPlanAndroidMimeFilters)",
    )
    replace_exact(
        fd,
        '''    if (withAllSupportedEntry) {
        ret[0] = i18n("All supported formats") + QStringLiteral(" (") + ret[0] + QLatin1Char(')');
    }
    return ret;
}
''',
        '''    if (withAllSupportedEntry) {
        ret[0] = i18n("All supported formats") + QStringLiteral(" (") + ret[0] + QLatin1Char(')');
    }
#ifdef Q_OS_ANDROID
    // CALLIGRAPLAN_ANDROID_ALL_FILES_FILTER
    if (!withAllSupportedEntry || ret.size() > 1) {
        ret << i18n("All files") + QStringLiteral(" (*)");
    }
#endif
    return ret;
}
''',
        "KoFileDialog.cpp Android All files (*) filter",
        "CALLIGRAPLAN_ANDROID_ALL_FILES_FILTER",
    )


def patch_standard_paths(root: Path) -> None:
    """Map QStandardPaths::GenericDataLocation to AppDataLocation (filesDir) on Android."""
    changed = 0
    src = root / "src"
    if not src.is_dir():
        return
    for path in src.rglob("*"):
        if path.suffix not in (".cpp", ".h", ".cc", ".hpp"):
            continue
        text = path.read_text(encoding="utf-8", errors="replace")
        if "QStandardPaths::GenericDataLocation" not in text:
            continue
        new = text.replace("QStandardPaths::GenericDataLocation", "QStandardPaths::AppDataLocation")
        path.write_text(new, encoding="utf-8")
        changed += 1
    msg(f"mapped GenericDataLocation -> AppDataLocation in {changed} source files")


def main() -> None:
    if len(sys.argv) != 2:
        raise SystemExit("Usage: patch_calligraplan_core.py <calligraplan-source-dir>")
    root = Path(sys.argv[1]).resolve()
    if not (root / "CMakeLists.txt").is_file():
        raise SystemExit(f"ERROR: {root} does not look like a Calligra Plan source tree")
    msg(f"patching Calligra Plan source tree at {root}")
    patch_root_cmake(root)
    patch_subdir_cmake(root)
    patch_libs_main(root)
    patch_standard_paths(root)
    msg("done")


if __name__ == "__main__":
    main()
