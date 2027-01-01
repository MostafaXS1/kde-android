#!/usr/bin/env python3
"""Idempotent Android integration patches for KDE Glaxnimate (0.6.70+):

1. CMakeLists.txt:
   - Omit Qt6::UiTools (from qttools, absent in android-qt611-ci) on Android since Python
     scripting and PluginUiDialog (the only QUiLoader user) are disabled.
2. src/gui/CMakeLists.txt:
   - Guard plugin_ui_dialog.cpp / Qt6::UiTools under non-Android or Python-enabled builds.
3. src/android/CMakeLists.txt:
   - Drop Qt6::UiTools, use qt_add_executable(glaxnimate_mobile), set PREFIX "lib" and
     QT_ANDROID_PACKAGE_SOURCE_DIR to android-glaxnimate; disable upstream ecm_add_android_apk.
4. src/core/glaxnimate/module/video/CMakeLists.txt:
   - Link FFmpeg from shared qt-common codecs prefix (FFMPEG_INSTALL_PREFIX) instead of
     find_package(Libav).
5. src/core/glaxnimate/module/cairo/CMakeLists.txt:
   - Link static Cairo + pixman/freetype/png/zlib from shared qt-common extra_media prefix.
6. src/trace/CMakeLists.txt:
   - Fix bundled Potrace add_subdirectory path (external/potrace lives at repo root).
7. data/CMakeLists.txt:
   - Skip breeze-icons git clone (full Breeze Dark icon theme is bundled via .rcc) and
     skip desktop-only inkscape icon generation on Android.
8. src/android/main.cpp:
   - Include plasma_android.h (Glaxnimate JNI symbols/title), replace AndroidStyle with
     native Breeze 6 QStyle + Plasma 6 Breeze Dark + PlasmaPopupWM, and register/use the
     bundled Breeze Dark .rcc icon theme.
9. src/android/main_window.cpp:
   - Add Android Settings button opening plasma_android::showAndroidSettingsDialog.
10. src/android/android_intent_handler.cpp:
    - Update JNI symbol to com.anything.glaxnimate.GlaxnimateActivity.openIntent.
"""

from pathlib import Path
import sys


def patch_root_cmake(root: Path) -> None:
    path = root / "CMakeLists.txt"
    text = path.read_text(encoding="utf-8")
    changed = False
    if "GLAXNIMATE_ANDROID_NO_UITOOLS" not in text:
        anchor = "find_package(Qt${QT_MAJOR_VERSION} COMPONENTS Core Widgets Xml UiTools Concurrent Network Svg REQUIRED)"
        if anchor not in text:
            raise SystemExit("ERROR: root CMakeLists.txt Qt find_package anchor not found")
        repl = """# GLAXNIMATE_ANDROID_NO_UITOOLS: Android builds omit Python scripting & PluginUiDialog,
# so Qt6::UiTools (qttools module) is not needed.
if(ANDROID)
    find_package(Qt${QT_MAJOR_VERSION} COMPONENTS Core Widgets Xml Concurrent Network Svg REQUIRED)
else()
    find_package(Qt${QT_MAJOR_VERSION} COMPONENTS Core Widgets Xml UiTools Concurrent Network Svg REQUIRED)
endif()"""
        text = text.replace(anchor, repl, 1)
        changed = True
    if "GLAXNIMATE_ANDROID_C_LANG" not in text:
        proj_anchor = "project(Glaxnimate VERSION 0.6.70 LANGUAGES CXX)"
        if proj_anchor not in text:
            raise SystemExit("ERROR: root CMakeLists.txt project() anchor not found")
        text = text.replace(
            proj_anchor,
            "# GLAXNIMATE_ANDROID_C_LANG: enable C for bundled potrace without CMakeCInformation hack\nproject(Glaxnimate VERSION 0.6.70 LANGUAGES C CXX)",
            1,
        )
        changed = True
    link_anchor = "file(CREATE_LINK ${CMAKE_CURRENT_BINARY_DIR}/locale ${CMAKE_CURRENT_BINARY_DIR}/share/locale SYMBOLIC)"
    if link_anchor in text and "file(MAKE_DIRECTORY ${CMAKE_CURRENT_BINARY_DIR}/share)" not in text:
        text = text.replace(
            link_anchor,
            "file(MAKE_DIRECTORY ${CMAKE_CURRENT_BINARY_DIR}/share)\n" + link_anchor,
            1,
        )
        changed = True
    if changed:
        path.write_text(text, encoding="utf-8")
        print("glaxnimate CMakeLists.txt: guarded Qt6::UiTools + enabled C language for Android")
    else:
        print("glaxnimate CMakeLists.txt: already patched")


