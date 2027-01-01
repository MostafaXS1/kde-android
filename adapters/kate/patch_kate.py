#!/usr/bin/env python3
"""Idempotent Android integration patches for KDE Kate (27.03.70+):

1. Root CMakeLists.txt:
   - Omit desktop-only KF6::Crash on Android.
   - Omit desktop Intl/libintl binding on Android.
   - Disable QT_LEAN_HEADERS, PCH, docs, and build-time ki18n_install(po) on Android.
2. apps/lib/CMakeLists.txt:
   - Cleanly skip KF6::Crash, KF6UserFeedback, Intl, HAVE_DAEMON, desktop exec_inspect.sh.
   - Install kateprivate unversioned into lib/ on Android.
   - Add android/kate_android_bridge.cpp and android/kate_linux_setup_dialog.cpp to kateprivate.
3. apps/lib/kateapp.cpp:
   - Guard KCrash, KStyleManager (preserve Breeze 6 QStyle), libintl/getuid==0, daemon(),
     and KSignalHandler on Android.
   - Skip desktop session-chooser dialog on Android startup (use anonymous session + Welcome view).
4. apps/lib/katemainwindow.cpp:
   - Guard KStyleManager style config action on Android.
   - Attach "Linux Setup" toolbar button + Settings menu action on Android.
5. apps/lib/hostprocess.cpp & apps/lib/gitprocess.cpp:
   - Route safeExecutableName / startHostProcess through KateAndroidBridge so git, LSP servers,
     formatters, build plugin, external tools, and textfilter execute through TermuxBroker or PRoot.
   - Evaluate gitExecutable dynamically on Android so configuring Linux backend enables git immediately.
6. apps/kate/CMakeLists.txt & apps/kate/main.cpp:
   - Use qt_add_executable(kate ...) with QT_ANDROID_PACKAGE_SOURCE_DIR=android-kate; skip
     SingleApplication, X11 Qt::GuiPrivate, ecm_add_app_icon, desktop installs on Android.
   - Register bundled Breeze Dark .rcc + PlasmaPopupWM on Android; skip DBus & SingleApplication.
   - Call kate_android::onKateReady() after KateApp::init().
7. apps/lib/katepluginmanager.cpp:
   - Strip Android KPluginMetaData native-lib prefix (libplugins_kf6_ktexteditor_) in
     KatePluginInfo::saveName() so defaultPlugins[] matches and standard Kate plugins load.
8. addons/CMakeLists.txt (+ externaltools, latexunicodecompletion):
   - Skip desktop-only plugins on Android cleanly: konsole, kategpgplugin, katesql, gdbplugin,
     acpclient (default off).
   - Keep Qt6Test requirement inside BUILD_TESTING for externaltools/latexunicodecompletion.
"""

from pathlib import Path
import sys


def replace_once(text: str, old: str, new: str, label: str) -> str:
    if old not in text:
        raise SystemExit(f"ERROR: Anchor not found for {label}")
    return text.replace(old, new, 1)


def patch_root_cmake(root: Path) -> None:
    path = root / "CMakeLists.txt"
    text = path.read_text(encoding="utf-8")
    if "KATE_ANDROID_ROOT_CMAKE" in text:
        print("kate root CMakeLists.txt: already patched")
        return

    text = replace_once(
        text,
        """find_package(KF6 ${KF6_DEP_VERSION}
    REQUIRED COMPONENTS
        I18n
        CoreAddons
        GuiAddons
        Crash
        IconThemes
        TextEditor
)""",
        """# KATE_ANDROID_ROOT_CMAKE
if(ANDROID)
    find_package(KF6 ${KF6_DEP_VERSION}
        REQUIRED COMPONENTS
            I18n
            CoreAddons
            GuiAddons
            IconThemes
            TextEditor
    )
else()
    find_package(KF6 ${KF6_DEP_VERSION}
        REQUIRED COMPONENTS
            I18n
            CoreAddons
            GuiAddons
            Crash
            IconThemes
            TextEditor
    )
endif()""",
        "root CMakeLists KF6 components",
    )

    text = replace_once(
        text,
        "if (NOT WIN32 AND NOT HAIKU)\n    find_package(Intl)",
        "if (NOT WIN32 AND NOT HAIKU AND NOT ANDROID)\n    find_package(Intl)",
        "root CMakeLists Intl",
    )

    text = replace_once(
        text,
        'if(KF6_VERSION VERSION_GREATER_EQUAL "6.33.0")\n    add_definitions(-DQT_LEAN_HEADERS=2)\nendif()',
        'if(KF6_VERSION VERSION_GREATER_EQUAL "6.33.0" AND NOT ANDROID)\n    add_definitions(-DQT_LEAN_HEADERS=2)\nendif()',
        "root CMakeLists QT_LEAN_HEADERS",
    )

    text = replace_once(
        text,
        'option(ENABLE_PCH "Enable PCH support" ON)',
        'option(ENABLE_PCH "Enable PCH support" ON)\nif(ANDROID)\n    set(ENABLE_PCH OFF CACHE BOOL "Disable PCH on Android" FORCE)\nendif()',
        "root CMakeLists ENABLE_PCH",
    )

    text = replace_once(
        text,
        "ki18n_install(po)",
        "if(NOT ANDROID)\n    ki18n_install(po)\nendif()",
        "root CMakeLists ki18n_install",
    )

    text = replace_once(
        text,
        'set(ENABLE_DOCS ON CACHE BOOL "Generate documentation.")',
        'if(ANDROID)\n    set(ENABLE_DOCS OFF CACHE BOOL "Generate documentation.")\nelse()\n    set(ENABLE_DOCS ON CACHE BOOL "Generate documentation.")\nendif()',
        "root CMakeLists ENABLE_DOCS",
    )

    path.write_text(text, encoding="utf-8")
    print("kate root CMakeLists.txt: patched")


