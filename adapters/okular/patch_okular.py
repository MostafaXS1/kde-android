#!/usr/bin/env python3
"""Idempotent Android integration patches for KDE Okular (27.03.70+).

Applies minimal, portable changes so Okular's desktop Widgets shell + okularpart
and generator plugins build and run on Android (arm64-v8a / x86_64):
  - Omit desktop-only KF6::Crash and Qt6::Test on Android.
  - Skip docs/gettext install and desktop icons/desktop files on Android.
  - Use unversioned libOkular6Core.so and install okularpart with its Android
    plugin prefix (libplugins_kf6_parts_okularpart.so).
  - Build the `okular` executable with qt_add_executable + Android package dir.
  - Load okularpart from the app native-library directory on Android.
  - Force an in-window QMenuBar (setNativeMenuBar(false)) and attach the shared
    Android Settings toolbar button.
  - Guard KStartupInfo/KWindowInfo on Android.
  - Ensure generator plugin discovery adds the app native-library directory.
  - Disable native QPrintDialog / print preview on Android.
  - Wire shell/main.cpp to okular_android bridge (Breeze Dark icons, PlasmaPopupWM,
    Android Settings dialog, ACTION_VIEW intent delivery).
"""

from pathlib import Path
import sys


def replace_once(text: str, old: str, new: str, label: str) -> str:
    if old not in text:
        raise SystemExit(f"ERROR: anchor not found ({label})")
    if text.count(old) != 1:
        raise SystemExit(f"ERROR: anchor not unique ({label}, count={text.count(old)})")
    return text.replace(old, new, 1)


def write_changed(path: Path, old: str, new: str) -> None:
    if old != new:
        path.write_text(new, encoding="utf-8")


def patch_root_cmake(root: Path) -> None:
    path = root / "CMakeLists.txt"
    text = path.read_text(encoding="utf-8")
    if "OKULAR_ANDROID_ROOT_CMAKE" in text:
        print("CMakeLists.txt: already patched")
        return
    orig = text

    text = replace_once(
        text,
        'if (ANDROID AND (FORCE_NOT_REQUIRED_DEPENDENCIES STREQUAL ""))\n'
        '    set(FORCE_NOT_REQUIRED_DEPENDENCIES "KF6Wallet;KF6DocTools;Qt6Qml;TIFF;LibSpectre;KExiv2Qt6;DjVuLibre;EPub;Discount;")\n'
        'endif()',
        '# OKULAR_ANDROID_ROOT_CMAKE\n'
        'if (ANDROID AND (FORCE_NOT_REQUIRED_DEPENDENCIES STREQUAL ""))\n'
        '    set(FORCE_NOT_REQUIRED_DEPENDENCIES "KF6Wallet;KF6DocTools;Qt6Qml;TIFF;LibSpectre;KExiv2Qt6;DjVuLibre;EPub;Discount;QMobipocket6;QMobiPocket6;")\n'
        'endif()',
        "FORCE_NOT_REQUIRED_DEPENDENCIES default",
    )

    text = replace_once(
        text,
        "find_package(Qt6 ${QT_REQUIRED_VERSION} CONFIG REQUIRED COMPONENTS Core Test Widgets PrintSupport Svg Xml)",
        "if(ANDROID)\n"
        "    find_package(Qt6 ${QT_REQUIRED_VERSION} CONFIG REQUIRED COMPONENTS Core Widgets PrintSupport Svg Xml)\n"
        "else()\n"
        "    find_package(Qt6 ${QT_REQUIRED_VERSION} CONFIG REQUIRED COMPONENTS Core Test Widgets PrintSupport Svg Xml)\n"
        "endif()",
        "Qt6 find_package",
    )

    text = replace_once(
        text,
        """find_package(KF6 ${KF_REQUIRED_VERSION} REQUIRED COMPONENTS
    Archive
    Bookmarks
    Completion
    Config
    ConfigWidgets
    CoreAddons
    Crash
    I18n
    KIO
    ThreadWeaver
    WindowSystem
    XmlGui
    IconThemes
)""",
        """if(ANDROID)
    find_package(KF6 ${KF_REQUIRED_VERSION} REQUIRED COMPONENTS
        Archive
        Bookmarks
        Completion
        Config
        ConfigWidgets
        CoreAddons
        I18n
        KIO
        ThreadWeaver
        WindowSystem
        XmlGui
        IconThemes
    )
else()
    find_package(KF6 ${KF_REQUIRED_VERSION} REQUIRED COMPONENTS
        Archive
        Bookmarks
        Completion
        Config
        ConfigWidgets
        CoreAddons
        Crash
        I18n
        KIO
        ThreadWeaver
        WindowSystem
        XmlGui
        IconThemes
    )
endif()""",
        "KF6 find_package Crash",
    )

    text = replace_once(
        text,
        "if(KF6DocTools_FOUND)\n    add_subdirectory(doc)\nendif()",
        "if(KF6DocTools_FOUND AND NOT ANDROID)\n    add_subdirectory(doc)\nendif()",
        "doc subdirectory",
    )

    text = replace_once(
        text,
        "set_target_properties(okularcore PROPERTIES VERSION 5.0.0 SOVERSION 5 OUTPUT_NAME Okular6Core EXPORT_NAME Core)",
        "if(ANDROID)\n"
        "    # Android: unversioned libOkular6Core.so\n"
        "    set_target_properties(okularcore PROPERTIES OUTPUT_NAME Okular6Core EXPORT_NAME Core)\n"
        "else()\n"
        "    set_target_properties(okularcore PROPERTIES VERSION 5.0.0 SOVERSION 5 OUTPUT_NAME Okular6Core EXPORT_NAME Core)\n"
        "endif()",
        "okularcore target properties",
    )

    text = replace_once(
        text,
        'set_target_properties(okularpart PROPERTIES PREFIX "")',
        'if(ANDROID)\n'
        '    set_target_properties(okularpart PROPERTIES PREFIX "libplugins_kf6_parts_")\n'
        'else()\n'
        '    set_target_properties(okularpart PROPERTIES PREFIX "")\n'
        'endif()',
        "okularpart prefix",
    )

    text = replace_once(
        text,
        "ki18n_install(po)\nif(KF6DocTools_FOUND)\n    kdoctools_install(po)\nendif()",
        "if(NOT ANDROID)\n"
        "    ki18n_install(po)\n"
        "    if(KF6DocTools_FOUND)\n"
        "        kdoctools_install(po)\n"
        "    endif()\n"
        "endif()",
        "ki18n_install",
    )

    write_changed(path, orig, text)
    print("CMakeLists.txt: patched for Android")