def patch_gui_cmake(root: Path) -> None:
    path = root / "src/gui/CMakeLists.txt"
    text = path.read_text(encoding="utf-8")
    if "GLAXNIMATE_ANDROID_PLUGIN_UI" in text:
        print("glaxnimate src/gui/CMakeLists.txt: already patched")
        return

    src_line = "widgets/dialogs/plugin_ui_dialog.cpp\n"
    if src_line in text:
        text = text.replace(
            src_line,
            "# GLAXNIMATE_ANDROID_PLUGIN_UI: added conditionally (uses QtUiTools/QUiLoader)\n",
            1,
        )
    else:
        print("warning: src/gui/CMakeLists.txt plugin_ui_dialog.cpp source entry not found")

    add_lib_anchor = "add_library(GlaxnimateGui OBJECT ${SOURCES} ${SOURCES_UIS})"
    if add_lib_anchor not in text:
        raise SystemExit("ERROR: src/gui/CMakeLists.txt add_library(GlaxnimateGui ...) anchor not found")
    text = text.replace(
        add_lib_anchor,
        add_lib_anchor
        + """
# GLAXNIMATE_ANDROID_PLUGIN_UI
if(NOT ANDROID OR GLAXNIMATE_PYTHON_ENABLED)
    target_sources(GlaxnimateGui PRIVATE widgets/dialogs/plugin_ui_dialog.cpp)
endif()""",
        1,
    )

    link_line = "    Qt${QT_MAJOR_VERSION}::UiTools\n"
    if link_line in text:
        text = text.replace(
            link_line,
            "    # Qt${QT_MAJOR_VERSION}::UiTools linked below for non-Android builds\n",
            1,
        )
        tl_anchor = "    KF${KF_MAJOR}::Archive\n)"
        if tl_anchor not in text:
            raise SystemExit("ERROR: src/gui/CMakeLists.txt KF6::Archive link anchor not found")
        text = text.replace(
            tl_anchor,
            """    KF${KF_MAJOR}::Archive
)
if(NOT ANDROID)
    target_link_libraries(GlaxnimateGui PUBLIC Qt${QT_MAJOR_VERSION}::UiTools)
endif()""",
            1,
        )
    else:
        print("warning: src/gui/CMakeLists.txt Qt::UiTools link entry not found")

    path.write_text(text, encoding="utf-8")
    print("glaxnimate src/gui/CMakeLists.txt: guarded plugin_ui_dialog.cpp and Qt6::UiTools")