def patch_lib_cmake(root: Path) -> None:
    path = root / "apps/lib/CMakeLists.txt"
    text = path.read_text(encoding="utf-8")
    if "KATE_ANDROID_LIB_CMAKE" in text:
        print("kate apps/lib/CMakeLists.txt: already patched")
        return

    text = replace_once(
        text,
        "install(TARGETS kateprivate ${KDE_INSTALL_TARGETS_DEFAULT_ARGS} LIBRARY NAMELINK_SKIP)",
        """# KATE_ANDROID_LIB_CMAKE
if(ANDROID)
    install(TARGETS kateprivate LIBRARY DESTINATION lib)
else()
    install(TARGETS kateprivate ${KDE_INSTALL_TARGETS_DEFAULT_ARGS} LIBRARY NAMELINK_SKIP)
endif()""",
        "lib CMakeLists kateprivate install",
    )

    text = replace_once(
        text,
        """find_package(
  KF6 ${KF6_DEP_VERSION}
  QUIET
  REQUIRED
  COMPONENTS
    Crash
    IconThemes
    WindowSystem
    WidgetsAddons
)""",
        """if(ANDROID)
    find_package(
      KF6 ${KF6_DEP_VERSION}
      QUIET
      REQUIRED
      COMPONENTS
        IconThemes
        WindowSystem
        WidgetsAddons
    )
else()
    find_package(
      KF6 ${KF6_DEP_VERSION}
      QUIET
      REQUIRED
      COMPONENTS
        Crash
        IconThemes
        WindowSystem
        WidgetsAddons
    )
endif()""",
        "lib CMakeLists KF6 find_package",
    )

    text = replace_once(
        text,
        """target_link_libraries(
  kateprivate
  PUBLIC
    KF6::CoreAddons
    KF6::Crash
    KF6::I18n
    KF6::IconThemes
    KF6::TextEditor
    KF6::WindowSystem
    KF6::KIOGui
    KF6::KIOWidgets
    KF6::WidgetsAddons
)""",
        """target_link_libraries(
  kateprivate
  PUBLIC
    KF6::CoreAddons
    KF6::I18n
    KF6::IconThemes
    KF6::TextEditor
    KF6::WindowSystem
    KF6::KIOGui
    KF6::KIOWidgets
    KF6::WidgetsAddons
)
if(NOT ANDROID)
    target_link_libraries(kateprivate PUBLIC KF6::Crash)
endif()""",
        "lib CMakeLists target_link_libraries Crash",
    )

    text = replace_once(
        text,
        "if (NOT WIN32 AND NOT HAIKU)\n    target_compile_definitions(kateprivate PRIVATE -DKDE_INSTALL_FULL_LOCALEDIR",
        "if (NOT WIN32 AND NOT HAIKU AND NOT ANDROID)\n    target_compile_definitions(kateprivate PRIVATE -DKDE_INSTALL_FULL_LOCALEDIR",
        "lib CMakeLists Intl block",
    )

    text = replace_once(
        text,
        """# optional KUserFeedback integration
find_package(KF6UserFeedback ${KF6_DEP_VERSION} CONFIG)

if (TARGET KF6::UserFeedbackWidgets)
    target_link_libraries(kateprivate PUBLIC KF6::UserFeedbackWidgets)
    target_compile_definitions(kateprivate PUBLIC -DWITH_KUSERFEEDBACK)
endif()""",
        """# optional KUserFeedback integration (skipped cleanly on Android)
if(NOT ANDROID)
    find_package(KF6UserFeedback ${KF6_DEP_VERSION} CONFIG)
    if (TARGET KF6::UserFeedbackWidgets)
        target_link_libraries(kateprivate PUBLIC KF6::UserFeedbackWidgets)
        target_compile_definitions(kateprivate PUBLIC -DWITH_KUSERFEEDBACK)
    endif()
endif()""",
        "lib CMakeLists KUserFeedback",
    )

    text = replace_once(
        text,
        "check_function_exists(daemon HAVE_DAEMON)\nif(HAVE_DAEMON)\n  target_compile_definitions(kateprivate PRIVATE HAVE_DAEMON)\nendif()",
        "check_function_exists(daemon HAVE_DAEMON)\nif(HAVE_DAEMON AND NOT ANDROID)\n  target_compile_definitions(kateprivate PRIVATE HAVE_DAEMON)\nendif()",
        "lib CMakeLists HAVE_DAEMON",
    )

    text = replace_once(
        text,
        """    exec_io_utils.cpp
    ${LIB_KATE_TIME_SOURCES}
    ${LIB_KATE_EXEC_SOURCES}
)

install(
  PROGRAMS exec_inspect.sh
  TYPE BIN
)""",
        """    exec_io_utils.cpp
    ${LIB_KATE_TIME_SOURCES}
    ${LIB_KATE_EXEC_SOURCES}
)

if(ANDROID)
    target_sources(kateprivate PRIVATE
        android/kate_android_bridge.cpp
        android/kate_linux_setup_dialog.cpp
    )
    target_include_directories(kateprivate PUBLIC "${CMAKE_CURRENT_SOURCE_DIR}/android")
else()
    install(
      PROGRAMS exec_inspect.sh
      TYPE BIN
    )
endif()""",
        "lib CMakeLists android sources + exec_inspect",
    )

    path.write_text(text, encoding="utf-8")
    print("kate apps/lib/CMakeLists.txt: patched")