def patch_shell_cmake(root: Path) -> None:
    path = root / "shell/CMakeLists.txt"
    text = path.read_text(encoding="utf-8")
    if "OKULAR_ANDROID_SHELL_CMAKE" in text:
        print("shell/CMakeLists.txt: already patched")
        return
    orig = text

    text = replace_once(
        text,
        "ki18n_wrap_ui(okular_SRCS\n    welcomescreen.ui)",
        "# OKULAR_ANDROID_SHELL_CMAKE\n"
        "if(ANDROID)\n"
        "    list(APPEND okular_SRCS android/okular_android_bridge.cpp)\n"
        "endif()\n\n"
        "ki18n_wrap_ui(okular_SRCS\n    welcomescreen.ui)",
        "okular_SRCS bridge source",
    )

    text = replace_once(
        text,
        """file(GLOB ICONS_SRCS "${CMAKE_CURRENT_SOURCE_DIR}/../icons/*-apps-okular.png")
ecm_add_app_icon(okular_SRCS ICONS ${ICONS_SRCS})

add_executable(okular ${okular_SRCS})

target_link_libraries(okular KF6::I18n KF6::Parts KF6::WindowSystem KF6::Crash KF6::IconThemes KF6::KIOGui)""",
        """if(NOT ANDROID)
    file(GLOB ICONS_SRCS "${CMAKE_CURRENT_SOURCE_DIR}/../icons/*-apps-okular.png")
    ecm_add_app_icon(okular_SRCS ICONS ${ICONS_SRCS})
endif()

if(ANDROID)
    qt_add_executable(okular ${okular_SRCS})
    set_target_properties(okular PROPERTIES
        PREFIX "lib"
        OUTPUT_NAME "okular"
        QT_ANDROID_PACKAGE_SOURCE_DIR "${CMAKE_SOURCE_DIR}/android-okular"
        QT_ANDROID_MIN_SDK_VERSION 28
        QT_ANDROID_TARGET_SDK_VERSION 36
    )
    target_link_libraries(okular PRIVATE KF6::I18n KF6::Parts KF6::WindowSystem KF6::IconThemes KF6::KIOGui KF6::Completion KF6::TextWidgets KF6::WidgetsAddons)
else()
    add_executable(okular ${okular_SRCS})
    target_link_libraries(okular KF6::I18n KF6::Parts KF6::WindowSystem KF6::Crash KF6::IconThemes KF6::KIOGui)
endif()""",
        "okular executable target",
    )

    text = replace_once(
        text,
        "install(TARGETS okular ${KDE_INSTALL_TARGETS_DEFAULT_ARGS})",
        "if(NOT ANDROID)\n    install(TARGETS okular ${KDE_INSTALL_TARGETS_DEFAULT_ARGS})\nendif()",
        "okular install target",
    )

    text = replace_once(
        text,
        "install( PROGRAMS org.kde.okular.desktop  DESTINATION  ${KDE_INSTALL_APPDIR} )\n"
        "install( FILES org.kde.okular.appdata.xml DESTINATION  ${KDE_INSTALL_METAINFODIR} )",
        "if(NOT ANDROID)\n"
        "    install( PROGRAMS org.kde.okular.desktop  DESTINATION  ${KDE_INSTALL_APPDIR} )\n"
        "    install( FILES org.kde.okular.appdata.xml DESTINATION  ${KDE_INSTALL_METAINFODIR} )\n"
        "endif()",
        "shell desktop install files",
    )

    write_changed(path, orig, text)
    print("shell/CMakeLists.txt: patched for Android")