def patch_android_cmake(root: Path) -> None:
    path = root / "src/android/CMakeLists.txt"
    text = path.read_text(encoding="utf-8")
    if "GLAXNIMATE_ANDROID_QT6_APK" in text:
        print("glaxnimate src/android/CMakeLists.txt: already patched")
        return

    # Drop Qt::UiTools (not used by mobile UI and qttools is unavailable on Android CI)
    text = text.replace("    Qt${QT_VERSION_MAJOR}::UiTools\n", "", 1)

    # Use qt_add_executable so Qt6's Android executable finalizer generates
    # glaxnimate_mobile_prepare_apk_dir / glaxnimate_mobile_make_apk targets.
    exe_line = "add_executable(${PROJECT_SLUG}_mobile ${SOURCES})"
    if exe_line not in text:
        raise SystemExit("ERROR: src/android/CMakeLists.txt add_executable anchor not found")
    text = text.replace(exe_line, "qt_add_executable(${PROJECT_SLUG}_mobile ${SOURCES})", 1)

    android_link_anchor = """if (ANDROID)
    target_link_libraries(${PROJECT_SLUG}_mobile PUBLIC
        Qt${QT_VERSION_MAJOR}::Svg
    )
    target_link_libraries(${PROJECT_SLUG}_mobile PRIVATE Qt6::CorePrivate)
endif()"""
    if android_link_anchor not in text:
        raise SystemExit("ERROR: src/android/CMakeLists.txt Android link anchor not found")
    text = text.replace(
        android_link_anchor,
        """if (ANDROID)
    target_link_libraries(${PROJECT_SLUG}_mobile PUBLIC
        Qt${QT_VERSION_MAJOR}::Svg
    )
    target_link_libraries(${PROJECT_SLUG}_mobile PRIVATE Qt6::CorePrivate)
    # GLAXNIMATE_ANDROID_QT6_APK: package via Qt6 Android finalizer
    set_target_properties(${PROJECT_SLUG}_mobile PROPERTIES
        PREFIX "lib"
        QT_ANDROID_PACKAGE_SOURCE_DIR "${CMAKE_SOURCE_DIR}/android-glaxnimate"
        QT_ANDROID_MIN_SDK_VERSION 28
        QT_ANDROID_TARGET_SDK_VERSION 36
    )
endif()""",
        1,
    )

    install_anchor = "install(TARGETS ${PROJECT_SLUG}_mobile)"
    if install_anchor in text:
        text = text.replace(
            install_anchor,
            """install(TARGETS ${PROJECT_SLUG}_mobile
    RUNTIME DESTINATION bin
    LIBRARY DESTINATION lib
)""",
            1,
        )
    else:
        print("warning: src/android/CMakeLists.txt install(TARGETS) anchor not found")

    ecm_anchor = "    ecm_add_android_apk(${PROJECT_SLUG}_mobile ANDROID_DIR ${CMAKE_CURRENT_SOURCE_DIR}/android)"
    if ecm_anchor in text:
        text = text.replace(
            ecm_anchor,
            "    # GLAXNIMATE_ANDROID_QT6_APK: replaced upstream ecm_add_android_apk with QT_ANDROID_PACKAGE_SOURCE_DIR",
            1,
        )
    else:
        print("warning: src/android/CMakeLists.txt ecm_add_android_apk anchor not found")

    path.write_text(text, encoding="utf-8")
    print("glaxnimate src/android/CMakeLists.txt: qt_add_executable + QT_ANDROID_PACKAGE_SOURCE_DIR patched")


def patch_video_cmake(root: Path) -> None:
    path = root / "src/core/glaxnimate/module/video/CMakeLists.txt"
    text = path.read_text(encoding="utf-8")
    if "GLAXNIMATE_ANDROID_FFMPEG" in text:
        print("glaxnimate module/video/CMakeLists.txt: already patched")
        return
    anchor = "find_package(Libav COMPONENTS codec util format swscale REQUIRED)\ninclude_directories(${Libav_INCLUDE_DIRS})\ntarget_link_libraries(GlaxnimateVideo PUBLIC ${Libav_LIBRARIES} )"
    if anchor not in text:
        raise SystemExit("ERROR: module/video/CMakeLists.txt Libav anchor not found")
    repl = """# GLAXNIMATE_ANDROID_FFMPEG: link shared qt-common FFmpeg build via FFMPEG_INSTALL_PREFIX
if(DEFINED ENV{FFMPEG_INSTALL_PREFIX} AND NOT "$ENV{FFMPEG_INSTALL_PREFIX}" STREQUAL "")
    set(_GLAX_FFMPEG_PREFIX "$ENV{FFMPEG_INSTALL_PREFIX}")
    set(Libav_INCLUDE_DIRS "${_GLAX_FFMPEG_PREFIX}/include")
    set(Libav_LIBRARIES
        "${_GLAX_FFMPEG_PREFIX}/lib/libavformat.so"
        "${_GLAX_FFMPEG_PREFIX}/lib/libavcodec.so"
        "${_GLAX_FFMPEG_PREFIX}/lib/libavutil.so"
        "${_GLAX_FFMPEG_PREFIX}/lib/libswscale.so"
    )
    include_directories(${Libav_INCLUDE_DIRS})
    target_link_libraries(GlaxnimateVideo PUBLIC ${Libav_LIBRARIES})
else()
    find_package(Libav COMPONENTS codec util format swscale REQUIRED)
    include_directories(${Libav_INCLUDE_DIRS})
    target_link_libraries(GlaxnimateVideo PUBLIC ${Libav_LIBRARIES} )
endif()"""
    text = text.replace(anchor, repl, 1)
    path.write_text(text, encoding="utf-8")
    print("glaxnimate module/video/CMakeLists.txt: FFMPEG_INSTALL_PREFIX linking patched")