def patch_kateapp_cpp(root: Path) -> None:
    path = root / "apps/lib/kateapp.cpp"
    text = path.read_text(encoding="utf-8")
    if "KATE_ANDROID_KATEAPP" in text:
        print("kate apps/lib/kateapp.cpp: already patched")
        return

    text = replace_once(
        text,
        "#include <KCrash>",
        "// KATE_ANDROID_KATEAPP\n#ifndef Q_OS_ANDROID\n#include <KCrash>\n#endif",
        "kateapp.cpp KCrash include",
    )

    text = replace_once(
        text,
        "#define HAVE_STYLE_MANAGER __has_include(<KStyleManager>)\n#if HAVE_STYLE_MANAGER\n#include <KStyleManager>\n#endif",
        "#define HAVE_STYLE_MANAGER (__has_include(<KStyleManager>) && !defined(Q_OS_ANDROID))\n#if HAVE_STYLE_MANAGER\n#include <KStyleManager>\n#endif",
        "kateapp.cpp KStyleManager include",
    )

    text = replace_once(
        text,
        "#ifndef Q_OS_WIN\n#include <unistd.h>\n#ifndef Q_OS_HAIKU\n#include <libintl.h>\n#endif\n#endif",
        "#ifndef Q_OS_WIN\n#include <unistd.h>\n#if !defined(Q_OS_HAIKU) && !defined(Q_OS_ANDROID)\n#include <libintl.h>\n#endif\n#endif",
        "kateapp.cpp libintl include",
    )

    text = replace_once(
        text,
        "#if !defined(Q_OS_WIN) && !defined(Q_OS_HAIKU)\n    // Prohibit using sudo",
        "#if !defined(Q_OS_WIN) && !defined(Q_OS_HAIKU) && !defined(Q_OS_ANDROID)\n    // Prohibit using sudo",
        "kateapp.cpp getuid block",
    )

    text = replace_once(
        text,
        "#if !defined(Q_OS_MACOS) && defined(HAVE_DAEMON)",
        "#if !defined(Q_OS_MACOS) && !defined(Q_OS_ANDROID) && defined(HAVE_DAEMON)",
        "kateapp.cpp daemon block",
    )

    text = replace_once(
        text,
        "    /**\n     * Enable crash handling through KCrash.\n     */\n    KCrash::initialize();",
        "    /**\n     * Enable crash handling through KCrash.\n     */\n#ifndef Q_OS_ANDROID\n    KCrash::initialize();\n#endif",
        "kateapp.cpp KCrash initialize",
    )

    text = replace_once(
        text,
        "#ifdef Q_OS_UNIX\n    /**\n     * Set up signal handler for SIGINT and SIGTERM\n     */",
        "#if defined(Q_OS_UNIX) && !defined(Q_OS_ANDROID)\n    /**\n     * Set up signal handler for SIGINT and SIGTERM\n     */",
        "kateapp.cpp signal handler",
    )

    text = replace_once(
        text,
        """        else if (!isInsideTerminal() || (!m_args.isSet(QStringLiteral("stdin")) && (m_args.positionalArguments().count() == 0))) {
            // let the user choose session if possible
            if (!sessionManager()->chooseSession()) {
#if HAVE_X11
                // we will exit kate now, notify the rest of the world we are done
                KStartupInfo::appStarted();
#endif

                return false;
            }
        } else {
            sessionManager()->activateAnonymousSession();
        }""",
        """#ifdef Q_OS_ANDROID
        else {
            // On Android launch directly into an anonymous session (Welcome view) without a modal chooser.
            sessionManager()->activateAnonymousSession();
        }
#else
        else if (!isInsideTerminal() || (!m_args.isSet(QStringLiteral("stdin")) && (m_args.positionalArguments().count() == 0))) {
            // let the user choose session if possible
            if (!sessionManager()->chooseSession()) {
#if HAVE_X11
                // we will exit kate now, notify the rest of the world we are done
                KStartupInfo::appStarted();
#endif

                return false;
            }
        } else {
            sessionManager()->activateAnonymousSession();
        }
#endif""",
        "kateapp.cpp startup session chooser",
    )

    path.write_text(text, encoding="utf-8")
    print("kate apps/lib/kateapp.cpp: patched")


def patch_katemainwindow_cpp(root: Path) -> None:
    path = root / "apps/lib/katemainwindow.cpp"
    text = path.read_text(encoding="utf-8")
    if "KATE_ANDROID_MAINWINDOW" in text:
        print("kate apps/lib/katemainwindow.cpp: already patched")
        return

    text = replace_once(
        text,
        '#include "katemainwindow.h"',
        '#include "katemainwindow.h"\n#ifdef Q_OS_ANDROID\n#include "android/kate_android_bridge.h"\n#endif',
        "katemainwindow.cpp include bridge",
    )

    text = replace_once(
        text,
        "#define HAVE_STYLE_MANAGER __has_include(<KStyleManager>)\n#if HAVE_STYLE_MANAGER\n#include <KStyleManager>\n#endif",
        "// KATE_ANDROID_MAINWINDOW\n#define HAVE_STYLE_MANAGER (__has_include(<KStyleManager>) && !defined(Q_OS_ANDROID))\n#if HAVE_STYLE_MANAGER\n#include <KStyleManager>\n#endif",
        "katemainwindow.cpp KStyleManager include",
    )

    text = replace_once(
        text,
        "#if HAVE_STYLE_MANAGER\n    ac->addAction(QStringLiteral(\"settings_style\"), KStyleManager::createConfigureAction(this));\n#endif",
        "#if HAVE_STYLE_MANAGER\n    ac->addAction(QStringLiteral(\"settings_style\"), KStyleManager::createConfigureAction(this));\n#endif",
        "katemainwindow.cpp KStyleManager action check",
    )

    # Attach Linux Setup toolbar/menu button once the main window constructor finishes.
    anchor = """    // register mainwindow in app
    KateApp::self()->addMainWindow(this);"""
    if anchor not in text:
        # fallback: insert at end of constructor? Let's find finishRestore()
        anchor = """    finishRestore();"""
    if anchor not in text:
        raise SystemExit("ERROR: katemainwindow.cpp constructor anchor not found")

    text = replace_once(
        text,
        anchor,
        anchor
        + """

#ifdef Q_OS_ANDROID
    QTimer::singleShot(450, this, [this]() {
        kate_android::attachToolbarButtons(this);
    });
#endif""",
        "katemainwindow.cpp attachToolbarButtons",
    )

    path.write_text(text, encoding="utf-8")
    print("kate apps/lib/katemainwindow.cpp: patched")


