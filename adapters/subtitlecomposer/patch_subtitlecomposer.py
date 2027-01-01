#!/usr/bin/env python3
"""Idempotent Android integration patches for KDE Subtitle Composer (0.8.2).

1. Root CMakeLists.txt:
   - Default QT_MAJOR_VERSION to 6 and drop Qt6::WidgetsPrivate on Android.
   - Omit desktop-only Qt Test/DBus on Android; add Qt Network.
   - Make OpenSSL optional on Android (only when present in Craft prefix).
   - Disable build-time ki18n_install(po) on Android.
2. src/CMakeLists.txt:
   - Skip host ICU detection on Android (KEncodingProber fallback).
   - Add android/subtitlecomposer_android_bridge.cpp to subtitlecomposer-lib.
   - Enable PIC on subtitlecomposer-lib, link Qt::Network, drop WidgetsPrivate/private include dirs.
   - Link OpenSSL only if found; define SC_NO_OPENSSL otherwise.
   - Build with qt_add_executable + PREFIX lib + QT_ANDROID_PACKAGE_SOURCE_DIR=android-subtitlecomposer.
   - Guard desktop install rules, tests subdir, and PocketSphinx plugin on Android.
3. src/icons/CMakeLists.txt: skip ecm_install_icons on Android.
4. src/main.cpp: wire SubtitleComposer Android bridge (Breeze Dark icons, PlasmaPopupWM,
   Android Settings toolbar button, intent delivery) and skip QCommandLineParser on Android.
5. src/application.cpp: QUrl::fromLocalFile defaults; guard QMenuBar null; safe local paths in config.
6. src/application_subtitle.cpp: writable POSIX file dialog directories; avoid QProcess on Android.
7. src/helpers/commondefs.cpp: guard DBus / KIOFuse desktop mount on Android.
8. src/core/richtext/richdocumenteditor.cpp: remove private Qt includes on Android.
9. src/videoplayer/backend/glrenderer.cpp: force OpenGL ES 3.0 + GLES-safe overlay wrap.
10. src/translate/*.cpp: guard OpenSSL headers/signing when SC_NO_OPENSSL is defined.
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
    if "SUBTITLECOMPOSER_ANDROID_ROOT_CMAKE" in text:
        print("subtitlecomposer root CMakeLists.txt: already patched")
        return

    text = replace_once(
        text,
        'project(subtitlecomposer VERSION "0.8.2")\n\nif(QT_MAJOR_VERSION EQUAL 6)\n\tset(QT_EXTRA_COMPONENTS OpenGLWidgets Core5Compat WidgetsPrivate)',
        'project(subtitlecomposer VERSION "0.8.2")\n\n# SUBTITLECOMPOSER_ANDROID_ROOT_CMAKE\nif(NOT DEFINED QT_MAJOR_VERSION)\n\tset(QT_MAJOR_VERSION 6)\nendif()\nif(QT_MAJOR_VERSION EQUAL 6)\n\tif(ANDROID)\n\t\tset(QT_EXTRA_COMPONENTS OpenGLWidgets Core5Compat)\n\telse()\n\t\tset(QT_EXTRA_COMPONENTS OpenGLWidgets Core5Compat WidgetsPrivate)\n\tendif()',
        "root CMakeLists QT_MAJOR_VERSION/widgets private",
    )

    text = replace_once(
        text,
        'find_package(Qt${QT_MAJOR_VERSION} ${QT_MIN_VERSION} CONFIG REQUIRED COMPONENTS\n\tCore Widgets Gui Test Qml DBus ${QT_EXTRA_COMPONENTS})',
        'if(ANDROID)\n\tfind_package(Qt${QT_MAJOR_VERSION} ${QT_MIN_VERSION} CONFIG REQUIRED COMPONENTS\n\t\tCore Widgets Gui Qml Network ${QT_EXTRA_COMPONENTS})\nelse()\n\tfind_package(Qt${QT_MAJOR_VERSION} ${QT_MIN_VERSION} CONFIG REQUIRED COMPONENTS\n\t\tCore Widgets Gui Test Qml DBus ${QT_EXTRA_COMPONENTS})\nendif()',
        "root CMakeLists Qt components",
    )

    text = replace_once(
        text,
        "find_package(OpenSSL REQUIRED)",
        "if(ANDROID)\n\tfind_package(OpenSSL QUIET)\nelse()\n\tfind_package(OpenSSL REQUIRED)\nendif()",
        "root CMakeLists OpenSSL",
    )

    text = replace_once(
        text,
        "ki18n_install(po)",
        "if(NOT ANDROID)\n\tki18n_install(po)\nendif()",
        "root CMakeLists ki18n_install",
    )

    path.write_text(text, encoding="utf-8")
    print("subtitlecomposer root CMakeLists.txt: patched")


def patch_src_cmake(root: Path) -> None:
    path = root / "src/CMakeLists.txt"
    text = path.read_text(encoding="utf-8")
    if "SUBTITLECOMPOSER_ANDROID_SRC_CMAKE" in text:
        print("subtitlecomposer src/CMakeLists.txt: already patched")
        return

    text = replace_once(
        text,
        "find_package(ICU)\n",
        "# SUBTITLECOMPOSER_ANDROID_SRC_CMAKE\nif(NOT ANDROID)\n\tfind_package(ICU)\nendif()\n",
        "src CMakeLists ICU",
    )

    text = replace_once(
        text,
        "add_library(subtitlecomposer-lib STATIC ${subtitlecomposer_SRCS})",
        "if(ANDROID)\n\tlist(APPEND subtitlecomposer_SRCS android/subtitlecomposer_android_bridge.cpp)\nendif()\n\nadd_library(subtitlecomposer-lib STATIC ${subtitlecomposer_SRCS})\nset_target_properties(subtitlecomposer-lib PROPERTIES POSITION_INDEPENDENT_CODE ON)",
        "src CMakeLists add_library",
    )

    text = replace_once(
        text,
        "Qt${QT_MAJOR_VERSION}::Core Qt${QT_MAJOR_VERSION}::Widgets Qt${QT_MAJOR_VERSION}::WidgetsPrivate\n\tQt${QT_MAJOR_VERSION}::Gui Qt${QT_MAJOR_VERSION}::Qml",
        "Qt${QT_MAJOR_VERSION}::Core Qt${QT_MAJOR_VERSION}::Widgets\n\tQt${QT_MAJOR_VERSION}::Gui Qt${QT_MAJOR_VERSION}::Qml Qt${QT_MAJOR_VERSION}::Network",
        "src CMakeLists Qt link",
    )

    text = replace_once(
        text,
        "\tOpenSSL::SSL\n\t${FFMPEG_LIBRARIES}\n\t${OPENAL_LIBRARY}\n\t${ICU_LIBRARIES}\n)",
        "\t${FFMPEG_LIBRARIES}\n\t${OPENAL_LIBRARY}\n)\nif(NOT ANDROID)\n\ttarget_link_libraries(subtitlecomposer-lib Qt${QT_MAJOR_VERSION}::WidgetsPrivate OpenSSL::SSL ${ICU_LIBRARIES})\nelseif(OPENSSL_FOUND)\n\ttarget_link_libraries(subtitlecomposer-lib OpenSSL::SSL OpenSSL::Crypto)\nelse()\n\ttarget_compile_definitions(subtitlecomposer-lib PUBLIC SC_NO_OPENSSL=1)\nendif()\nif(ANDROID)\n\tfind_package(KF${KF_MAJOR_VERSION} QUIET COMPONENTS Completion)\n\tif(TARGET KF${KF_MAJOR_VERSION}::Completion)\n\t\ttarget_link_libraries(subtitlecomposer-lib KF${KF_MAJOR_VERSION}::Completion)\n\tendif()\nendif()",
        "src CMakeLists OpenSSL/ICU link",
    )

    text = replace_once(
        text,
        "\t${Qt${QT_MAJOR_VERSION}Widgets_INCLUDE_DIRS} ${Qt${QT_MAJOR_VERSION}Widgets_PRIVATE_INCLUDE_DIRS}\n\t${Qt${QT_MAJOR_VERSION}Gui_INCLUDE_DIRS} ${Qt${QT_MAJOR_VERSION}Gui_PRIVATE_INCLUDE_DIRS}\n\t${OPENAL_INCLUDE_DIR}\n\t${FFMPEG_INCLUDE_DIRS}\n)",
        "\t${Qt${QT_MAJOR_VERSION}Widgets_INCLUDE_DIRS}\n\t${Qt${QT_MAJOR_VERSION}Gui_INCLUDE_DIRS}\n\t${OPENAL_INCLUDE_DIR}\n\t${FFMPEG_INCLUDE_DIRS}\n\t${CMAKE_CURRENT_SOURCE_DIR}\n)\nif(NOT ANDROID)\n\ttarget_include_directories(subtitlecomposer-lib PUBLIC\n\t\t${Qt${QT_MAJOR_VERSION}Widgets_PRIVATE_INCLUDE_DIRS}\n\t\t${Qt${QT_MAJOR_VERSION}Gui_PRIVATE_INCLUDE_DIRS}\n\t)\nendif()",
        "src CMakeLists include dirs",
    )

    text = replace_once(
        text,
        "add_subdirectory(tests)",
        "if(NOT ANDROID)\n\tadd_subdirectory(tests)\nendif()",
        "src CMakeLists tests",
    )

    old_app = """add_executable(subtitlecomposer WIN32 main.cpp ${subtitlecomposer_RES_SRC})