def patch_cairo_cmake(root: Path) -> None:
    path = root / "src/core/glaxnimate/module/cairo/CMakeLists.txt"
    text = path.read_text(encoding="utf-8")
    if "GLAXNIMATE_ANDROID_CAIRO" in text:
        print("glaxnimate module/cairo/CMakeLists.txt: already patched")
        return
    anchor = "find_package(PkgConfig REQUIRED)\npkg_check_modules(CAIRO REQUIRED cairo)\n\ntarget_link_libraries(GlaxnimateCairo PUBLIC ${CAIRO_LIBRARIES})"
    if anchor not in text:
        raise SystemExit("ERROR: module/cairo/CMakeLists.txt pkg_check_modules anchor not found")
    repl = """# GLAXNIMATE_ANDROID_CAIRO: link static cairo + transitive deps from extra_media / Craft
find_package(PkgConfig REQUIRED)
pkg_check_modules(CAIRO REQUIRED cairo)
target_include_directories(GlaxnimateCairo PUBLIC ${CAIRO_INCLUDE_DIRS})
target_link_directories(GlaxnimateCairo PUBLIC ${CAIRO_LIBRARY_DIRS})
if(DEFINED ENV{EXTRA_MEDIA_PREFIX} AND NOT "$ENV{EXTRA_MEDIA_PREFIX}" STREQUAL "")
    target_include_directories(GlaxnimateCairo PUBLIC "$ENV{EXTRA_MEDIA_PREFIX}/include")
    target_link_directories(GlaxnimateCairo PUBLIC "$ENV{EXTRA_MEDIA_PREFIX}/lib")
endif()
target_link_libraries(GlaxnimateCairo PUBLIC ${CAIRO_LIBRARIES})
if(DEFINED ENV{EXTRA_MEDIA_PREFIX} AND NOT "$ENV{EXTRA_MEDIA_PREFIX}" STREQUAL "")
    if(EXISTS "$ENV{EXTRA_MEDIA_PREFIX}/lib/libpixman-1.a")
        target_link_libraries(GlaxnimateCairo PUBLIC "$ENV{EXTRA_MEDIA_PREFIX}/lib/libpixman-1.a")
    endif()
endif()
find_package(Freetype QUIET)
if(TARGET Freetype::Freetype)
    target_link_libraries(GlaxnimateCairo PUBLIC Freetype::Freetype)
endif()
pkg_check_modules(CAIRO_FREETYPE QUIET freetype2)
if(CAIRO_FREETYPE_FOUND)
    target_include_directories(GlaxnimateCairo PUBLIC ${CAIRO_FREETYPE_INCLUDE_DIRS})
    target_link_directories(GlaxnimateCairo PUBLIC ${CAIRO_FREETYPE_LIBRARY_DIRS})
    target_link_libraries(GlaxnimateCairo PUBLIC ${CAIRO_FREETYPE_LIBRARIES})
endif()
find_package(PNG QUIET)
if(TARGET PNG::PNG)
    target_link_libraries(GlaxnimateCairo PUBLIC PNG::PNG)
endif()
pkg_check_modules(CAIRO_PNG QUIET libpng libpng16)
if(CAIRO_PNG_FOUND)
    target_include_directories(GlaxnimateCairo PUBLIC ${CAIRO_PNG_INCLUDE_DIRS})
    target_link_directories(GlaxnimateCairo PUBLIC ${CAIRO_PNG_LIBRARY_DIRS})
    target_link_libraries(GlaxnimateCairo PUBLIC ${CAIRO_PNG_LIBRARIES})
endif()
find_package(ZLIB REQUIRED)
target_link_libraries(GlaxnimateCairo PUBLIC ZLIB::ZLIB)"""
    text = text.replace(anchor, repl, 1)
    path.write_text(text, encoding="utf-8")
    print("glaxnimate module/cairo/CMakeLists.txt: static Cairo linking patched")