def patch_hostprocess(root: Path) -> None:
    path = root / "apps/lib/hostprocess.cpp"
    text = path.read_text(encoding="utf-8")
    if "KATE_ANDROID_HOSTPROCESS" in text:
        print("kate apps/lib/hostprocess.cpp: already patched")
        return

    text = replace_once(
        text,
        '#include "hostprocess.h"\n\n#include <QStandardPaths>',
        '#include "hostprocess.h"\n\n// KATE_ANDROID_HOSTPROCESS\n#ifdef Q_OS_ANDROID\n#include "android/kate_android_bridge.h"\n#endif\n\n#include <QStandardPaths>',
        "hostprocess.cpp includes",
    )

    text = replace_once(
        text,
        """    return QStandardPaths::findExecutable(executableName, paths);
}

void startHostProcess(QProcess &proc, QProcess::OpenMode mode)
{
    KSandbox::startHostProcess(proc, mode);
}""",
        """    const QString local = QStandardPaths::findExecutable(executableName, paths);
#ifdef Q_OS_ANDROID
    if (local.isEmpty() && kate_android::canProvideCommand(executableName)) {
        return executableName;
    }
#endif
    return local;
}

void startHostProcess(QProcess &proc, QProcess::OpenMode mode)
{
#ifdef Q_OS_ANDROID
    kate_android::configureHostProcess(proc);
#endif
    KSandbox::startHostProcess(proc, mode);
}""",
        "hostprocess.cpp safeExecutableName + startHostProcess",
    )

    path.write_text(text, encoding="utf-8")
    print("kate apps/lib/hostprocess.cpp: patched")


def patch_gitprocess(root: Path) -> None:
    path = root / "apps/lib/gitprocess.cpp"
    text = path.read_text(encoding="utf-8")
    if "KATE_ANDROID_GITPROCESS" in text:
        print("kate apps/lib/gitprocess.cpp: already patched")
        return

    text = replace_once(
        text,
        "    // only use git from PATH\n    static const QString gitExecutable = safeExecutableName(QStringLiteral(\"git\"));",
        """    // only use git from PATH (re-resolve dynamically on Android once Linux backend is configured)
    // KATE_ANDROID_GITPROCESS
#ifdef Q_OS_ANDROID
    const QString gitExecutable = safeExecutableName(QStringLiteral("git"));
#else
    static const QString gitExecutable = safeExecutableName(QStringLiteral("git"));
#endif""",
        "gitprocess.cpp dynamic gitExecutable",
    )

    path.write_text(text, encoding="utf-8")
    print("kate apps/lib/gitprocess.cpp: patched")


def patch_kate_apps_cmake(root: Path) -> None:
    path = root / "apps/CMakeLists.txt"
    text = path.read_text(encoding="utf-8")
    if "KATE_ANDROID_APPS_CMAKE" in text:
        print("kate apps/CMakeLists.txt: already patched")
        return
    text = replace_once(
        text,
        "# the KWrite application\necm_optional_add_subdirectory(kwrite)",
        "# KATE_ANDROID_APPS_CMAKE: skip standalone KWrite app on Android\nif(NOT ANDROID)\n    ecm_optional_add_subdirectory(kwrite)\nendif()",
        "apps/CMakeLists.txt kwrite",
    )
    path.write_text(text, encoding="utf-8")
    print("kate apps/CMakeLists.txt: patched (skipped kwrite on Android)")


def patch_kate_app_cmake(root: Path) -> None:
    path = root / "apps/kate/CMakeLists.txt"
    text = path.read_text(encoding="utf-8")
    if "KATE_ANDROID_APP_CMAKE" in text:
        print("kate apps/kate/CMakeLists.txt: already patched")
        return

    orig_head = """# Kate application
add_executable(kate-bin
    ${CMAKE_SOURCE_DIR}/3rdparty/SingleApplication/singleapplication.cpp
    ${CMAKE_SOURCE_DIR}/3rdparty/SingleApplication/singleapplication_p.cpp
    main.cpp
    data/kate.qrc)

# we use SingleApplication without letting it inherit from QApplication
target_compile_definitions(kate-bin PRIVATE -DQAPPLICATION_CLASS=FreeStandingSingleApplication)"""
    new_head = """# Kate application (KATE_ANDROID_APP_CMAKE)
if(ANDROID)
    set(KATE_APP_TARGET kate)
    qt_add_executable(${KATE_APP_TARGET}
        main.cpp
        data/kate.qrc)
    set_target_properties(${KATE_APP_TARGET} PROPERTIES
        PREFIX "lib"
        OUTPUT_NAME kate
        QT_ANDROID_PACKAGE_SOURCE_DIR "${CMAKE_SOURCE_DIR}/android-kate"
        QT_ANDROID_MIN_SDK_VERSION 28
        QT_ANDROID_TARGET_SDK_VERSION 36
    )
else()
    set(KATE_APP_TARGET kate-bin)
    add_executable(${KATE_APP_TARGET}
        ${CMAKE_SOURCE_DIR}/3rdparty/SingleApplication/singleapplication.cpp
        ${CMAKE_SOURCE_DIR}/3rdparty/SingleApplication/singleapplication_p.cpp
        main.cpp
        data/kate.qrc)
    # we use SingleApplication without letting it inherit from QApplication
    target_compile_definitions(${KATE_APP_TARGET} PRIVATE -DQAPPLICATION_CLASS=FreeStandingSingleApplication)
endif()"""
    text = replace_once(text, orig_head, new_head, "apps/kate/CMakeLists.txt qt_add_executable")

    head_end = text.index("KATE_ANDROID_APP_CMAKE")
    split_idx = text.index("\nendif()\n", head_end) + len("\nendif()\n")
    text = text[:split_idx] + text[split_idx:].replace("kate-bin", "${KATE_APP_TARGET}")

    text = replace_once(
        text,
        "# X11 startup handling\nif (UNIX AND NOT APPLE)\n    target_link_libraries(${KATE_APP_TARGET} PRIVATE Qt::GuiPrivate)\nendif()",
        "# X11 startup handling\nif (UNIX AND NOT APPLE AND NOT ANDROID)\n    target_link_libraries(${KATE_APP_TARGET} PRIVATE Qt::GuiPrivate)\nendif()",
        "apps/kate/CMakeLists.txt X11 Qt::GuiPrivate",
    )

    text = replace_once(
        text,
        """set(ICONS_SOURCES)
# Add icon files to the application's source files to have CMake bundle them in the executable.
ecm_add_app_icon(ICONS_SOURCES ICONS ${ICON_FILES})
target_sources(${KATE_APP_TARGET} PRIVATE ${ICONS_SOURCES})""",
        """if(NOT ANDROID)
    set(ICONS_SOURCES)
    # Add icon files to the application's source files to have CMake bundle them in the executable.
    ecm_add_app_icon(ICONS_SOURCES ICONS ${ICON_FILES})
    target_sources(${KATE_APP_TARGET} PRIVATE ${ICONS_SOURCES})
endif()""",
        "apps/kate/CMakeLists.txt icons",
    )

    text = replace_once(
        text,
        """ecm_install_icons(
  ICONS ${ICON_FILES}
  DESTINATION ${KDE_INSTALL_ICONDIR}
  THEME hicolor
)

install(
  PROGRAMS ${CMAKE_CURRENT_SOURCE_DIR}/data/org.kde.kate.desktop
  DESTINATION ${KDE_INSTALL_APPDIR}
)

install(
  FILES ${CMAKE_CURRENT_SOURCE_DIR}/data/org.kde.kate.appdata.xml
  DESTINATION ${KDE_INSTALL_METAINFODIR}
)""",
        """if(NOT ANDROID)
    ecm_install_icons(
      ICONS ${ICON_FILES}
      DESTINATION ${KDE_INSTALL_ICONDIR}
      THEME hicolor
    )

    install(
      PROGRAMS ${CMAKE_CURRENT_SOURCE_DIR}/data/org.kde.kate.desktop
      DESTINATION ${KDE_INSTALL_APPDIR}
    )

    install(
      FILES ${CMAKE_CURRENT_SOURCE_DIR}/data/org.kde.kate.appdata.xml
      DESTINATION ${KDE_INSTALL_METAINFODIR}
    )
endif()""",
        "apps/kate/CMakeLists.txt desktop installs",
    )

    path.write_text(text, encoding="utf-8")
    print("kate apps/kate/CMakeLists.txt: patched")