target_link_libraries(subtitlecomposer subtitlecomposer-lib)

install(TARGETS subtitlecomposer DESTINATION ${KDE_INSTALL_BINDIR})

install(FILES subtitlecomposerrc DESTINATION ${KDE_INSTALL_CONFDIR})
install(FILES org.kde.subtitlecomposer.desktop DESTINATION ${KDE_INSTALL_APPDIR})
install(FILES org.kde.subtitlecomposer.appdata.xml DESTINATION ${KDE_INSTALL_METAINFODIR})
install(FILES subtitlecomposer.xml DESTINATION ${KDE_INSTALL_MIMEDIR})
install(FILES scconfig.kcfg DESTINATION ${KDE_INSTALL_KCFGDIR} RENAME subtitlecomposer.kcfg)

# build plugins
add_subdirectory(speechplugins/pocketsphinx)"""
    new_app = """if(ANDROID)
\tqt_add_executable(subtitlecomposer main.cpp ${subtitlecomposer_RES_SRC})
\tset_target_properties(subtitlecomposer PROPERTIES
\t\tPREFIX "lib"
\t\tOUTPUT_NAME "subtitlecomposer"
\t\tQT_ANDROID_PACKAGE_SOURCE_DIR "${CMAKE_SOURCE_DIR}/android-subtitlecomposer"
\t\tQT_ANDROID_MIN_SDK_VERSION 28
\t\tQT_ANDROID_TARGET_SDK_VERSION 36
\t)
else()
\tadd_executable(subtitlecomposer WIN32 main.cpp ${subtitlecomposer_RES_SRC})
endif()
target_link_libraries(subtitlecomposer PRIVATE subtitlecomposer-lib)