def patch_trace_cmake(root: Path) -> None:
    path = root / "src/trace/CMakeLists.txt"
    text = path.read_text(encoding="utf-8")
    if "GLAXNIMATE_ANDROID_BUNDLED_POTRACE" in text:
        print("glaxnimate src/trace/CMakeLists.txt: already patched")
        return
    anchor = """    set(CMAKE_C_COMPILE_OBJECT ${CMAKE_CXX_COMPILE_OBJECT})
    add_subdirectory(external/potrace/)
    set(Potrace_LIBRARIES potrace)
    set(Potrace_INCLUDE_DIRS external/potrace/src/)"""
    if anchor not in text:
        raise SystemExit("ERROR: src/trace/CMakeLists.txt external/potrace anchor not found")
    text = text.replace(
        anchor,
        """    # GLAXNIMATE_ANDROID_BUNDLED_POTRACE: external/potrace is at repo root and root project enables C
    add_subdirectory(${CMAKE_SOURCE_DIR}/external/potrace ${CMAKE_CURRENT_BINARY_DIR}/external/potrace)
    set(Potrace_LIBRARIES potrace)
    set(Potrace_INCLUDE_DIRS ${CMAKE_SOURCE_DIR}/external/potrace/src)""",
        1,
    )
    path.write_text(text, encoding="utf-8")
    print("glaxnimate src/trace/CMakeLists.txt: bundled potrace path patched")

    potrace_cmake = root / "external/potrace/CMakeLists.txt"
    if potrace_cmake.is_file():
        pt = potrace_cmake.read_text(encoding="utf-8")
        if "GLAXNIMATE_ANDROID_POTRACE_STATIC" not in pt:
            lib_anchor = "add_library(potrace ${SOURCES})"
            if lib_anchor in pt:
                pt = pt.replace(
                    lib_anchor,
                    "# GLAXNIMATE_ANDROID_POTRACE_STATIC: force static libpotrace for single-APK packaging\nadd_library(potrace STATIC ${SOURCES})",
                    1,
                )
                potrace_cmake.write_text(pt, encoding="utf-8")
                print("glaxnimate external/potrace/CMakeLists.txt: forced STATIC library")
            else:
                print("warning: external/potrace/CMakeLists.txt add_library anchor not found")
    else:
        print("warning: external/potrace/CMakeLists.txt not found; skipping static patch")


def patch_data_cmake(root: Path) -> None:
    path = root / "data/CMakeLists.txt"
    text = path.read_text(encoding="utf-8")
    if "GLAXNIMATE_ANDROID_DATA" in text:
        print("glaxnimate data/CMakeLists.txt: already patched")
        return
    clone_line = "execute_process(COMMAND ${GIT_EXECUTABLE} clone --depth 1 --branch master https://invent.kde.org/frameworks/breeze-icons.git ${_BREEZEICONS_DIR})"
    if clone_line in text:
        text = text.replace(
            clone_line,
            "# GLAXNIMATE_ANDROID_DATA: full Breeze Dark .rcc theme is bundled by qt-common; skip clone",
            1,
        )
    else:
        print("warning: data/CMakeLists.txt breeze-icons clone line not found")

    inkscape_cmd = """add_custom_command(
    OUTPUT ${PNG_ICON}
    COMMAND inkscape ${CMAKE_CURRENT_SOURCE_DIR}/logo/logo.svg -o ${PNG_ICON}
    DEPENDS ${CMAKE_CURRENT_SOURCE_DIR}/logo/logo.svg
)"""
    if inkscape_cmd in text:
        text = text.replace(
            inkscape_cmd,
            """# GLAXNIMATE_ANDROID_DATA: data/images/glaxnimate.png is checked in upstream; skip inkscape
if ( NOT ANDROID )
add_custom_command(
    OUTPUT ${PNG_ICON}
    COMMAND inkscape ${CMAKE_CURRENT_SOURCE_DIR}/logo/logo.svg -o ${PNG_ICON}
    DEPENDS ${CMAKE_CURRENT_SOURCE_DIR}/logo/logo.svg
)
endif()""",
            1,
        )
    else:
        print("warning: data/CMakeLists.txt inkscape add_custom_command block not found")

    inkscape_run = """if ( NOT EXISTS ${PNG_ICON} )
    execute_process(
        COMMAND inkscape ${CMAKE_CURRENT_SOURCE_DIR}/logo/logo.svg -o ${PNG_ICON}
    )
endif()"""
    if inkscape_run in text:
        text = text.replace(
            inkscape_run,
            """if ( NOT ANDROID AND NOT EXISTS ${PNG_ICON} )
    execute_process(
        COMMAND inkscape ${CMAKE_CURRENT_SOURCE_DIR}/logo/logo.svg -o ${PNG_ICON}
    )
endif()""",
            1,
        )
    path.write_text(text, encoding="utf-8")
    print("glaxnimate data/CMakeLists.txt: skipped breeze clone and inkscape icon generation on Android")