def patch_kate_main(root: Path) -> None:
    path = root / "apps/kate/main.cpp"
    text = path.read_text(encoding="utf-8")
    if "KATE_ANDROID_MAIN_CPP" in text:
        if "PLASMA_ANDROID_PREFER_WRITABLE_FILEDIALOG_DIR" not in text:
            text = replace_once(
                text,
                '#include "../lib/plasma_android.h"',
                '#define PLASMA_ANDROID_PREFER_WRITABLE_FILEDIALOG_DIR 1\n#include "../lib/plasma_android.h"',
                "main.cpp writable file dialog macro",
            )
            path.write_text(text, encoding="utf-8")
            print("kate apps/kate/main.cpp: added writable file dialog macro")
        else:
            print("kate apps/kate/main.cpp: already patched")
        return

    text = replace_once(
        text,
        '#include "SingleApplication/SingleApplication"',
        """// KATE_ANDROID_MAIN_CPP
#ifndef Q_OS_ANDROID
#include "SingleApplication/SingleApplication"
#else
#include <QDir>
#include <QFile>
#include <QResource>
#include <QStringList>
#include "android/kate_android_bridge.h"
#define PLASMA_ANDROID_JNI_CLASS "com/anything/kate/KateActivity"
#define PLASMA_ANDROID_NATIVE_HANDLE_BACK_SYMBOL Java_com_anything_kate_KateActivity_nativeHandleBack
#define PLASMA_ANDROID_PREFER_WRITABLE_FILEDIALOG_DIR 1
#define PLASMA_ANDROID_APP_TITLE "Kate"
#include "../lib/plasma_android.h"
#endif""",
        "main.cpp SingleApplication/plasma include",
    )

    text = replace_once(
        text,
        """    QApplication app(argc, argv);
    qCDebug(KateTime, "QApplication initialized in %lld ms", timer.elapsed());""",
        """    QApplication app(argc, argv);
#ifdef Q_OS_ANDROID
    {
        const QString iconsBase = QString::fromLocal8Bit(qgetenv("HOME")) + QStringLiteral("/icons");
        const QString breezeDarkRcc = iconsBase + QStringLiteral("/breeze/breeze-icons-dark.rcc");
        if (QFile::exists(breezeDarkRcc)) {
            if (!QResource::registerResource(breezeDarkRcc, QStringLiteral("/icons/breeze"))) {
                QResource::registerResource(breezeDarkRcc);
            }
            QResource::registerResource(breezeDarkRcc, QStringLiteral("/icons/breeze-dark"));
        }
        QStringList iconPaths = QIcon::themeSearchPaths();
        if (!iconPaths.contains(QStringLiteral(":/icons"))) {
            iconPaths.prepend(QStringLiteral(":/icons"));
        }
        QIcon::setThemeSearchPaths(iconPaths);
        plasma_android::setupIconThemePaths();
        QIcon::setThemeName(QStringLiteral("breeze-dark"));
        QIcon::setFallbackThemeName(QStringLiteral("breeze"));
        plasma_android::setupPlasmaAndPopupWM(app);
    }
#endif
    qCDebug(KateTime, "QApplication initialized in %lld ms", timer.elapsed());""",
        "main.cpp Android Plasma setup",
    )

    # Skip SingleApplication block on Android
    sa_start = "    std::unique_ptr<SingleApplication> singleApplicationInstance;"
    sa_end = "    /**\n     * if we arrive here, we need to start a new kate instance!"
    idx_start = text.find(sa_start)
    idx_end = text.find(sa_end, idx_start)
    if idx_start < 0 or idx_end < 0:
        raise SystemExit("ERROR: main.cpp SingleApplication block anchors not found")
    sa_block = text[idx_start:idx_end]
    text = text[:idx_start] + "#ifndef Q_OS_ANDROID\n" + sa_block + "#endif\n\n" + text[idx_end:]

    text = replace_once(
        text,
        """    if (!kateApp.init()) {
        return 0;
    }
    qCDebug(KateTime, "KateApp initialized in %lld ms", timer.elapsed());""",
        """    if (!kateApp.init()) {
        return 0;
    }
    qCDebug(KateTime, "KateApp initialized in %lld ms", timer.elapsed());
#ifdef Q_OS_ANDROID
    kate_android::onKateReady();
#endif""",
        "main.cpp onKateReady",
    )

    text = replace_once(
        text,
        """    if (singleApplicationInstance) {
        QObject::connect(singleApplicationInstance.get(), &SingleApplication::receivedMessage, &kateApp, &KateApp::remoteMessageReceived);
    }""",
        """#ifndef Q_OS_ANDROID
    if (singleApplicationInstance) {
        QObject::connect(singleApplicationInstance.get(), &SingleApplication::receivedMessage, &kateApp, &KateApp::remoteMessageReceived);
    }
#endif""",
        "main.cpp singleApplicationInstance connect",
    )

    path.write_text(text, encoding="utf-8")
    print("kate apps/kate/main.cpp: patched")