if(NOT ANDROID)
\tinstall(TARGETS subtitlecomposer DESTINATION ${KDE_INSTALL_BINDIR})

\tinstall(FILES subtitlecomposerrc DESTINATION ${KDE_INSTALL_CONFDIR})
\tinstall(FILES org.kde.subtitlecomposer.desktop DESTINATION ${KDE_INSTALL_APPDIR})
\tinstall(FILES org.kde.subtitlecomposer.appdata.xml DESTINATION ${KDE_INSTALL_METAINFODIR})
\tinstall(FILES subtitlecomposer.xml DESTINATION ${KDE_INSTALL_MIMEDIR})
\tinstall(FILES scconfig.kcfg DESTINATION ${KDE_INSTALL_KCFGDIR} RENAME subtitlecomposer.kcfg)

\t# build plugins
\tadd_subdirectory(speechplugins/pocketsphinx)
endif()"""
    text = replace_once(text, old_app, new_app, "src CMakeLists executable/installs")

    path.write_text(text, encoding="utf-8")
    print("subtitlecomposer src/CMakeLists.txt: patched")


def patch_icons_cmake(root: Path) -> None:
    path = root / "src/icons/CMakeLists.txt"
    text = path.read_text(encoding="utf-8")
    if "SUBTITLECOMPOSER_ANDROID_ICONS_CMAKE" in text:
        print("subtitlecomposer src/icons/CMakeLists.txt: already patched")
        return

    old = """elseif(APPIMAGE)
\tecm_install_icons(ICONS
\t\t256-apps-subtitlecomposer.png
\t\tDESTINATION ${KDE_INSTALL_ICONDIR}
\t\tTHEME hicolor)
\tset(BUNDLE_THEME_ICONS 1)
else()
\tecm_install_icons(ICONS
\t\t16-apps-subtitlecomposer.png 32-apps-subtitlecomposer.png 128-apps-subtitlecomposer.png 256-apps-subtitlecomposer.png
\t\tDESTINATION ${KDE_INSTALL_ICONDIR}
\t\tTHEME hicolor)
endif()"""
    new = """elseif(APPIMAGE)