def patch_android_main(root: Path) -> None:
    path = root / "src/android/main.cpp"
    text = path.read_text(encoding="utf-8")
    if "GLAXNIMATE_ANDROID_PLASMA_BREEZE" in text:
        print("glaxnimate src/android/main.cpp: already patched")
        return

    inc_anchor = '#include "glaxnimate/module/module.hpp"'
    if inc_anchor not in text:
        raise SystemExit("ERROR: src/android/main.cpp include anchor not found")
    inc_repl = """#include "glaxnimate/module/module.hpp"

#include <QDir>
#include <QFile>
#include <QResource>
#include <QStringList>

#define PLASMA_ANDROID_JNI_CLASS "com/anything/glaxnimate/GlaxnimateActivity"
#define PLASMA_ANDROID_NATIVE_HANDLE_BACK_SYMBOL Java_com_anything_glaxnimate_GlaxnimateActivity_nativeHandleBack
#define PLASMA_ANDROID_APP_TITLE "Glaxnimate"
#include "../plasma_android.h"
"""
    text = text.replace(inc_anchor, inc_repl, 1)

    style_start = text.index("    app.setStyle(new AndroidStyle);")
    style_end = text.index("    app.initialize();", style_start)
    orig_style_block = text[style_start:style_end]

    android_style_block = """#ifdef Q_OS_ANDROID
    // GLAXNIMATE_ANDROID_PLASMA_BREEZE: native Breeze 6 QStyle + Plasma 6 Breeze Dark + PlasmaPopupWM
    {
        const QString iconsBase = QString::fromLocal8Bit(qgetenv("HOME")) + QStringLiteral("/icons");
        const QString breezeDarkRcc = iconsBase + QStringLiteral("/breeze/breeze-icons-dark.rcc");
        if (QFile::exists(breezeDarkRcc)) {
            if (!QResource::registerResource(breezeDarkRcc, QStringLiteral("/icons/breeze"))) {
                QResource::registerResource(breezeDarkRcc);
            }
            QResource::registerResource(breezeDarkRcc, QStringLiteral("/icons/breeze-dark"));
        }
    }
    plasma_android::setupPlasmaAndPopupWM(app);
#else
""" + orig_style_block.rstrip() + """
#endif

"""
    text = text[:style_start] + android_style_block + text[style_end:]

    icon_anchor = """#ifdef Q_OS_ANDROID
    QIcon::setThemeSearchPaths({QStringLiteral("assets:/share/glaxnimate/glaxnimate")});
#endif
    QIcon::setThemeName("breeze-internal");"""
    if icon_anchor not in text:
        raise SystemExit("ERROR: src/android/main.cpp icon theme anchor not found")
    icon_repl = """#ifdef Q_OS_ANDROID
    {
        QStringList iconPaths;
        const QString homeIcons = QString::fromLocal8Bit(qgetenv("HOME")) + QStringLiteral("/icons");
        if (QDir(homeIcons).exists()) {
            iconPaths << homeIcons;
        }
        iconPaths << QStringLiteral(":/icons")
                  << QStringLiteral(":/icons/breeze-dark")
                  << QStringLiteral(":/icons/breeze")
                  << QStringLiteral("assets:/share/glaxnimate/glaxnimate");
        QIcon::setThemeSearchPaths(iconPaths);
        QIcon::setThemeName(QStringLiteral("breeze-dark"));
        QIcon::setFallbackThemeName(QStringLiteral("breeze-internal"));
    }
#else
    QIcon::setThemeName("breeze-internal");
#endif"""
    text = text.replace(icon_anchor, icon_repl, 1)
    path.write_text(text, encoding="utf-8")
    print("glaxnimate src/android/main.cpp: plasma_android.h + Breeze Dark theme + PlasmaPopupWM patched")