def patch_icons_cmake(root: Path) -> None:
    path = root / "icons/CMakeLists.txt"
    text = path.read_text(encoding="utf-8")
    if "NOT ANDROID" in text:
        print("icons/CMakeLists.txt: already patched")
        return
    orig = text
    text = replace_once(
        text,
        'ecm_install_icons( ICONS 128-apps-okular.png  16-apps-okular.png  22-apps-okular.png  32-apps-okular.png  48-apps-okular.png  64-apps-okular.png DESTINATION ${KDE_INSTALL_ICONDIR} THEME hicolor )',
        'if(NOT ANDROID)\n'
        '    ecm_install_icons( ICONS 128-apps-okular.png  16-apps-okular.png  22-apps-okular.png  32-apps-okular.png  48-apps-okular.png  64-apps-okular.png DESTINATION ${KDE_INSTALL_ICONDIR} THEME hicolor )\n'
        'endif()',
        "icons install",
    )
    write_changed(path, orig, text)
    print("icons/CMakeLists.txt: patched for Android")


def patch_shell_main(root: Path) -> None:
    path = root / "shell/main.cpp"
    text = path.read_text(encoding="utf-8")
    if "OKULAR_ANDROID_MAIN_CPP" in text:
        print("shell/main.cpp: already patched")
        return
    orig = text

    text = replace_once(
        text,
        '#include "shell.h"\n\n#include "aboutdata.h"',
        '#include "shell.h"\n\n// OKULAR_ANDROID_MAIN_CPP\n#ifdef Q_OS_ANDROID\n#include "android/okular_android_bridge.h"\n#endif\n\n#include "aboutdata.h"',
        "main.cpp bridge include",
    )

    text = replace_once(
        text,
        "#include <KCrash>\n",
        "#ifndef Q_OS_ANDROID\n#include <KCrash>\n#endif\n",
        "main.cpp KCrash include",
    )

    text = replace_once(
        text,
        "    KAboutData aboutData = okularAboutData();",
        "#ifdef Q_OS_ANDROID\n"
        "    okular_android::setupApplication(app);\n"
        "#endif\n\n"
        "    KAboutData aboutData = okularAboutData();",
        "main.cpp setupApplication",
    )

    text = replace_once(
        text,
        "    KCrash::initialize();",
        "#ifndef Q_OS_ANDROID\n    KCrash::initialize();\n#endif",
        "main.cpp KCrash::initialize",
    )

    text = replace_once(
        text,
        "    parser.process(app);\n    aboutData.processCommandLine(&parser);",
        "#ifndef Q_OS_ANDROID\n    parser.process(app);\n    aboutData.processCommandLine(&parser);\n#endif",
        "main.cpp parser.process",
    )

    text = replace_once(
        text,
        """    // see if we are starting with session management
    if (app.isSessionRestored()) {
        kRestoreMainWindows<Shell>();
    } else {
        // no session.. just start up normally
        QStringList paths;
        for (int i = 0; i < parser.positionalArguments().count(); ++i) {
            paths << parser.positionalArguments().at(i);
        }
        Okular::Status status = Okular::main(paths, ShellUtils::serializeOptions(parser));
        switch (status) {
        case Okular::Error:
            return -1;
        case Okular::AttachedOtherProcess:
            return 0;
        case Okular::Success:
            // Do nothing
            break;
        }
    }""",
        """#ifdef Q_OS_ANDROID
    // Android: no CLI args; documents arrive via OkularActivity ACTION_VIEW intents.
    {
        const QStringList paths;
        const QString serializedOptions = ShellUtils::serializeOptions(false, false, false, false, false, QString(), QString(), QString());
        Okular::Status status = Okular::main(paths, serializedOptions);
        switch (status) {
        case Okular::Error:
            return -1;
        case Okular::AttachedOtherProcess:
            return 0;
        case Okular::Success:
            okular_android::markReady();
            break;
        }
    }
#else
    // see if we are starting with session management
    if (app.isSessionRestored()) {
        kRestoreMainWindows<Shell>();
    } else {
        // no session.. just start up normally
        QStringList paths;
        for (int i = 0; i < parser.positionalArguments().count(); ++i) {
            paths << parser.positionalArguments().at(i);
        }
        Okular::Status status = Okular::main(paths, ShellUtils::serializeOptions(parser));
        switch (status) {
        case Okular::Error:
            return -1;
        case Okular::AttachedOtherProcess:
            return 0;
        case Okular::Success:
            // Do nothing
            break;
        }
    }
#endif""",
        "main.cpp Okular::main block",
    )

    write_changed(path, orig, text)
    print("shell/main.cpp: patched for Android")