\tecm_install_icons(ICONS
\t\t256-apps-subtitlecomposer.png
\t\tDESTINATION ${KDE_INSTALL_ICONDIR}
\t\tTHEME hicolor)
\tset(BUNDLE_THEME_ICONS 1)
# SUBTITLECOMPOSER_ANDROID_ICONS_CMAKE
elseif(NOT ANDROID)
\tecm_install_icons(ICONS
\t\t16-apps-subtitlecomposer.png 32-apps-subtitlecomposer.png 128-apps-subtitlecomposer.png 256-apps-subtitlecomposer.png
\t\tDESTINATION ${KDE_INSTALL_ICONDIR}
\t\tTHEME hicolor)
endif()"""
    text = replace_once(text, old, new, "icons CMakeLists install icons")
    path.write_text(text, encoding="utf-8")
    print("subtitlecomposer src/icons/CMakeLists.txt: patched")


def patch_main_cpp(root: Path) -> None:
    path = root / "src/main.cpp"
    text = path.read_text(encoding="utf-8")
    if "SUBTITLECOMPOSER_ANDROID_MAIN_CPP" in text:
        print("subtitlecomposer src/main.cpp: already patched")
        return

    text = replace_once(
        text,
        '#include "videoplayer/backend/glrenderer.h"',
        '#include "videoplayer/backend/glrenderer.h"\n#ifdef Q_OS_ANDROID\n#include "android/subtitlecomposer_android_bridge.h"\n#endif',
        "main.cpp bridge include",
    )

    text = replace_once(
        text,
        "static void\nhandleCommandLine(SubtitleComposer::Application &app, KAboutData &aboutData)\n{\n\tQCommandLineParser parser;",
        "static void\nhandleCommandLine(SubtitleComposer::Application &app, KAboutData &aboutData)\n{\n#ifdef Q_OS_ANDROID\n\t// SUBTITLECOMPOSER_ANDROID_MAIN_CPP\n\tQ_UNUSED(aboutData);\n\tapp.mainWindow()->show();\n\tapp.newSubtitle();\n\tsubtitlecomposer_android::attachToolbarButton(app.mainWindow());\n\tsubtitlecomposer_android::flushPendingIntents();\n#else\n\tQCommandLineParser parser;",
        "main.cpp handleCommandLine start",
    )

    text = replace_once(
        text,
        "\tif(!fileTrans.isEmpty())\n\t\tapp.openSubtitleTr(System::urlFromPath(fileTrans));\n\tif(!fileVideo.isEmpty())\n\t\tapp.openVideo(System::urlFromPath(fileVideo));\n}",
        "\tif(!fileTrans.isEmpty())\n\t\tapp.openSubtitleTr(System::urlFromPath(fileTrans));\n\tif(!fileVideo.isEmpty())\n\t\tapp.openVideo(System::urlFromPath(fileVideo));\n#endif\n}",
        "main.cpp handleCommandLine end",
    )

    text = replace_once(
        text,
        "\tSubtitleComposer::Application app(argc, argv);\n\n\tKAboutData aboutData(",
        "\tSubtitleComposer::Application app(argc, argv);\n#ifdef Q_OS_ANDROID\n\tsubtitlecomposer_android::setupApplication(app);\n#endif\n\n\tKAboutData aboutData(",
        "main.cpp setupApplication",
    )

    text = replace_once(
        text,
        "\t// do it sooner and different stuff will break in different KF5 versions\n\tapp.createMainWindow();\n\n\thandleCommandLine(app, aboutData);",
        "\t// do it sooner and different stuff will break in different KF5 versions\n\tapp.createMainWindow();\n#ifdef Q_OS_ANDROID\n\tsubtitlecomposer_android::markReady();\n#endif\n\n\thandleCommandLine(app, aboutData);",
        "main.cpp markReady",
    )

    path.write_text(text, encoding="utf-8")
    print("subtitlecomposer src/main.cpp: patched")


def patch_application_cpp(root: Path) -> None:
    path = root / "src/application.cpp"
    text = path.read_text(encoding="utf-8")
    if "SUBTITLECOMPOSER_ANDROID_APPLICATION_CPP" in text:
        print("subtitlecomposer src/application.cpp: already patched")
        return

    text = replace_once(
        text,
        "\tm_lastSubtitleUrl(QDir::homePath()),\n\tm_lastVideoUrl(QDir::homePath()),",
        "\tm_lastSubtitleUrl(QUrl::fromLocalFile(QDir::homePath())),\n\tm_lastVideoUrl(QUrl::fromLocalFile(QDir::homePath())), // SUBTITLECOMPOSER_ANDROID_APPLICATION_CPP",
        "application.cpp ctor last urls",
    )

    text = replace_once(
        text,
        "Application::createMainWindow()\n{\n\tm_mainWindow = new MainWindow();",
        "Application::createMainWindow()\n{\n\tm_mainWindow = new MainWindow();\n#ifdef Q_OS_ANDROID\n\t// Qt 6.11 defaults to the Android native menu bar, which is unreachable with a\n\t// NoActionBar theme (no overflow button); force an in-window QMenuBar widget.\n\tif(QMenuBar *menuBar = m_mainWindow->menuBar()) {\n\t\tmenuBar->setNativeMenuBar(false);\n\t\tmenuBar->show();\n\t}\n#endif",
        "application.cpp in-window QMenuBar on Android",
    )

    text = replace_once(
        text,
        "\tm_mainWindow->findChild<QMenuBar *>(QString(), Qt::FindDirectChildrenOnly)->show();",
        "\tif(QMenuBar *menuBar = m_mainWindow->findChild<QMenuBar *>(QString(), Qt::FindDirectChildrenOnly))\n\t\tmenuBar->show();",
        "application.cpp menubar null guard",
    )

    text = replace_once(
        text,
        "\tm_lastSubtitleUrl = QUrl(group.readPathEntry(\"LastSubtitleUrl\", QDir::homePath()));\n\tm_recentSubtitlesAction->loadEntries(config->group(\"Recent Subtitles\"));\n\tm_recentSubtitlesTrAction->loadEntries(config->group(\"Recent Translation Subtitles\"));\n\n\tm_lastVideoUrl = QUrl(group.readPathEntry(\"LastVideoUrl\", QDir::homePath()));\n\tm_recentVideosAction->loadEntries(config->group(\"Recent Videos\"));",
        "\tconst QString lastSubtitlePath = group.readPathEntry(\"LastSubtitleUrl\", QDir::homePath());\n\tm_lastSubtitleUrl = QUrl::fromLocalFile(lastSubtitlePath);\n\tif(lastSubtitlePath.isEmpty() || !QFileInfo::exists(lastSubtitlePath))\n\t\tm_lastSubtitleUrl = QUrl::fromLocalFile(QDir::homePath());\n\tm_recentSubtitlesAction->loadEntries(config->group(\"Recent Subtitles\"));\n\tm_recentSubtitlesTrAction->loadEntries(config->group(\"Recent Translation Subtitles\"));\n\n\tconst QString lastVideoPath = group.readPathEntry(\"LastVideoUrl\", QDir::homePath());\n\tm_lastVideoUrl = QUrl::fromLocalFile(lastVideoPath);\n\tif(lastVideoPath.isEmpty() || !QFileInfo::exists(lastVideoPath))\n\t\tm_lastVideoUrl = QUrl::fromLocalFile(QDir::homePath());\n\tm_recentVideosAction->loadEntries(config->group(\"Recent Videos\"));",
        "application.cpp loadConfig last urls",
    )

    text = replace_once(
        text,
        "\tgroup.writePathEntry(\"LastSubtitleUrl\", m_lastSubtitleUrl.toString());",
        "\tgroup.writePathEntry(\"LastSubtitleUrl\", m_lastSubtitleUrl.toLocalFile());",
        "application.cpp saveConfig subtitle url",
    )

    text = replace_once(
        text,
        "\tgroup.writePathEntry(\"LastVideoUrl\", m_lastVideoUrl.toString());",
        "\tgroup.writePathEntry(\"LastVideoUrl\", m_lastVideoUrl.toLocalFile());",
        "application.cpp saveConfig video url",
    )

    text = replace_once(
        text,
        "\topenDlg.setModal(true);\n\topenDlg.selectUrl(m_lastVideoUrl);",
        "\topenDlg.setModal(true);\n\tQUrl lastVideoDialogUrl = m_lastVideoUrl;\n\tif(!lastVideoDialogUrl.isLocalFile() || lastVideoDialogUrl.toLocalFile().isEmpty())\n\t\tlastVideoDialogUrl = QUrl::fromLocalFile(QDir::homePath());\n\tconst QFileInfo lastVideoInfo(lastVideoDialogUrl.toLocalFile());\n\tif(lastVideoInfo.isDir())\n\t\topenDlg.setDirectory(lastVideoInfo.absoluteFilePath());\n\telse\n\t\topenDlg.selectUrl(lastVideoDialogUrl);",
        "application.cpp openVideo dialog dir",
    )

    path.write_text(text, encoding="utf-8")
    print("subtitlecomposer src/application.cpp: patched")


def patch_application_subtitle_cpp(root: Path) -> None:
    path = root / "src/application_subtitle.cpp"
    text = path.read_text(encoding="utf-8")
    if "SUBTITLECOMPOSER_ANDROID_APPLICATION_SUBTITLE_CPP" in text:
        print("subtitlecomposer src/application_subtitle.cpp: already patched")
        return

    open_anchor = "\topenDlg.setModal(true);\n\topenDlg.selectUrl(m_lastSubtitleUrl);"
    open_repl = (
        "\topenDlg.setModal(true);\n"
        "\tQUrl openUrl = m_lastSubtitleUrl;\n"
        "\tif(!openUrl.isLocalFile() || openUrl.toLocalFile().isEmpty())\n"
        "\t\topenUrl = QUrl::fromLocalFile(QDir::homePath());\n"
        "\tconst QFileInfo openInfo(openUrl.toLocalFile());\n"
        "\tif(openInfo.isDir())\n"
        "\t\topenDlg.setDirectory(openInfo.absoluteFilePath());\n"
        "\telse\n"
        "\t\topenDlg.selectUrl(openUrl);"
    )
    if text.count(open_anchor) != 2:
        raise SystemExit(f"ERROR: Expected 2 openSubtitle dialog anchors, got {text.count(open_anchor)}")
    text = text.replace(open_anchor, open_repl)

    save_anchor = (
        "\tsaveDlg.setModal(true);\n"
        "\tsaveDlg.setAcceptMode(QFileDialog::AcceptSave);\n"
        "\tsaveDlg.setDirectory(QFileInfo(m_lastSubtitleUrl.toLocalFile()).absoluteDir());\n"
        "\tsaveDlg.selectNameFilter(FormatManager::instance().defaultOutput()->dialogFilter());"
    )
    save_repl = (
        "\t// SUBTITLECOMPOSER_ANDROID_APPLICATION_SUBTITLE_CPP\n"
        "\tsaveDlg.setModal(true);\n"
        "\tsaveDlg.setAcceptMode(QFileDialog::AcceptSave);\n"
        "\tconst QFileInfo lastSubInfo(m_lastSubtitleUrl.toLocalFile());\n"
        "\tQString saveDir = lastSubInfo.isDir() ? lastSubInfo.absoluteFilePath() : lastSubInfo.absolutePath();\n"
        "\tif(saveDir.isEmpty() || !QFileInfo(saveDir).isDir() || !QFileInfo(saveDir).isWritable())\n"
        "\t\tsaveDir = QDir::homePath();\n"
        "\tsaveDlg.setDirectory(saveDir);\n"
        "\tsaveDlg.selectNameFilter(FormatManager::instance().defaultOutput()->dialogFilter());"
    )
    if text.count(save_anchor) != 2:
        raise SystemExit(f"ERROR: Expected 2 saveSubtitle dialog anchors, got {text.count(save_anchor)}")
    text = text.replace(save_anchor, save_repl)

    saved_url_anchor = "\t\tconst QUrl url = saveDlg.selectedUrls().constFirst();"
    if text.count(saved_url_anchor) != 2:
        raise SystemExit(f"ERROR: Expected 2 selectedUrls anchors, got {text.count(saved_url_anchor)}")
    text = text.replace(
        saved_url_anchor,
        saved_url_anchor + "\n\t\tm_lastSubtitleUrl = url;",
    )

    old_split = """\tQStringList args;