def patch_kate_plugin_manager(root: Path) -> None:
    path = root / "apps" / "lib" / "katepluginmanager.cpp"
    text = path.read_text(encoding="utf-8")
    if "KATE_ANDROID_PLUGIN_SAVE_NAME" in text:
        print("kate apps/lib/katepluginmanager.cpp: already patched")
        return

    text = replace_once(
        text,
        """QString KatePluginInfo::saveName() const
{
    return QFileInfo(metaData.fileName()).baseName();
}""",
        """QString KatePluginInfo::saveName() const
{
    // KATE_ANDROID_PLUGIN_SAVE_NAME
    QString name = QFileInfo(metaData.fileName()).baseName();
#ifdef Q_OS_ANDROID
    // KPluginMetaData::findPlugins("kf6/ktexteditor") resolves
    // libplugins_kf6_ktexteditor_<name>.so from QCoreApplication::libraryPaths().
    // Strip the Android packaging prefix (and optional ABI suffix) so saveName()
    // matches canonical Kate plugin names in defaultPlugins[] and KConfig keys.
    const QString androidPrefix = QStringLiteral("libplugins_kf6_ktexteditor_");
    if (name.startsWith(androidPrefix)) {
        name.remove(0, androidPrefix.size());
    }
    for (const QString &abiSuffix : {QStringLiteral("_arm64-v8a"), QStringLiteral("_x86_64")}) {
        if (name.endsWith(abiSuffix)) {
            name.chop(abiSuffix.size());
            break;
        }
    }
#endif
    return name;
}""",
        "katepluginmanager.cpp KatePluginInfo::saveName",
    )
    path.write_text(text, encoding="utf-8")
    print("kate apps/lib/katepluginmanager.cpp: patched Android plugin saveName()")


def patch_addons_cmake(root: Path) -> None:
    path = root / "addons/CMakeLists.txt"
    text = path.read_text(encoding="utf-8")
    if "KATE_ANDROID_ADDONS_CMAKE" in text:
        print("kate addons/CMakeLists.txt: already patched")
        return

    text = "# KATE_ANDROID_ADDONS_CMAKE\n" + text
    skipped = ["gdbplugin", "katesql", "konsole", "kategpgplugin"]
    for name in skipped:
        line = f"ecm_optional_add_subdirectory({name})"
        for full_line in text.splitlines():
            if full_line.startswith(line):
                replacement = f"if(NOT ANDROID)\n    ecm_optional_add_subdirectory({name})\nendif()"
                text = text.replace(full_line, replacement, 1)
                break
        else:
            raise SystemExit(f"ERROR: addons/CMakeLists.txt entry not found: {name}")

    path.write_text(text, encoding="utf-8")
    print("kate addons/CMakeLists.txt: patched (skipped desktop addons on Android)")

    # Make Qt6Test REQUIRED only when BUILD_TESTING is ON for externaltools & latexunicodecompletion
    for rel in ["addons/externaltools/CMakeLists.txt", "addons/latexunicodecompletion/CMakeLists.txt"]:
        p = root / rel
        t = p.read_text(encoding="utf-8")
        if "KATE_ANDROID_QT6TEST" in t:
            continue
        old = "find_package(Qt6Test ${QT_MIN_VERSION} QUIET REQUIRED)"
        if old in t:
            t = t.replace(
                old,
                "# KATE_ANDROID_QT6TEST\nif(BUILD_TESTING)\n    find_package(Qt6Test ${QT_MIN_VERSION} QUIET REQUIRED)\nendif()",
                1,
            )
            p.write_text(t, encoding="utf-8")
            print(f"{rel}: guarded Qt6Test under BUILD_TESTING")


def patch_nodiscard_order(root: Path) -> None:
    """Move [[nodiscard]] before KATE_PRIVATE_EXPORT (Clang 21 rejects export before [[nodiscard]])."""
    changed = 0
    for base in (root / "apps" / "lib", root / "addons"):
        if not base.is_dir():
            continue
        for path in list(base.rglob("*.h")) + list(base.rglob("*.cpp")):
            try:
                text = path.read_text(encoding="utf-8")
            except Exception:
                continue
            if "KATE_PRIVATE_EXPORT [[nodiscard]]" in text:
                new_text = text.replace("KATE_PRIVATE_EXPORT [[nodiscard]]", "[[nodiscard]] KATE_PRIVATE_EXPORT")
                path.write_text(new_text, encoding="utf-8")
                changed += 1
    if changed:
        print(f"kate headers: fixed [[nodiscard]] attribute order in {changed} file(s)")
    else:
        print("kate headers: [[nodiscard]] order already fixed")