def patch_shell_cpp(root: Path) -> None:
    path = root / "shell/shell.cpp"
    text = path.read_text(encoding="utf-8")
    if "OKULAR_ANDROID_SHELL_CPP" in text:
        print("shell/shell.cpp: already patched")
        return
    orig = text

    text = replace_once(
        text,
        '#include "shell.h"\n\n// qt/kde includes',
        '#include "shell.h"\n\n// OKULAR_ANDROID_SHELL_CPP\n#ifdef Q_OS_ANDROID\n#include "android/okular_android_bridge.h"\n#endif\n\n// qt/kde includes',
        "shell.cpp bridge include",
    )

    text = replace_once(
        text,
        "#if !defined(Q_OS_WIN) && !defined(Q_OS_MACOS) && !defined(Q_OS_HAIKU)\n#include <KStartupInfo>\n#include <KWindowInfo>\n#endif",
        "#if !defined(Q_OS_WIN) && !defined(Q_OS_MACOS) && !defined(Q_OS_HAIKU) && !defined(Q_OS_ANDROID)\n#include <KStartupInfo>\n#include <KWindowInfo>\n#endif",
        "shell.cpp KStartupInfo includes",
    )

    text = replace_once(
        text,
        '    const auto result = KPluginFactory::loadFactory(KPluginMetaData(QStringLiteral("kf6/parts/okularpart")));',
        '#ifdef Q_OS_ANDROID\n'
        '    const auto result = KPluginFactory::loadFactory(KPluginMetaData(QCoreApplication::applicationDirPath() + QStringLiteral("/libplugins_kf6_parts_okularpart.so")));\n'
        '#else\n'
        '    const auto result = KPluginFactory::loadFactory(KPluginMetaData(QStringLiteral("kf6/parts/okularpart")));\n'
        '#endif',
        "shell.cpp okularpart load",
    )

    text = replace_once(
        text,
        """        // and integrate the part's GUI with the shell's
        setupGUI(Keys | ToolBar | Save);""",
        """#ifdef Q_OS_ANDROID
        if (QMenuBar *mb = menuBar()) {
            mb->setNativeMenuBar(false);
            mb->show();
        }
#endif
        // and integrate the part's GUI with the shell's
        setupGUI(Keys | ToolBar | Save);
#ifdef Q_OS_ANDROID
        if (QMenuBar *mb = menuBar()) {
            mb->setNativeMenuBar(false);
            mb->show();
        }
        okular_android::attachToolbarButton(this);
#endif""",
        "shell.cpp setupGUI menu bar",
    )

    text = replace_once(
        text,
        """    if (!menuBar()->isNativeMenuBar() && m_showMenuBarAction) {
        m_showMenuBarAction->setChecked(menuBar()->isVisible());
    }

    KParts::MainWindow::showEvent(e);""",
        """#ifdef Q_OS_ANDROID
    okular_android::attachToolbarButton(this);
#endif
    if (!menuBar()->isNativeMenuBar() && m_showMenuBarAction) {
        m_showMenuBarAction->setChecked(menuBar()->isVisible());
    }

    KParts::MainWindow::showEvent(e);""",
        "shell.cpp showEvent",
    )

    text = replace_once(
        text,
        "#if !defined(Q_OS_WIN) && !defined(Q_OS_MACOS) && !defined(Q_OS_HAIKU)\n    const KWindowInfo winfo(window()->effectiveWinId(), NET::WMDesktop);",
        "#if !defined(Q_OS_WIN) && !defined(Q_OS_MACOS) && !defined(Q_OS_HAIKU) && !defined(Q_OS_ANDROID)\n    const KWindowInfo winfo(window()->effectiveWinId(), NET::WMDesktop);",
        "shell.cpp canOpenDocs KWindowInfo",
    )

    text = replace_once(
        text,
        "#if !defined(Q_OS_WIN) && !defined(Q_OS_MACOS) && !defined(Q_OS_HAIKU)\n    if (KWindowSystem::isPlatformWayland()) {",
        "#if !defined(Q_OS_WIN) && !defined(Q_OS_MACOS) && !defined(Q_OS_HAIKU) && !defined(Q_OS_ANDROID)\n    if (KWindowSystem::isPlatformWayland()) {",
        "shell.cpp tryRaise KStartupInfo",
    )

    write_changed(path, orig, text)
    print("shell/shell.cpp: patched for Android")