\targs << splitUrl.toString(QUrl::PreferLocalFile);
\tif(m_translationMode)
\t\targs << splitTrUrl.toString(QUrl::PreferLocalFile);

\tif(!QProcess::startDetached(applicationName(), args)) {
\t\tKMessageBox::error(m_mainWindow, m_translationMode
\t\t\t? i18n("Could not open a new Subtitle Composer window.\\n" "The split part was saved as %1.", splitUrl.path())
\t\t\t: i18n("Could not open a new Subtitle Composer window.\\n" "The split parts were saved as %1 and %2.", splitUrl.path(), splitTrUrl.path()));
\t}"""
    new_split = """#ifdef Q_OS_ANDROID
\tKMessageBox::information(m_mainWindow, m_translationMode
\t\t? i18n("The split part was saved as %1.", splitUrl.path())
\t\t: i18n("The split parts were saved as %1 and %2.", splitUrl.path(), splitTrUrl.path()));
#else
\tQStringList args;
\targs << splitUrl.toString(QUrl::PreferLocalFile);
\tif(m_translationMode)
\t\targs << splitTrUrl.toString(QUrl::PreferLocalFile);

\tif(!QProcess::startDetached(applicationName(), args)) {
\t\tKMessageBox::error(m_mainWindow, m_translationMode
\t\t\t? i18n("Could not open a new Subtitle Composer window.\\n" "The split part was saved as %1.", splitUrl.path())
\t\t\t: i18n("Could not open a new Subtitle Composer window.\\n" "The split parts were saved as %1 and %2.", splitUrl.path(), splitTrUrl.path()));
\t}
#endif"""
    text = replace_once(text, old_split, new_split, "application_subtitle.cpp splitSubtitle QProcess")

    path.write_text(text, encoding="utf-8")
    print("subtitlecomposer src/application_subtitle.cpp: patched")