def patch_kateviewmanager_cpp(root: Path) -> None:
    path = root / "apps" / "lib" / "kateviewmanager.cpp"
    text = path.read_text(encoding="utf-8")
    if "KATE_ANDROID_OPEN_FILTER" in text:
        print("kate apps/lib/kateviewmanager.cpp: already patched")
        return

    helper_anchor = "static constexpr qint64 FileSizeAboveToAskUserIfProceedWithOpen = 10L * 1024 * 1024; // 10MB should suffice"
    helper_code = helper_anchor + """

#ifdef Q_OS_ANDROID
// KATE_ANDROID_OPEN_FILTER: default Open dialog to text/code filetypes; All files is secondary.
static QString kateAndroidOpenFileFilter()
{
    return QStringLiteral(
        "Text and code files (*.txt *.md *.log *.ini *.conf *.cfg *.json *.xml *.yaml *.yml *.toml "
        "*.js *.ts *.jsx *.tsx *.c *.h *.cpp *.cc *.hpp *.py *.sh *.bash *.zsh *.java *.kt *.rs *.go "
        "*.rb *.php *.css *.html *.htm *.sql *.cmake *.diff *.patch *.desktop *.rc *.pro);;All files (*)");
}
#endif"""
    text = replace_once(text, helper_anchor, helper_code, "kateviewmanager.cpp Android open filter helper")

    open_anchor = """    if (startUrl.isLocalFile()) {
        urls = QFileDialog::getOpenFileUrls(m_mainWindow, i18n("Open File"), startUrl);
    } else {
        urls = QFileDialog::getOpenFileUrls(m_mainWindow, i18n("Open File"), startUrl.adjusted(QUrl::RemoveFilename));
    }"""
    open_repl = """#ifdef Q_OS_ANDROID
    if (startUrl.isLocalFile()) {
        urls = QFileDialog::getOpenFileUrls(m_mainWindow, i18n("Open File"), startUrl, kateAndroidOpenFileFilter());
    } else {
        urls = QFileDialog::getOpenFileUrls(m_mainWindow, i18n("Open File"), startUrl.adjusted(QUrl::RemoveFilename), kateAndroidOpenFileFilter());
    }
#else
""" + open_anchor + "\n#endif"
    text = replace_once(text, open_anchor, open_repl, "kateviewmanager.cpp Open File dialog filter")

    path.write_text(text, encoding="utf-8")
    print("kate apps/lib/kateviewmanager.cpp: Android Open dialog default filter patched")