def patch_part_cpp(root: Path) -> None:
    path = root / "part/part.cpp"
    text = path.read_text(encoding="utf-8")
    if "OKULAR_ANDROID_PART_CPP" in text:
        print("part/part.cpp: already patched")
        return
    orig = text

    text = replace_once(
        text,
        "void Part::slotPrintPreview()\n{\n    if (m_document->pages() == 0) {",
        "// OKULAR_ANDROID_PART_CPP\nvoid Part::slotPrintPreview()\n{\n#ifdef Q_OS_ANDROID\n    KMessageBox::information(widget(), i18n(\"Print preview is not available on Android.\"));\n    return;\n#endif\n    if (m_document->pages() == 0) {",
        "part.cpp slotPrintPreview",
    )

    text = replace_once(
        text,
        "void Part::slotPrint()\n{\n    if (m_document->pages() == 0) {",
        "void Part::slotPrint()\n{\n#ifdef Q_OS_ANDROID\n    KMessageBox::information(widget(), i18n(\"Printing is not available on Android.\"));\n    return;\n#endif\n    if (m_document->pages() == 0) {",
        "part.cpp slotPrint",
    )

    write_changed(path, orig, text)
    print("part/part.cpp: patched for Android")


def patch_document_cpp(root: Path) -> None:
    path = root / "core/document.cpp"
    text = path.read_text(encoding="utf-8")
    if "OKULAR_ANDROID_DOCUMENT_CPP" in text:
        print("core/document.cpp: already patched")
        return
    orig = text

    if "#include <QCoreApplication>" not in text:
        text = replace_once(
            text,
            "#include <QApplication>\n",
            "#include <QApplication>\n#include <QCoreApplication>\n",
            "document.cpp QCoreApplication include",
        )

    text = replace_once(
        text,
        """QList<KPluginMetaData> DocumentPrivate::availableGenerators()
{
    static QList<KPluginMetaData> result;
    if (result.isEmpty()) {
        result = KPluginMetaData::findPlugins(QStringLiteral("okular_generators"));
    }
    return result;
}""",
        """QList<KPluginMetaData> DocumentPrivate::availableGenerators()
{
    // OKULAR_ANDROID_DOCUMENT_CPP
    static QList<KPluginMetaData> result;
    if (result.isEmpty()) {
#ifdef Q_OS_ANDROID
        QCoreApplication::addLibraryPath(QCoreApplication::applicationDirPath());
#endif
        result = KPluginMetaData::findPlugins(QStringLiteral("okular_generators"));
    }
    return result;
}""",
        "document.cpp availableGenerators",
    )

    write_changed(path, orig, text)
    print("core/document.cpp: patched for Android")


def main() -> None:
    if len(sys.argv) != 2:
        raise SystemExit("Usage: patch_okular.py <okular-source-dir>")
    root = Path(sys.argv[1]).resolve()
    if not (root / "CMakeLists.txt").is_file():
        raise SystemExit(f"ERROR: not an Okular source tree: {root}")

    patch_root_cmake(root)
    patch_shell_cmake(root)
    patch_icons_cmake(root)
    patch_shell_main(root)
    patch_shell_cpp(root)
    patch_part_cpp(root)
    patch_document_cpp(root)
    print("Okular Android patches applied successfully.")


if __name__ == "__main__":
    main()