def patch_commondefs_cpp(root: Path) -> None:
    path = root / "src/helpers/commondefs.cpp"
    text = path.read_text(encoding="utf-8")
    if "SUBTITLECOMPOSER_ANDROID_COMMONDEFS_CPP" in text:
        print("subtitlecomposer src/helpers/commondefs.cpp: already patched")
        return

    text = replace_once(
        text,
        "#include <QDBusInterface>\n#include <QDBusReply>",
        "#ifndef Q_OS_ANDROID\n#include <QDBusInterface>\n#include <QDBusReply>\n#endif",
        "commondefs.cpp DBus includes",
    )

    text = replace_once(
        text,
        "bool\nSystem::makeUrlReachable(QUrl *url)\n{\n\tif(url->isLocalFile())\n\t\treturn true;\n\n\tQUrl parentUrl = url->adjusted(QUrl::RemoveFilename | QUrl::StripTrailingSlash);",
        "bool\nSystem::makeUrlReachable(QUrl *url)\n{\n\tif(url->isLocalFile())\n\t\treturn true;\n#ifdef Q_OS_ANDROID\n\t// SUBTITLECOMPOSER_ANDROID_COMMONDEFS_CPP\n\treturn false;\n#else\n\tQUrl parentUrl = url->adjusted(QUrl::RemoveFilename | QUrl::StripTrailingSlash);",
        "commondefs.cpp makeUrlReachable start",
    )

    text = replace_once(
        text,
        "\t*url = QUrl::fromLocalFile(QDir(reply.value()).filePath(filename));\n\treturn true;\n}",
        "\t*url = QUrl::fromLocalFile(QDir(reply.value()).filePath(filename));\n\treturn true;\n#endif\n}",
        "commondefs.cpp makeUrlReachable end",
    )

    path.write_text(text, encoding="utf-8")
    print("subtitlecomposer src/helpers/commondefs.cpp: patched")