def patch_kate_folder_and_git(root: Path) -> None:
    # 1. addons/project/kateprojectplugin.cpp: only auto-detect VCS projects when backend can provide tool
    path = root / "addons/project/kateprojectplugin.cpp"
    text = path.read_text(encoding="utf-8")
    if "KATE_ANDROID_VCS_GUARD" in text:
        print("kate addons/project/kateprojectplugin.cpp: VCS guard already patched")
    else:
        text = replace_once(
            text,
            '#include "kateprojectplugin.h"\n',
            '#include "kateprojectplugin.h"\n#ifdef Q_OS_ANDROID\n#include "kate_android_bridge.h"\n#endif\n',
            "kateprojectplugin.cpp bridge include",
        )
        text = replace_once(
            text,
            """KateProject *KateProjectPlugin::detectGit(const QDir &dir, const QVariantMap &baseProjectMap)
{
    // allow .git as dir and file (file for git worktree stuff, https://git-scm.com/docs/git-worktree)""",
            """KateProject *KateProjectPlugin::detectGit(const QDir &dir, const QVariantMap &baseProjectMap)
{
#ifdef Q_OS_ANDROID
    // KATE_ANDROID_VCS_GUARD: only auto-detect git projects when backend can provide git
    if (!kate_android::canProvideCommand(QStringLiteral("git"))) {
        return nullptr;
    }
#endif
    // allow .git as dir and file (file for git worktree stuff, https://git-scm.com/docs/git-worktree)""",
            "kateprojectplugin.cpp detectGit Android guard",
        )
        for vcs, func, marker_file in (
            ("svn", "detectSubversion", "SubversionFolderName"),
            ("hg", "detectMercurial", "MercurialFolderName"),
            ("fossil", "detectFossil", "FossilCheckoutFileName"),
        ):
            anchor = f"KateProject *KateProjectPlugin::{func}(const QDir &dir, const QVariantMap &baseProjectMap)\n{{\n"
            repl = (
                anchor
                + f"#ifdef Q_OS_ANDROID\n"
                + f"    // KATE_ANDROID_VCS_GUARD: only auto-detect {vcs} projects when backend can provide {vcs}\n"
                + f"    if (!kate_android::canProvideCommand(QStringLiteral(\"{vcs}\"))) {{\n"
                + f"        return nullptr;\n"
                + f"    }}\n"
                + "#endif\n"
            )
            text = replace_once(text, anchor, repl, f"kateprojectplugin.cpp {func} Android guard")
        path.write_text(text, encoding="utf-8")
        print("kate addons/project/kateprojectplugin.cpp: Android VCS detection guards patched")

    # 2. addons/project/kateprojectworker.cpp: fall back to directory scan when git is unavailable
    path = root / "addons/project/kateprojectworker.cpp"
    text = path.read_text(encoding="utf-8")
    if "KATE_ANDROID_GIT_FALLBACK" in text:
        print("kate addons/project/kateprojectworker.cpp: git fallback already patched")
    else:
        text = replace_once(
            text,
            """    if (major == -1) {
        Q_EMIT errorOccurred(notInstalledErrorString(QStringLiteral("'git'")));
        return;
    }""",
            """    if (major == -1) {
#ifdef Q_OS_ANDROID
        // KATE_ANDROID_GIT_FALLBACK: no git backend -> scan folder directly (no error spam)
        QVariantMap dirEntry;
        dirEntry[QStringLiteral("directory")] = QStringLiteral("./");
        dirEntry[QStringLiteral("recursive")] = recursive;
        filesFromDirectory(dir, recursive, dirEntry, outFiles);
        return;
#else
        Q_EMIT errorOccurred(notInstalledErrorString(QStringLiteral("'git'")));
        return;
#endif
    }""",
            "kateprojectworker.cpp filesFromGit fallback",
        )
        path.write_text(text, encoding="utf-8")
        print("kate addons/project/kateprojectworker.cpp: Android git fallback patched")

    # 3. addons/project/gitwidget.cpp: suppress bogus git errors/processes without a git backend
    path = root / "addons/project/gitwidget.cpp"
    text = path.read_text(encoding="utf-8")
    if "KATE_ANDROID_NO_GIT_MSG" in text:
        print("kate addons/project/gitwidget.cpp: git guard already patched")
    else:
        text = replace_once(
            text,
            """void GitWidget::setDotGitPath()
{
    const QString baseDir = m_pluginView->projectBaseDir();
    if (baseDir.isEmpty()) {
        return;
    }

    const auto dotGitPath = getRepoBasePath(baseDir);""",
            """void GitWidget::setDotGitPath()
{
    const QString baseDir = m_pluginView->projectBaseDir();
    if (baseDir.isEmpty()) {
        return;
    }

#ifdef Q_OS_ANDROID
    // KATE_ANDROID_NO_GIT_MSG: no git backend configured -> skip git discovery/error spam
    if (safeExecutableName(QStringLiteral("git")).isEmpty()) {
        m_topLevelGitPath = baseDir;
        m_activeGitDirPath = baseDir;
        m_gitIndexFilePath.clear();
        return;
    }
#endif

    const auto dotGitPath = getRepoBasePath(baseDir);""",
            "gitwidget.cpp setDotGitPath Android guard",
        )
        text = replace_once(
            text,
            """    connect(git, &QProcess::errorOccurred, this, [this, git](QProcess::ProcessError pe) {
        // git program missing is not an error
        sendMessage(git->errorString(), pe != QProcess::FailedToStart);
        git->deleteLater();
    });""",
            """    connect(git, &QProcess::errorOccurred, this, [this, git](QProcess::ProcessError pe) {
#ifdef Q_OS_ANDROID
        // KATE_ANDROID_NO_GIT_MSG: never emit bogus "No program defined" errors without git
        if (git->program().isEmpty()) {
            git->deleteLater();
            return;
        }
#endif
        // git program missing is not an error
        sendMessage(git->errorString(), pe != QProcess::FailedToStart);
        git->deleteLater();
    });""",
            "gitwidget.cpp gitp empty program Android guard",
        )
        text = replace_once(
            text,
            """void GitWidget::slotUpdateStatus()
{
    const auto args = QStringList{QStringLiteral("status"), QStringLiteral("-z"), QStringLiteral("-u")};""",
            """void GitWidget::slotUpdateStatus()
{
#ifdef Q_OS_ANDROID
    // KATE_ANDROID_NO_GIT_MSG: skip status polling without a git backend
    if (safeExecutableName(QStringLiteral("git")).isEmpty()) {
        if (m_refreshButton) {
            m_refreshButton->setBusy(false);
        }
        return;
    }
#endif
    const auto args = QStringList{QStringLiteral("status"), QStringLiteral("-z"), QStringLiteral("-u")};""",
            "gitwidget.cpp slotUpdateStatus Android guard",
        )
        path.write_text(text, encoding="utf-8")
        print("kate addons/project/gitwidget.cpp: Android git error guards patched")

    # 4. apps/lib/gitprocess.cpp: do not cache missing git version across backend setup
    path = root / "apps/lib/gitprocess.cpp"
    text = path.read_text(encoding="utf-8")
    if "KATE_ANDROID_GIT_VERSION" in text:
        print("kate apps/lib/gitprocess.cpp: getGitVersion already patched")
    else:
        text = replace_once(
            text,
            """GitVersionInfo getGitVersion(const QString &workingDir)
{
    // cache internal result to avoid expensive recalculation
    static const GitVersionInfo cachedVersion = getGitVersionUncached(workingDir);
    return cachedVersion;
}""",
            """GitVersionInfo getGitVersion(const QString &workingDir)
{
#ifdef Q_OS_ANDROID
    // KATE_ANDROID_GIT_VERSION: don't cache a missing-git result across backend setup
    return getGitVersionUncached(workingDir);
#else
    // cache internal result to avoid expensive recalculation
    static const GitVersionInfo cachedVersion = getGitVersionUncached(workingDir);
    return cachedVersion;
#endif
}""",
            "gitprocess.cpp Android dynamic getGitVersion",
        )
        path.write_text(text, encoding="utf-8")
        print("kate apps/lib/gitprocess.cpp: Android getGitVersion cache disabled")

    # 5. apps/lib/katemainwindow.cpp: suppress desktop PATH/TMPDIR diagnostic messages on Android
    path = root / "apps/lib/katemainwindow.cpp"
    text = path.read_text(encoding="utf-8")
    if "KATE_ANDROID_NO_PATH_LOG" in text:
        print("kate apps/lib/katemainwindow.cpp: PATH log guard already patched")
    else:
        text = replace_once(
            text,
            """    // log the path
    Utils::showMessage(qEnvironmentVariable("PATH"), QIcon(), QStringLiteral("PATH"), MessageType::Info, m_wrapper);
    if (KSandbox::isInside()) {
        Utils::showMessage(QStringLiteral("TMPDIR=%1").arg(qEnvironmentVariable("TMPDIR")), QIcon(), QStringLiteral("TMPDIR"), MessageType::Info, m_wrapper);
    }""",
            """#ifndef Q_OS_ANDROID
    // KATE_ANDROID_NO_PATH_LOG: suppress PATH/TMPDIR info spam on Android
    // log the path
    Utils::showMessage(qEnvironmentVariable("PATH"), QIcon(), QStringLiteral("PATH"), MessageType::Info, m_wrapper);
    if (KSandbox::isInside()) {
        Utils::showMessage(QStringLiteral("TMPDIR=%1").arg(qEnvironmentVariable("TMPDIR")), QIcon(), QStringLiteral("TMPDIR"), MessageType::Info, m_wrapper);
    }
#endif""",
            "katemainwindow.cpp Android PATH log guard",
        )
        path.write_text(text, encoding="utf-8")
        print("kate apps/lib/katemainwindow.cpp: Android PATH log suppressed")


def main() -> None:
    if len(sys.argv) != 2:
        raise SystemExit(f"Usage: {sys.argv[0]} <kate-source-dir>")
    root = Path(sys.argv[1]).resolve()
    if not (root / "CMakeLists.txt").is_file() or not (root / "apps/kate/main.cpp").is_file():
        raise SystemExit(f"ERROR: {root} does not look like Kate source")
    patch_root_cmake(root)
    patch_lib_cmake(root)
    patch_kateapp_cpp(root)
    patch_katemainwindow_cpp(root)
    patch_hostprocess(root)
    patch_gitprocess(root)
    patch_kate_apps_cmake(root)
    patch_kate_app_cmake(root)
    patch_kate_main(root)
    patch_kate_plugin_manager(root)
    patch_addons_cmake(root)
    patch_nodiscard_order(root)
    patch_kateviewmanager_cpp(root)
    patch_kate_folder_and_git(root)
    print("Kate Android patches applied successfully.")


if __name__ == "__main__":
    main()