def patch_android_main_window(root: Path) -> None:
    path = root / "src/android/main_window.cpp"
    text = path.read_text(encoding="utf-8")
    if "GLAXNIMATE_ANDROID_SETTINGS_BUTTON" in text:
        print("glaxnimate src/android/main_window.cpp: already patched")
        return

    inc_anchor = '#include "better_toolbox_widget.hpp"'
    if inc_anchor not in text:
        raise SystemExit("ERROR: src/android/main_window.cpp include anchor not found")
    text = text.replace(
        inc_anchor,
        inc_anchor
        + """
#define PLASMA_ANDROID_JNI_CLASS "com/anything/glaxnimate/GlaxnimateActivity"
#define PLASMA_ANDROID_APP_TITLE "Glaxnimate"
#define PLASMA_ANDROID_NO_JNI_BACK 1
#include "../plasma_android.h"
""",
        1,
    )

    help_anchor = """        auto help = new QAction(QIcon::fromTheme("question"), i18n("Help"), parent);
        layout_edit_actions->addWidget(action_button(help));
        connect(help, &QAction::triggered, parent, [this]{
            HelpDialog(parent).exec();
        });"""
    if help_anchor not in text:
        raise SystemExit("ERROR: src/android/main_window.cpp Help action anchor not found")
    text = text.replace(
        help_anchor,
        help_anchor
        + """
#ifdef Q_OS_ANDROID
        // GLAXNIMATE_ANDROID_SETTINGS_BUTTON
        parent->setProperty("_plasma_android_btn_added", true);
        auto android_settings = new QAction(QIcon::fromTheme(QStringLiteral("preferences-system")), i18n("Android"), parent);
        layout_edit_actions->addWidget(action_button(android_settings));
        connect(android_settings, &QAction::triggered, parent, [this]{
            plasma_android::showAndroidSettingsDialog(parent);
        });
#endif""",
        1,
    )
    path.write_text(text, encoding="utf-8")
    print("glaxnimate src/android/main_window.cpp: Android Settings button patched")


def patch_qtcolorwidgets_versioning(root: Path) -> None:
    path = root / "external/Qt-Color-Widgets/cmake/modules/ProjectVersioning.cmake"
    if not path.is_file():
        print("warning: Qt-Color-Widgets ProjectVersioning.cmake not found (submodule missing); skipping")
        return
    text = path.read_text(encoding="utf-8")
    if "GLAXNIMATE_ANDROID_CPP" in text:
        print("glaxnimate Qt-Color-Widgets ProjectVersioning.cmake: already patched")
        return
    old = '"${CMAKE_BINARY_DIR}/${i_versioned_entity}_version.c"'
    new = '"${CMAKE_BINARY_DIR}/${i_versioned_entity}_version.cpp"'
    if old not in text:
        print("warning: Qt-Color-Widgets ProjectVersioning.cmake output anchor not found; skipping")
        return
    text = text.replace(
        "  configure_file(\n\t\"${sourceFileTemplate}\"",
        "  # GLAXNIMATE_ANDROID_CPP: compile generated version info as C++ (includes Qt/QtColorWidgets headers)\n  configure_file(\n\t\"${sourceFileTemplate}\"",
        1,
    )
    text = text.replace(old, new)
    path.write_text(text, encoding="utf-8")
    print("glaxnimate Qt-Color-Widgets ProjectVersioning.cmake: generated version source as .cpp")


def patch_intent_handler(root: Path) -> None:
    path = root / "src/android/android_intent_handler.cpp"
    text = path.read_text(encoding="utf-8")
    old = "Java_org_mattbas_glaxnimate_GlaxnimateActivity_openIntent"
    new = "Java_com_anything_glaxnimate_GlaxnimateActivity_openIntent"
    if new in text:
        print("glaxnimate src/android/android_intent_handler.cpp: already patched")
        return
    if old not in text:
        raise SystemExit("ERROR: src/android/android_intent_handler.cpp JNI symbol anchor not found")
    text = text.replace(old, new, 1)
    path.write_text(text, encoding="utf-8")
    print("glaxnimate src/android/android_intent_handler.cpp: JNI openIntent symbol patched")


def main() -> int:
    if len(sys.argv) != 2:
        print("Usage: patch_glaxnimate.py <glaxnimate-source-dir>", file=sys.stderr)
        return 2
    root = Path(sys.argv[1])
    patch_root_cmake(root)
    patch_gui_cmake(root)
    patch_android_cmake(root)
    patch_video_cmake(root)
    patch_cairo_cmake(root)
    patch_trace_cmake(root)
    patch_data_cmake(root)
    patch_android_main(root)
    patch_android_main_window(root)
    patch_intent_handler(root)
    patch_qtcolorwidgets_versioning(root)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