def patch_richdocumenteditor_cpp(root: Path) -> None:
    path = root / "src/core/richtext/richdocumenteditor.cpp"
    text = path.read_text(encoding="utf-8")
    if "SUBTITLECOMPOSER_ANDROID_RICHDOCUMENTEDITOR_CPP" in text:
        print("subtitlecomposer src/core/richtext/richdocumenteditor.cpp: already patched")
        return

    text = replace_once(
        text,
        "#include <private/qguiapplication_p.h>\n#include <qpa/qplatformtheme.h>",
        """// SUBTITLECOMPOSER_ANDROID_RICHDOCUMENTEDITOR_CPP
#ifndef Q_OS_ANDROID
#include <private/qguiapplication_p.h>
#include <qpa/qplatformtheme.h>
#else
namespace {
constexpr int kScMacKeyboardScheme = 0;
constexpr int kScWindowsKeyboardScheme = 1;
constexpr int kScX11KeyboardScheme = 2;
constexpr int kScKdeKeyboardScheme = 3;
constexpr int kScGnomeKeyboardScheme = 4;
constexpr int kScCdeKeyboardScheme = 5;
constexpr int kScAndroidKeyboardScheme = 8;
}
#endif
#ifdef Q_OS_ANDROID
#define SC_MAC_KEYBOARD_SCHEME kScMacKeyboardScheme
#define SC_WINDOWS_KEYBOARD_SCHEME kScWindowsKeyboardScheme
#define SC_X11_KEYBOARD_SCHEME kScX11KeyboardScheme
#else
#define SC_MAC_KEYBOARD_SCHEME QPlatformTheme::MacKeyboardScheme
#define SC_WINDOWS_KEYBOARD_SCHEME QPlatformTheme::WindowsKeyboardScheme
#define SC_X11_KEYBOARD_SCHEME QPlatformTheme::X11KeyboardScheme
#endif""",
        "richdocumenteditor.cpp private includes",
    )

    text = replace_once(
        text,
        """void
RichDocumentEditor::init()
{
\tupdateDisplayText();
\tif(const QPlatformTheme *theme = QGuiApplicationPrivate::platformTheme()) {
\t\tm_keyboardScheme = theme->themeHint(QPlatformTheme::KeyboardScheme).toInt();
\t}
\t// Generalize for X11
\tif(m_keyboardScheme == QPlatformTheme::KdeKeyboardScheme
\t\t|| m_keyboardScheme == QPlatformTheme::GnomeKeyboardScheme
\t\t|| m_keyboardScheme == QPlatformTheme::CdeKeyboardScheme) {
\t\tm_keyboardScheme = QPlatformTheme::X11KeyboardScheme;
\t}
}""",
        """void
RichDocumentEditor::init()
{
\tupdateDisplayText();
#ifdef Q_OS_ANDROID
\tm_keyboardScheme = kScAndroidKeyboardScheme;
#else
\tif(const QPlatformTheme *theme = QGuiApplicationPrivate::platformTheme()) {
\t\tm_keyboardScheme = theme->themeHint(QPlatformTheme::KeyboardScheme).toInt();
\t}
\t// Generalize for X11
\tif(m_keyboardScheme == QPlatformTheme::KdeKeyboardScheme
\t\t|| m_keyboardScheme == QPlatformTheme::GnomeKeyboardScheme
\t\t|| m_keyboardScheme == QPlatformTheme::CdeKeyboardScheme) {
\t\tm_keyboardScheme = QPlatformTheme::X11KeyboardScheme;
\t}
#endif
}""",
        "richdocumenteditor.cpp init()",
    )

    # Replace keyboard scheme references only in implementation code (after
    # `using namespace SubtitleComposer;`), leaving the #define header block intact.
    split_token = "using namespace SubtitleComposer;"
    split_idx = text.find(split_token)
    if split_idx < 0:
        raise SystemExit("ERROR: Anchor not found for richdocumenteditor.cpp using namespace")
    head, tail = text[:split_idx], text[split_idx:]
    tail = tail.replace("QPlatformTheme::X11KeyboardScheme", "SC_X11_KEYBOARD_SCHEME")
    tail = tail.replace("QPlatformTheme::WindowsKeyboardScheme", "SC_WINDOWS_KEYBOARD_SCHEME")
    tail = tail.replace("QPlatformTheme::MacKeyboardScheme", "SC_MAC_KEYBOARD_SCHEME")
    text = head + tail

    path.write_text(text, encoding="utf-8")
    print("subtitlecomposer src/core/richtext/richdocumenteditor.cpp: patched")


def patch_glrenderer_cpp(root: Path) -> None:
    path = root / "src/videoplayer/backend/glrenderer.cpp"
    text = path.read_text(encoding="utf-8")
    if "SUBTITLECOMPOSER_ANDROID_GLRENDERER_CPP" in text:
        print("subtitlecomposer src/videoplayer/backend/glrenderer.cpp: already patched")
        return

    text = replace_once(
        text,
        "#define DEBUG_GL 0\n#define FORCE_GLES 0\n#define OPENGL_CORE 0\n#define OPENGL_VER 2,0",
        "#define DEBUG_GL 0\n// SUBTITLECOMPOSER_ANDROID_GLRENDERER_CPP\n#if defined(Q_OS_ANDROID)\n#define FORCE_GLES 1\n#define OPENGL_CORE 0\n#define OPENGL_VER 3,0\n#else\n#define FORCE_GLES 0\n#define OPENGL_CORE 0\n#define OPENGL_VER 2,0\n#endif",
        "glrenderer.cpp FORCE_GLES/OPENGL_VER",
    )

    text = replace_once(
        text,
        "#define TEXTURE_U16_FORMAT 0x822A\n#else",
        "#define TEXTURE_U16_FORMAT 0x822A\n#ifndef GL_RED\n#define GL_RED 0x1903\n#endif\n#ifndef GL_R8\n#define GL_R8 0x8229\n#endif\n#ifndef GL_RGBA8\n#define GL_RGBA8 0x8058\n#endif\n#else",
        "glrenderer.cpp GLES GL constants",
    )

    text = replace_once(
        text,
        "\tif(m_texNeedInit) {\n\t\tasGL(glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_S, GL_CLAMP_TO_BORDER));\n\t\tasGL(glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_T, GL_CLAMP_TO_BORDER));\n\t\tstatic const float borderColor[] = { .0f, .0f, .0f, .0f };\n\t\tasGL(glTexParameterfv(GL_TEXTURE_2D, GL_TEXTURE_BORDER_COLOR, borderColor));\n\t\tasGL(glUniform1i(m_texOvr, ID_OVR));\n\t}",
        "\tif(m_texNeedInit) {\n#ifdef USE_GLES\n\t\tasGL(glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_S, GL_CLAMP_TO_EDGE));\n\t\tasGL(glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_T, GL_CLAMP_TO_EDGE));\n#else\n\t\tasGL(glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_S, GL_CLAMP_TO_BORDER));\n\t\tasGL(glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_T, GL_CLAMP_TO_BORDER));\n\t\tstatic const float borderColor[] = { .0f, .0f, .0f, .0f };\n\t\tasGL(glTexParameterfv(GL_TEXTURE_2D, GL_TEXTURE_BORDER_COLOR, borderColor));\n#endif\n\t\tasGL(glUniform1i(m_texOvr, ID_OVR));\n\t}",
        "glrenderer.cpp GLES overlay wrap",
    )

    path.write_text(text, encoding="utf-8")
    print("subtitlecomposer src/videoplayer/backend/glrenderer.cpp: patched")


def patch_translate(root: Path) -> None:
    for rel in ("src/translate/deeplengine.cpp", "src/translate/mintengine.cpp", "src/translate/googlecloudengine.cpp"):
        path = root / rel
        text = path.read_text(encoding="utf-8")
        if "SC_NO_OPENSSL" in text:
            print(f"subtitlecomposer {rel}: already patched")
            continue
        text = replace_once(
            text,
            "#include <openssl/bio.h>\n#include <openssl/evp.h>\n#include <openssl/pem.h>",
            "#ifndef SC_NO_OPENSSL\n#include <openssl/bio.h>\n#include <openssl/evp.h>\n#include <openssl/pem.h>\n#endif",
            f"{rel} OpenSSL includes",
        )
        if rel.endswith("googlecloudengine.cpp"):
            text = replace_once(
                text,
                "// The name of the function to free an EVP_MD_CTX changed in OpenSSL 1.1.0.\n#if OPENSSL_VERSION_NUMBER < 0x10100000L",
                "#ifndef SC_NO_OPENSSL\n// The name of the function to free an EVP_MD_CTX changed in OpenSSL 1.1.0.\n#if OPENSSL_VERSION_NUMBER < 0x10100000L",
                f"{rel} sign helper start",
            )
            text = replace_once(
                text,
                "\treturn signature;\n}\n\nstatic constexpr auto URLSafeBase64",
                """\treturn signature;
}
#else
static QByteArray
signStringWithPem(const QByteArray &str, const QByteArray &pem_contents, const void *digestType)
{
\tQ_UNUSED(str);
\tQ_UNUSED(pem_contents);
\tQ_UNUSED(digestType);
\tqWarning() << "OpenSSL support is not built";
\treturn QByteArray();
}
#endif

static constexpr auto URLSafeBase64""",
                f"{rel} sign helper fallback",
            )
            text = replace_once(
                text,
                "\tconst QByteArray body = header.toBase64(URLSafeBase64)\n\t\t\t+ '.' + payload.toBase64(URLSafeBase64);\n\tQByteArray sig = signStringWithPem(body, pem, EVP_sha256());",
                """#ifdef SC_NO_OPENSSL
\tQ_UNUSED(header);
\tQ_UNUSED(payload);
\tQ_UNUSED(pem);
\treturn QByteArray();
#else
\tconst QByteArray body = header.toBase64(URLSafeBase64)
\t\t\t+ '.' + payload.toBase64(URLSafeBase64);
\tQByteArray sig = signStringWithPem(body, pem, EVP_sha256());""",
                f"{rel} makeJWTAssertion start",
            )
            text = replace_once(
                text,
                "\tif(sig.isEmpty())\n\t\treturn QByteArray();\n\treturn body + '.' + sig.toBase64(URLSafeBase64);\n}",
                "\tif(sig.isEmpty())\n\t\treturn QByteArray();\n\treturn body + '.' + sig.toBase64(URLSafeBase64);\n#endif\n}",
                f"{rel} makeJWTAssertion end",
            )
        path.write_text(text, encoding="utf-8")
        print(f"subtitlecomposer {rel}: patched")


def main() -> None:
    if len(sys.argv) < 2:
        raise SystemExit("Usage: patch_subtitlecomposer.py <source-dir>")
    root = Path(sys.argv[1]).resolve()
    if not (root / "CMakeLists.txt").is_file():
        raise SystemExit(f"ERROR: {root} does not look like a Subtitle Composer source tree")
    patch_root_cmake(root)
    patch_src_cmake(root)
    patch_icons_cmake(root)
    patch_main_cpp(root)
    patch_application_cpp(root)
    patch_application_subtitle_cpp(root)
    patch_commondefs_cpp(root)
    patch_richdocumenteditor_cpp(root)
    patch_glrenderer_cpp(root)
    patch_translate(root)
    print("All Subtitle Composer Android patches applied successfully.")


if __name__ == "__main__":
    main()
