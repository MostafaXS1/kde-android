#!/usr/bin/env python3
"""Idempotent Android integration patches for KDE Glaxnimate (0.6.70+):

1. CMakeLists.txt:
   - Honor explicit MOBILE_UI (adapter builds full desktop Widgets UI on Android).
   - Omit Qt6::UiTools (absent in android-qt611-ci) on Android since Python scripting
     and PluginUiDialog (the only QUiLoader user) are disabled.
   - Add KF6::ConfigWidgets (KConfigDialog/KColorSchemeManager/KColorSchemeMenu).
2. src/CMakeLists.txt:
   - Package the desktop `glaxnimate` target as a Qt6 Android executable using
     qt_add_executable with PREFIX "lib" and QT_ANDROID_PACKAGE_SOURCE_DIR, linking
     Qt6::CorePrivate, android_intent_handler, and emoji_images on Android.
3. src/gui/CMakeLists.txt:
   - Guard plugin_ui_dialog.cpp / Qt6::UiTools under non-Android or Python-enabled builds.
   - Always compile script_console.cpp for desktop UI (needed by GlaxnimateWindow).
4. src/core/glaxnimate/module/video/CMakeLists.txt:
   - Link FFmpeg from shared qt-common codecs prefix (FFMPEG_INSTALL_PREFIX).
5. src/core/glaxnimate/module/cairo/CMakeLists.txt:
   - Link static Cairo + pixman/freetype/png/zlib from shared qt-common extra_media prefix.
6. src/trace/CMakeLists.txt:
   - Fix bundled Potrace add_subdirectory path and force static libpotrace.
7. data/CMakeLists.txt:
   - Skip per-icon breeze-internal extraction (full Breeze Dark .rcc is bundled via qt-common).
   - Skip desktop-only inkscape icon generation on Android.
   - Install data/emoji/sets.json and download Noto emoji assets for desktop Android.
8. src/gui/main.cpp:
   - Full desktop UI on Android: plasma_android.h (Glaxnimate JNI symbols/title),
     native Breeze 6 QStyle + Breeze Dark palette + PlasmaPopupWM, bundled Breeze Dark
     .rcc theme, guarded PythonEngine/KStyleManager/splash/startup dialog, VIEW intents.
9. src/gui/glaxnimate_app.cpp:
   - Prefer extracted internal share dir for data_file(), keep backups in app-private storage.
10. src/core/glaxnimate/utils/data_paths.cpp:
    - Use internal app-private data roots and extracted share dir on Android.
11. src/gui/widgets/dialogs/import_export_dialog.hpp:
    - Use in-process Qt file dialog inside PlasmaPopupWM on Android (POSIX paths).
12. src/gui/widgets/dialogs/gw_impl_ui.cpp:
    - Use desktop medium layout on Android (docks + timeline + toolbars, no mobile layout).
13. src/gui/widgets/docks/script_console.cpp:
    - Stub PluginUiDialog creation when Python scripting (QtUiTools) is disabled.
14. src/android/CMakeLists.txt / main.cpp / main_window.cpp / intent handler:
    - Keep upstream mobile target patches idempotent and JNI symbol com.anything.glaxnimate.
"""

from pathlib import Path
import sys


def patch_root_cmake(root: Path) -> None:
    path = root / "CMakeLists.txt"
    text = path.read_text(encoding="utf-8")
    changed = False

    # 1a. Enable C for bundled potrace.
    if "GLAXNIMATE_ANDROID_C_LANG" not in text:
        proj_anchor = "project(Glaxnimate VERSION 0.6.70 LANGUAGES CXX)"
        if proj_anchor not in text:
            raise SystemExit("ERROR: root CMakeLists.txt project() anchor not found")
        text = text.replace(
            proj_anchor,
            "# GLAXNIMATE_ANDROID_C_LANG: enable C for bundled potrace without CMakeCInformation hack\n"
            "project(Glaxnimate VERSION 0.6.70 LANGUAGES C CXX)",
            1,
        )
        changed = True

    # 1b. Do not force mobile UI on Android; adapter builds full desktop UI with -DMOBILE_UI=OFF.
    force_mobile = "if (ANDROID)\n    set(MOBILE_UI ON)\nendif()"
    if force_mobile in text:
        text = text.replace(
            force_mobile,
            "# GLAXNIMATE_ANDROID_DESKTOP_UI: honor explicit -DMOBILE_UI=OFF (full desktop Widgets UI)",
            1,
        )
        changed = True
    elif "GLAXNIMATE_ANDROID_DESKTOP_UI" not in text:
        raise SystemExit("ERROR: root CMakeLists.txt Android MOBILE_UI override anchor not found")

    # 1c. Guard Qt6::UiTools on Android.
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

    # 1d. Add ConfigWidgets KF6 component for desktop UI (KConfigDialog/KColorSchemeManager).
    kf_anchor = """    Completion
    IconThemes
    Config
)"""
    if "GLAXNIMATE_ANDROID_CONFIGWIDGETS" not in text and kf_anchor in text:
        text = text.replace(
            kf_anchor,
            """    Completion
    IconThemes
    Config
    # GLAXNIMATE_ANDROID_CONFIGWIDGETS: desktop window uses KConfigDialog/KColorSchemeManager
    ConfigWidgets
)""",
            1,
        )
        changed = True

    # 1e. Ensure build-tree share/ directory exists before locale symlink.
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
        print("glaxnimate CMakeLists.txt: desktop UI / UiTools / C lang / ConfigWidgets patched")
    else:
        print("glaxnimate CMakeLists.txt: already patched")


def patch_desktop_target_cmake(root: Path) -> None:
    path = root / "src/CMakeLists.txt"
    text = path.read_text(encoding="utf-8")
    changed = False

    anchor_exe = "    add_executable(${PROJECT_SLUG} WIN32)\n"
    if "GLAXNIMATE_ANDROID_DESKTOP_TARGET" not in text:
        if anchor_exe not in text:
            raise SystemExit("ERROR: src/CMakeLists.txt add_executable anchor not found")
        repl_exe = """    # GLAXNIMATE_ANDROID_DESKTOP_TARGET: package full desktop UI as Qt6 Android executable
    if ( ANDROID )
        qt_add_executable(${PROJECT_SLUG} WIN32
            ${CMAKE_SOURCE_DIR}/src/android/android_intent_handler.cpp
            ${CMAKE_SOURCE_DIR}/src/android/android_intent_handler.hpp
        )
    else()
        add_executable(${PROJECT_SLUG} WIN32)
    endif()
"""
        text = text.replace(anchor_exe, repl_exe, 1)
        changed = True

    # Qt6 Android qt_add_executable() internally calls keyword target_link_libraries(),
    # so all uses on ${PROJECT_SLUG} must use the keyword signature.
    old_links = """    target_link_libraries(${PROJECT_SLUG} Glaxnimate::Core Glaxnimate::Gui Glaxnimate::Plugin QtColorWidgets)
    if ( GLAXNIMATE_PYTHON_ENABLED )
        target_link_libraries(${PROJECT_SLUG} GlaxnimatePythonEmbed)
    endif()

    target_link_libraries(${PROJECT_SLUG} Glaxnimate::Trace)"""
    if "GLAXNIMATE_ANDROID_KEYWORD_TLL" not in text:
        if old_links not in text:
            raise SystemExit("ERROR: src/CMakeLists.txt target_link_libraries block anchor not found")
        text = text.replace(
            old_links,
            """    # GLAXNIMATE_ANDROID_KEYWORD_TLL: Qt6 Android qt_add_executable uses keyword signature
    target_link_libraries(${PROJECT_SLUG} PUBLIC Glaxnimate::Core Glaxnimate::Gui Glaxnimate::Plugin QtColorWidgets)
    if ( GLAXNIMATE_PYTHON_ENABLED )
        target_link_libraries(${PROJECT_SLUG} PUBLIC GlaxnimatePythonEmbed)
    endif()

    target_link_libraries(${PROJECT_SLUG} PUBLIC Glaxnimate::Trace)""",
            1,
        )
        mod_old = "        target_link_libraries(${PROJECT_SLUG} Glaxnimate${MODULE})"
        mod_new = "        target_link_libraries(${PROJECT_SLUG} PUBLIC Glaxnimate${MODULE})"
        if mod_old in text:
            text = text.replace(mod_old, mod_new, 1)
        changed = True

    trace_anchor = """    target_link_libraries(${PROJECT_SLUG} PUBLIC Glaxnimate::Trace)

    install(TARGETS ${PROJECT_SLUG} DESTINATION bin)
"""
    if "QT_ANDROID_PACKAGE_SOURCE_DIR" not in text:
        if trace_anchor not in text:
            raise SystemExit("ERROR: src/CMakeLists.txt target_link_libraries/install anchor not found")
        repl_trace = """    target_link_libraries(${PROJECT_SLUG} PUBLIC Glaxnimate::Trace)

    if ( ANDROID )
        target_link_libraries(${PROJECT_SLUG} PRIVATE Qt6::CorePrivate)
        set_target_properties(${PROJECT_SLUG} PROPERTIES
            PREFIX "lib"
            QT_ANDROID_PACKAGE_SOURCE_DIR "${CMAKE_SOURCE_DIR}/android-glaxnimate"
            QT_ANDROID_MIN_SDK_VERSION 28
            QT_ANDROID_TARGET_SDK_VERSION 36
        )
        if ( TARGET emoji_images )
            add_dependencies(${PROJECT_SLUG} emoji_images)
        endif()
        install(TARGETS ${PROJECT_SLUG}
            RUNTIME DESTINATION bin
            LIBRARY DESTINATION lib
        )
    else()
        install(TARGETS ${PROJECT_SLUG} DESTINATION bin)
    endif()
"""
        text = text.replace(trace_anchor, repl_trace, 1)
        changed = True
    elif "QT_ANDROID_PACKAGE_SOURCE_DIR" not in text:
        raise SystemExit("ERROR: src/CMakeLists.txt target_link_libraries/install anchor not found")

    # ecm_add_app_icon is only for Windows/macOS and copies icons via host tools; skip on Android.
    icon_anchor = """    file(COPY_FILE "${CMAKE_CURRENT_SOURCE_DIR}/../data/images/logo.svg" "${CMAKE_CURRENT_BINARY_DIR}/sc-${PROJECT_SLUG}.svg")
    file(COPY_FILE "${PROJECT_SOURCE_DIR}/data/images/${PROJECT_SLUG}.png" "${CMAKE_CURRENT_BINARY_DIR}/512-${PROJECT_SLUG}.png")
    ecm_add_app_icon(${PROJECT_SLUG} ICONS "${CMAKE_CURRENT_BINARY_DIR}/sc-${PROJECT_SLUG}.svg" "${CMAKE_CURRENT_BINARY_DIR}/512-${PROJECT_SLUG}.png") # icon name = variable name"""
    if "GLAXNIMATE_ANDROID_SKIP_APPICON" not in text and icon_anchor in text:
        text = text.replace(
            icon_anchor,
            """    if ( NOT ANDROID )
        # GLAXNIMATE_ANDROID_SKIP_APPICON: Android uses res/mipmap adaptive icons
""" + icon_anchor + """
    endif()""",
            1,
        )
        changed = True

    if changed:
        path.write_text(text, encoding="utf-8")
        print("glaxnimate src/CMakeLists.txt: desktop Android target packaging patched")
    else:
        print("glaxnimate src/CMakeLists.txt: already patched")


def patch_gui_cmake(root: Path) -> None:
    path = root / "src/gui/CMakeLists.txt"
    text = path.read_text(encoding="utf-8")
    changed = False

    if "GLAXNIMATE_ANDROID_PLUGIN_UI" not in text:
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
        changed = True

    # Always compile ScriptConsoleDock for desktop UI (referenced by GlaxnimateWindow even w/o Python).
    if "GLAXNIMATE_ANDROID_SCRIPT_CONSOLE" not in text:
        py_block_anchor = """if ( GLAXNIMATE_PYTHON_ENABLED )
    list(APPEND SOURCES
        gui_python/gui_python.cpp
        gui_python/python_engine.cpp
        widgets/docks/script_console.cpp
        widgets/docks/snippet_list_widget.cpp
    )

    list(APPEND SOURCES_UIS
        widgets/docks/script_console.ui
        widgets/docks/snippet_list_widget.ui
    )
endif()"""
        if py_block_anchor not in text:
            raise SystemExit("ERROR: src/gui/CMakeLists.txt Python block anchor not found")
        repl_py = """# GLAXNIMATE_ANDROID_SCRIPT_CONSOLE: desktop window constructs ScriptConsoleDock and
# SnippetsDock (SnippetListWidget) even when Python scripting/QtUiTools is disabled.
if ( NOT MOBILE_UI )
    list(APPEND SOURCES
        widgets/docks/script_console.cpp
        widgets/docks/snippet_list_widget.cpp
    )
    list(APPEND SOURCES_UIS
        widgets/docks/snippet_list_widget.ui
    )
endif()

if ( GLAXNIMATE_PYTHON_ENABLED )
    list(APPEND SOURCES
        gui_python/gui_python.cpp
        gui_python/python_engine.cpp
    )
    if ( MOBILE_UI )
        list(APPEND SOURCES
            widgets/docks/script_console.cpp
            widgets/docks/snippet_list_widget.cpp
        )
        list(APPEND SOURCES_UIS
            widgets/docks/script_console.ui
            widgets/docks/snippet_list_widget.ui
        )
    endif()
endif()"""
        text = text.replace(py_block_anchor, repl_py, 1)
        changed = True

    # Link ConfigWidgets / ConfigGui if available (desktop window requires KConfigDialog etc).
    if "GLAXNIMATE_ANDROID_CONFIGWIDGETS_LINK" not in text:
        tl_anchor = """if ( NOT ANDROID )
    target_link_libraries(
        GlaxnimateGui PUBLIC
        KF${KF_MAJOR}::Crash
    )
endif()"""
        if tl_anchor not in text:
            raise SystemExit("ERROR: src/gui/CMakeLists.txt KF::Crash block anchor not found")
        text = text.replace(
            tl_anchor,
            tl_anchor
            + """
# GLAXNIMATE_ANDROID_CONFIGWIDGETS_LINK: desktop UI dialogs/color scheme menus
if ( TARGET KF${KF_MAJOR}::ConfigWidgets )
    target_link_libraries(GlaxnimateGui PUBLIC KF${KF_MAJOR}::ConfigWidgets)
endif()
if ( TARGET KF${KF_MAJOR}::ConfigGui )
    target_link_libraries(GlaxnimateGui PUBLIC KF${KF_MAJOR}::ConfigGui)
endif()""",
            1,
        )
        changed = True

    if changed:
        path.write_text(text, encoding="utf-8")
        print("glaxnimate src/gui/CMakeLists.txt: desktop UI / script console / ConfigWidgets patched")
    else:
        print("glaxnimate src/gui/CMakeLists.txt: already patched")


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
                    "# GLAXNIMATE_ANDROID_POTRACE_STATIC: force static libpotrace for single-APK packaging\n"
                    "add_library(potrace STATIC ${SOURCES})",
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
    changed = False

    # Skip per-icon breeze-internal extraction entirely: full Breeze Dark .rcc is bundled by qt-common.
    fn_anchor = "    function(android_package_breeze_icons)\n"
    if "GLAXNIMATE_ANDROID_DATA" not in text:
        if fn_anchor in text:
            text = text.replace(
                fn_anchor,
                """    function(android_package_breeze_icons)
        # GLAXNIMATE_ANDROID_DATA: full Breeze Dark .rcc theme is bundled by qt-common; skip breeze-internal extraction
        message(STATUS "Using bundled Breeze Dark .rcc theme (skipping android_package_breeze_icons)")
        return()
""",
                1,
            )
            changed = True
        else:
            print("warning: data/CMakeLists.txt android_package_breeze_icons anchor not found")

        clone_line = "            execute_process(COMMAND ${GIT_EXECUTABLE} clone --depth 1 --branch master https://invent.kde.org/frameworks/breeze-icons.git ${_BREEZEICONS_DIR})"
        if clone_line in text:
            text = text.replace(
                clone_line,
                "            # GLAXNIMATE_ANDROID_DATA: full Breeze Dark .rcc theme is bundled by qt-common; skip clone",
                1,
            )
            changed = True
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
            changed = True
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
            changed = True

        # Install data/emoji/sets.json and fetch Noto emoji svg/png assets for desktop Android APK.
        breeze_call_end = """        dialog-layers
        smiley-shape
    )
"""
        if breeze_call_end not in text:
            raise SystemExit("ERROR: data/CMakeLists.txt android_package_breeze_icons call end anchor not found")
        emoji_block = breeze_call_end + """
    # GLAXNIMATE_ANDROID_DATA: bundle emoji sets.json + Noto emoji assets for desktop UI
    file(COPY ${CMAKE_CURRENT_SOURCE_DIR}/emoji DESTINATION ${CMAKE_CURRENT_BINARY_DIR})
    if ( NOT MOBILE_UI )
        find_package(Git REQUIRED)
        add_custom_command(
            OUTPUT ${CMAKE_CURRENT_BINARY_DIR}/noto-emoji.stamp
            COMMAND ${CMAKE_COMMAND} -E remove_directory ${CMAKE_CURRENT_BINARY_DIR}/noto-emoji-src
            COMMAND ${GIT_EXECUTABLE} clone --depth 1 --branch v2.051 https://github.com/googlefonts/noto-emoji.git ${CMAKE_CURRENT_BINARY_DIR}/noto-emoji-src
            COMMAND ${CMAKE_COMMAND} -E make_directory ${CMAKE_CURRENT_BINARY_DIR}/emoji/svg ${CMAKE_CURRENT_BINARY_DIR}/emoji/png
            COMMAND ${CMAKE_COMMAND} -E copy_directory ${CMAKE_CURRENT_BINARY_DIR}/noto-emoji-src/svg ${CMAKE_CURRENT_BINARY_DIR}/emoji/svg
            COMMAND ${CMAKE_COMMAND} -E copy_directory ${CMAKE_CURRENT_BINARY_DIR}/noto-emoji-src/png/72 ${CMAKE_CURRENT_BINARY_DIR}/emoji/png
            COMMAND python3 ${CMAKE_SOURCE_DIR}/src/android/tools/copy_emoji_flags.py ${CMAKE_CURRENT_BINARY_DIR}/noto-emoji-src/third_party/region-flags/svg/ ${CMAKE_CURRENT_BINARY_DIR}/emoji/svg
            COMMAND python3 ${CMAKE_SOURCE_DIR}/src/android/tools/copy_emoji_flags.py ${CMAKE_CURRENT_BINARY_DIR}/noto-emoji-src/third_party/region-flags/png/ ${CMAKE_CURRENT_BINARY_DIR}/emoji/png
            COMMAND ${CMAKE_COMMAND} -E touch ${CMAKE_CURRENT_BINARY_DIR}/noto-emoji.stamp
            DEPENDS ${CMAKE_CURRENT_SOURCE_DIR}/emoji/sets.json
            VERBATIM
        )
        add_custom_target(emoji_images DEPENDS ${CMAKE_CURRENT_BINARY_DIR}/noto-emoji.stamp)
        install(DIRECTORY ${CMAKE_CURRENT_BINARY_DIR}/emoji DESTINATION ${DATA_INSTALL} PATTERN *@* EXCLUDE)
    endif()
"""
        text = text.replace(breeze_call_end, emoji_block, 1)
        changed = True

    if changed:
        path.write_text(text, encoding="utf-8")
        print("glaxnimate data/CMakeLists.txt: bundled breeze rcc + Android emoji assets patched")
    else:
        print("glaxnimate data/CMakeLists.txt: already patched")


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
        QIcon::setFallbackThemeName(QStringLiteral("breeze"));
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


def patch_desktop_main(root: Path) -> None:
    path = root / "src/gui/main.cpp"
    text = path.read_text(encoding="utf-8")
    marker = "GLAXNIMATE_ANDROID_DESKTOP_MAIN"
    if marker in text:
        print("glaxnimate src/gui/main.cpp: already patched")
        return

    # Export main() for QtActivity's dlsym("main") on Android (project builds with -fvisibility=hidden).
    main_anchor = "int main(int argc, char *argv[])\n"
    if "GLAXNIMATE_ANDROID_EXPORT_MAIN" not in text:
        if main_anchor not in text:
            raise SystemExit("ERROR: src/gui/main.cpp main() anchor not found")
        text = text.replace(
            main_anchor,
            """#ifdef Q_OS_ANDROID
// GLAXNIMATE_ANDROID_EXPORT_MAIN: QtActivity loads executable entry point via dlsym("main")
Q_DECL_EXPORT
#endif
int main(int argc, char *argv[])
""",
            1,
        )

    # Include + plasma_android + intent handler on Android.
    inc_anchor = """#include "widgets/dialogs/glaxnimate_window.hpp"
#include "settings/icon_settings.hpp"

using namespace glaxnimate;"""
    if inc_anchor not in text:
        raise SystemExit("ERROR: src/gui/main.cpp include anchor not found")
    text = text.replace(
        inc_anchor,
        """#include "widgets/dialogs/glaxnimate_window.hpp"
#include "settings/icon_settings.hpp"

#ifdef Q_OS_ANDROID
// GLAXNIMATE_ANDROID_DESKTOP_MAIN: Plasma 6 Breeze Dark + Breeze 6 QStyle + PlasmaPopupWM + intents
#include <QCoreApplication>
#include <QDateTime>
#include <QDir>
#include <QFile>
#include <QFileInfo>
#include <QJniEnvironment>
#include <QJniObject>
#include <QResource>
#include <QStringList>
#include <QUrl>

#define PLASMA_ANDROID_JNI_CLASS "com/anything/glaxnimate/GlaxnimateActivity"
#define PLASMA_ANDROID_NATIVE_HANDLE_BACK_SYMBOL Java_com_anything_glaxnimate_GlaxnimateActivity_nativeHandleBack
#define PLASMA_ANDROID_APP_TITLE "Glaxnimate"
#include "../plasma_android.h"
#include "android/android_intent_handler.hpp"

static QString glaxnimateAndroidCopyContentUri(const QUrl &uri)
{
    const QJniObject uriString = QJniObject::fromString(uri.toString());
    const QJniObject uriObj = QJniObject::callStaticObjectMethod(
        "android/net/Uri", "parse", "(Ljava/lang/String;)Landroid/net/Uri;",
        uriString.object<jstring>());
    if (!uriObj.isValid())
        return {};
    const QJniObject ctx = QNativeInterface::QAndroidApplication::context();
    if (!ctx.isValid())
        return {};
    const QJniObject resolver = ctx.callObjectMethod(
        "getContentResolver", "()Landroid/content/ContentResolver;");
    if (!resolver.isValid())
        return {};
    QJniEnvironment env;
    const QJniObject stream = resolver.callObjectMethod(
        "openInputStream", "(Landroid/net/Uri;)Ljava/io/InputStream;",
        uriObj.object<jobject>());
    if (env->ExceptionCheck()) {
        env->ExceptionClear();
        return {};
    }
    if (!stream.isValid())
        return {};
    QString suffix = QFileInfo(uri.path()).suffix();
    if (suffix.isEmpty())
        suffix = QStringLiteral("rawr");
    const QString outPath = QDir::tempPath() + QStringLiteral("/intent_") +
        QString::number(QDateTime::currentMSecsSinceEpoch()) + QLatin1Char('.') + suffix;
    QFile out(outPath);
    if (!out.open(QIODevice::WriteOnly | QIODevice::Truncate))
        return {};
    jbyteArray buf = env->NewByteArray(64 * 1024);
    if (!buf)
        return {};
    while (true) {
        const jint n = stream.callMethod<jint>("read", "([B)I", buf);
        if (n <= 0)
            break;
        jbyte *bytes = env->GetByteArrayElements(buf, nullptr);
        if (bytes) {
            out.write(reinterpret_cast<const char *>(bytes), n);
            env->ReleaseByteArrayElements(buf, bytes, JNI_ABORT);
        }
    }
    env->DeleteLocalRef(buf);
    out.close();
    return outPath;
}
#endif

using namespace glaxnimate;""",
        1,
    )

    # Guard PythonEngine header.
    text = text.replace(
        '#include "gui_python/python_engine.hpp"',
        '#ifdef GLAXNIMATE_PYTHON_ENABLED\n#include "gui_python/python_engine.hpp"\n#endif',
        1,
    )

    # Keep menu bar in-window before QApplication is constructed.
    attr_anchor = "    QCoreApplication::setAttribute(Qt::AA_ShareOpenGLContexts);\n"
    if attr_anchor not in text:
        raise SystemExit("ERROR: src/gui/main.cpp AA_ShareOpenGLContexts anchor not found")
    text = text.replace(
        attr_anchor,
        attr_anchor
        + """#ifdef Q_OS_ANDROID
    // GLAXNIMATE_ANDROID_DESKTOP_MAIN: keep the KXmlGui menu bar in-window
    QCoreApplication::setAttribute(Qt::AA_DontUseNativeMenuBar, true);
#endif
""",
        1,
    )

    # Guard KIconTheme::initTheme on Android (we register Breeze Dark .rcc after QApplication).
    theme_anchor = """#if KICONTHEMES_VERSION >= QT_VERSION_CHECK(6, 3, 0)
    KIconTheme::initTheme();
#endif"""
    if theme_anchor not in text:
        raise SystemExit("ERROR: src/gui/main.cpp KIconTheme anchor not found")
    text = text.replace(
        theme_anchor,
        """#if KICONTHEMES_VERSION >= QT_VERSION_CHECK(6, 3, 0) && !defined(Q_OS_ANDROID)
    KIconTheme::initTheme();
#endif""",
        1,
    )

    # Setup Breeze Dark icons + Breeze 6 QStyle + PlasmaPopupWM after app creation.
    app_anchor = """    gui::GlaxnimateApp app(argc, argv);
    KLocalizedString::setApplicationDomain("glaxnimate");"""
    if app_anchor not in text:
        raise SystemExit("ERROR: src/gui/main.cpp GlaxnimateApp anchor not found")
    text = text.replace(
        app_anchor,
        """    gui::GlaxnimateApp app(argc, argv);
    KLocalizedString::setApplicationDomain("glaxnimate");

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
        if (!iconPaths.contains(QStringLiteral("assets:/share/glaxnimate/glaxnimate"))) {
            iconPaths.append(QStringLiteral("assets:/share/glaxnimate/glaxnimate"));
        }
        QIcon::setThemeSearchPaths(iconPaths);
        plasma_android::setupIconThemePaths();
        QIcon::setThemeName(QStringLiteral("breeze-dark"));
        QIcon::setFallbackThemeName(QStringLiteral("breeze"));
        QIcon::setFallbackSearchPaths(utils::data_paths(QStringLiteral("images/icons")));
        plasma_android::setupPlasmaAndPopupWM(app);
    }
#endif""",
        1,
    )

    # Skip splash screen on Android (QtActivity already shows a native splash).
    splash_open = """    QSplashScreen sc;
    if ( !gui::cli_no_gui(args) )
    {"""
    splash_close = """        for ( int i = 0; i < 200 && !sc.windowHandle()->isExposed(); i++)
        {
            QCoreApplication::processEvents(QEventLoop::AllEvents, 1);
            QCoreApplication::sendPostedEvents();
        }
    }

    gui::initialize_core();"""
    if splash_open not in text or splash_close not in text:
        raise SystemExit("ERROR: src/gui/main.cpp splash anchors not found")
    text = text.replace(
        splash_open,
        "#ifndef Q_OS_ANDROID\n" + splash_open,
        1,
    )
    text = text.replace(
        splash_close,
        """        for ( int i = 0; i < 200 && !sc.windowHandle()->isExposed(); i++)
        {
            QCoreApplication::processEvents(QEventLoop::AllEvents, 1);
            QCoreApplication::sendPostedEvents();
        }
    }
#endif

    gui::initialize_core();""",
        1,
    )

    # Guard PythonEngine module search paths.
    py_anchor = '    plugin::python::PythonEngine::add_module_search_paths(utils::data_paths("lib/"));'
    if py_anchor not in text:
        raise SystemExit("ERROR: src/gui/main.cpp PythonEngine anchor not found")
    text = text.replace(
        py_anchor,
        "#ifdef GLAXNIMATE_PYTHON_ENABLED\n" + py_anchor + "\n#endif",
        1,
    )

    # Skip KStyleManager (we apply Breeze 6 QStyle + Breeze Dark palette ourselves).
    style_anchor = """#if HAVE_STYLE_MANAGER
    // trigger initialisation of proper application style
    KStyleManager::initStyle();
#endif"""
    if style_anchor not in text:
        raise SystemExit("ERROR: src/gui/main.cpp KStyleManager anchor not found")
    text = text.replace(
        style_anchor,
        """#if HAVE_STYLE_MANAGER && !defined(Q_OS_ANDROID)
    // trigger initialisation of proper application style
    KStyleManager::initStyle();
#endif""",
        1,
    )

    # Guard sc.finish().
    finish_anchor = "    sc.finish(&window);\n"
    if finish_anchor not in text:
        raise SystemExit("ERROR: src/gui/main.cpp sc.finish anchor not found")
    text = text.replace(finish_anchor, "#ifndef Q_OS_ANDROID\n    sc.finish(&window);\n#endif\n", 1)

    # Deliver Android VIEW intents after the window is shown.
    show_anchor = """    window.show();

    if ( args.is_defined("ipc") )"""
    if show_anchor not in text:
        raise SystemExit("ERROR: src/gui/main.cpp window.show anchor not found")
    text = text.replace(
        show_anchor,
        """    window.show();

#ifdef Q_OS_ANDROID
    {
        auto *intentHandler = glaxnimate::android::AndroidIntentHandler::instance();
        auto openUri = [&window](const QUrl &uri) {
            if (!uri.isValid() || uri.isEmpty())
                return;
            if (uri.isLocalFile()) {
                window.document_open(uri.toLocalFile());
                return;
            }
            if (uri.scheme() == QLatin1String("file")) {
                window.document_open(uri.path());
                return;
            }
            if (uri.scheme() == QLatin1String("content")) {
                const QString local = glaxnimateAndroidCopyContentUri(uri);
                if (!local.isEmpty()) {
                    window.document_open(local);
                    return;
                }
            }
            qWarning() << "Glaxnimate: unable to open intent URI" << uri;
        };
        QObject::connect(intentHandler, &glaxnimate::android::AndroidIntentHandler::view_uri_changed,
                         &window, openUri, Qt::QueuedConnection);
        const QUrl initialIntent = intentHandler->view_uri();
        if (!initialIntent.isEmpty()) {
            openUri(initialIntent);
        }
    }
    QTimer::singleShot(350, &window, [&window]() { window.view_fit(); });
#endif

    if ( args.is_defined("ipc") )""",
        1,
    )

    # Skip startup dialog on Android so the desktop canvas/docks show immediately.
    startup_anchor = """    else
    {
        window.show_startup_dialog();
    }"""
    if startup_anchor not in text:
        raise SystemExit("ERROR: src/gui/main.cpp startup dialog anchor not found")
    text = text.replace(
        startup_anchor,
        """    else
    {
#ifndef Q_OS_ANDROID
        window.show_startup_dialog();
#endif
    }""",
        1,
    )

    path.write_text(text, encoding="utf-8")
    print("glaxnimate src/gui/main.cpp: desktop Android shell + Breeze Dark + PlasmaPopupWM + intents patched")


def patch_glaxnimate_app(root: Path) -> None:
    path = root / "src/gui/glaxnimate_app.cpp"
    text = path.read_text(encoding="utf-8")
    changed = False

    if "GLAXNIMATE_ANDROID_DATA_FILE" not in text:
        # Ensure QFile include.
        inc_anchor = "#include <QDir>\n"
        if inc_anchor in text and "#include <QFile>\n" not in text:
            text = text.replace(inc_anchor, "#include <QDir>\n#include <QFile>\n", 1)
            changed = True

        df_anchor = """#ifdef Q_OS_ANDROID

QString GlaxnimateApp::data_file(const QString &name) const
{
    return "assets:/share/glaxnimate/glaxnimate/" + name;
}

#else"""
        if df_anchor not in text:
            raise SystemExit("ERROR: glaxnimate_app.cpp data_file anchor not found")
        text = text.replace(
            df_anchor,
            """#ifdef Q_OS_ANDROID

QString GlaxnimateApp::data_file(const QString &name) const
{
    // GLAXNIMATE_ANDROID_DATA_FILE: prefer extracted internal data dir, fall back to APK assets
    const QString home = QString::fromLocal8Bit(qgetenv("HOME"));
    if (!home.isEmpty()) {
        const QString local = home + QStringLiteral("/share/glaxnimate/glaxnimate/") + name;
        if (QFile::exists(local))
            return local;
    }
    return QStringLiteral("assets:/share/glaxnimate/glaxnimate/") + name;
}

#else""",
            1,
        )
        changed = True

    if "GLAXNIMATE_ANDROID_INTERNAL_BACKUP" not in text:
        backup_anchor = """QString GlaxnimateApp::backup_path() const
{

    return QStandardPaths::writableLocation(QStandardPaths::GenericDataLocation)
        + QLatin1String("/stalefiles/")
        + QCoreApplication::instance()->applicationName()
    ;
}"""
        if backup_anchor not in text:
            raise SystemExit("ERROR: glaxnimate_app.cpp backup_path anchor not found")
        text = text.replace(
            backup_anchor,
            """QString GlaxnimateApp::backup_path() const
{
#ifdef Q_OS_ANDROID
    // GLAXNIMATE_ANDROID_INTERNAL_BACKUP: keep autosave backups in app-private storage (never /sdcard)
    return QStandardPaths::writableLocation(QStandardPaths::AppDataLocation)
        + QLatin1String("/stalefiles/")
        + QCoreApplication::instance()->applicationName()
    ;
#else
    return QStandardPaths::writableLocation(QStandardPaths::GenericDataLocation)
        + QLatin1String("/stalefiles/")
        + QCoreApplication::instance()->applicationName()
    ;
#endif
}""",
            1,
        )
        changed = True

    if changed:
        path.write_text(text, encoding="utf-8")
        print("glaxnimate src/gui/glaxnimate_app.cpp: Android data_file + internal backup_path patched")
    else:
        print("glaxnimate src/gui/glaxnimate_app.cpp: already patched")


def patch_data_paths(root: Path) -> None:
    path = root / "src/core/glaxnimate/utils/data_paths.cpp"
    text = path.read_text(encoding="utf-8")
    if "GLAXNIMATE_ANDROID_DATA_ROOTS" in text:
        print("glaxnimate utils/data_paths.cpp: already patched")
        return

    inc_anchor = "#include <QStandardPaths>\n#include <QDir>\n#include <QCoreApplication>\n"
    if inc_anchor not in text:
        raise SystemExit("ERROR: utils/data_paths.cpp include anchor not found")
    text = text.replace(
        inc_anchor,
        "#include <QStandardPaths>\n#include <QDir>\n#include <QCoreApplication>\n#include <QByteArray>\n",
        1,
    )

    roots_anchor = """QList<QDir> glaxnimate::utils::data_roots()
{
    QList<QDir> search;
    // std paths
    for ( const QString& str : QStandardPaths::standardLocations(QStandardPaths::AppDataLocation) )
        search.push_back(QDir(str));"""
    if roots_anchor not in text:
        raise SystemExit("ERROR: utils/data_paths.cpp data_roots anchor not found")
    text = text.replace(
        roots_anchor,
        """QList<QDir> glaxnimate::utils::data_roots()
{
    QList<QDir> search;
    // std paths
#ifdef Q_OS_ANDROID
    // GLAXNIMATE_ANDROID_DATA_ROOTS: stay inside app-private storage; include extracted share dir
    {
        QDir internalAppData(QStandardPaths::writableLocation(QStandardPaths::AppDataLocation));
        if ( internalAppData.exists() )
            search.push_back(internalAppData);
        const QString androidHome = QString::fromLocal8Bit(qgetenv("HOME"));
        if ( !androidHome.isEmpty() )
        {
            QDir androidShare(androidHome + QStringLiteral("/share/glaxnimate/glaxnimate"));
            if ( androidShare.exists() )
                search.push_back(androidShare);
        }
    }
#else
    for ( const QString& str : QStandardPaths::standardLocations(QStandardPaths::AppDataLocation) )
        search.push_back(QDir(str));
#endif""",
        1,
    )
    path.write_text(text, encoding="utf-8")
    print("glaxnimate utils/data_paths.cpp: Android internal data roots patched")


def patch_import_export_dialog(root: Path) -> None:
    path = root / "src/gui/widgets/dialogs/import_export_dialog.hpp"
    text = path.read_text(encoding="utf-8")
    changed = False
    if "GLAXNIMATE_ANDROID_FILEDIALOG" not in text:
        anchor = """#ifdef Q_OS_ANDROID
        dialog.setWindowFlags(Qt::Window);
        dialog.setOption(QFileDialog::DontUseNativeDialog, false);
        dialog.setFixedSize(dialog.parentWidget()->size());
        dialog.setWindowState(dialog.windowState() | Qt::WindowFullScreen);
#else
        dialog.setOption(QFileDialog::DontUseNativeDialog, !GlaxnimateSettings::use_native_io_dialog());
#endif"""
        if anchor not in text:
            raise SystemExit("ERROR: import_export_dialog.hpp Android dialog anchor not found")
        text = text.replace(
            anchor,
            """#ifdef Q_OS_ANDROID
        // GLAXNIMATE_ANDROID_FILEDIALOG: in-process Qt dialog inside PlasmaPopupWM with POSIX paths
        dialog.setOption(QFileDialog::DontUseNativeDialog, true);
#else
        dialog.setOption(QFileDialog::DontUseNativeDialog, !GlaxnimateSettings::use_native_io_dialog());
#endif""",
            1,
        )
        changed = True

    if "GLAXNIMATE_ANDROID_FILEDIALOG_FILTERS" not in text:
        filter_anchor = """        if ( add_all )
        {
            all.resize(all.size() - 1);
            QString all_filter = i18n("All files (%1)", all);
            filters << all_filter;
            dialog.setNameFilters(filters);
            dialog.selectNameFilter(all_filter);
        }
        else if ( selected )
        {
            dialog.selectNameFilter(selected->name_filter(direction));
        }"""
        if filter_anchor not in text:
            raise SystemExit("ERROR: import_export_dialog.hpp filter anchor not found")
        text = text.replace(
            filter_anchor,
            """        if ( add_all )
        {
            all.resize(all.size() - 1);
            QString all_filter = i18n("All files (%1)", all);
            filters << all_filter;
            dialog.setNameFilters(filters);
#ifdef Q_OS_ANDROID
            // GLAXNIMATE_ANDROID_FILEDIALOG_FILTERS: default to Glaxnimate formats; All files stays secondary
            if ( selected )
                dialog.selectNameFilter(selected->name_filter(direction));
            else if ( !filters.isEmpty() )
                dialog.selectNameFilter(filters.first());
#else
            dialog.selectNameFilter(all_filter);
#endif
        }
        else if ( selected )
        {
            dialog.selectNameFilter(selected->name_filter(direction));
        }
#ifdef Q_OS_ANDROID
        else if ( !filters.isEmpty() )
        {
            dialog.selectNameFilter(filters.first());
        }
#endif""",
            1,
        )
        changed = True

    if changed:
        path.write_text(text, encoding="utf-8")
        print("glaxnimate import_export_dialog.hpp: in-process Qt file dialog + default format filter patched")
    else:
        print("glaxnimate import_export_dialog.hpp: already patched")


def patch_gw_impl_ui(root: Path) -> None:
    path = root / "src/gui/widgets/dialogs/gw_impl_ui.cpp"
    text = path.read_text(encoding="utf-8")
    changed = False

    if "GLAXNIMATE_ANDROID_DESKTOP_LAYOUT" not in text:
        auto_anchor = """void GlaxnimateWindow::Private::layout_auto()
{
    auto real_estate = qApp->primaryScreen()->availableSize();
    if ( real_estate.width() >= 1920 && real_estate.height() >= 1080 )
        layout_wide();
    else if ( real_estate.width() >= 1440 && real_estate.height() >= 900 )
        layout_medium();
    else if ( real_estate.width() > real_estate.height() )
        layout_compact();
    else
        layout_mobile();

    GlaxnimateSettings::setLayout(int(LayoutPreset::Auto));
    QAction* layoutAuto = parent->actionCollection()->action(QStringLiteral("layout_automatic"));
    layoutAuto->setChecked(true);
}"""
        if auto_anchor not in text:
            raise SystemExit("ERROR: gw_impl_ui.cpp layout_auto anchor not found")
        text = text.replace(
            auto_anchor,
            """void GlaxnimateWindow::Private::layout_auto()
{
#ifdef Q_OS_ANDROID
    // GLAXNIMATE_ANDROID_DESKTOP_LAYOUT: always use desktop medium layout (docks + timeline + toolbars)
    layout_medium();
    GlaxnimateSettings::setLayout(int(LayoutPreset::Auto));
    if ( QAction* layoutAuto = parent->actionCollection()->action(QStringLiteral("layout_automatic")) )
        layoutAuto->setChecked(true);
#else
    auto real_estate = qApp->primaryScreen()->availableSize();
    if ( real_estate.width() >= 1920 && real_estate.height() >= 1080 )
        layout_wide();
    else if ( real_estate.width() >= 1440 && real_estate.height() >= 900 )
        layout_medium();
    else if ( real_estate.width() > real_estate.height() )
        layout_compact();
    else
        layout_mobile();

    GlaxnimateSettings::setLayout(int(LayoutPreset::Auto));
    QAction* layoutAuto = parent->actionCollection()->action(QStringLiteral("layout_automatic"));
    layoutAuto->setChecked(true);
#endif
}""",
            1,
        )
        changed = True

        resize_anchor = """    // Resize parent to have a reasonable default size
    parent->resize(1440, 900);

    GlaxnimateSettings::setLayout(int(LayoutPreset::Medium));"""
        if resize_anchor not in text:
            raise SystemExit("ERROR: gw_impl_ui.cpp layout_medium resize anchor not found")
        text = text.replace(
            resize_anchor,
            """    // Resize parent to have a reasonable default size
#ifndef Q_OS_ANDROID
    parent->resize(1440, 900);
#endif

    GlaxnimateSettings::setLayout(int(LayoutPreset::Medium));""",
            1,
        )

    if changed:
        path.write_text(text, encoding="utf-8")
        print("glaxnimate gw_impl_ui.cpp: desktop medium layout patched")
    else:
        print("glaxnimate gw_impl_ui.cpp: already patched")


def patch_script_console(root: Path) -> None:
    path = root / "src/gui/widgets/docks/script_console.cpp"
    text = path.read_text(encoding="utf-8")
    if "GLAXNIMATE_ANDROID_NO_PYTHON_UI" in text:
        print("glaxnimate script_console.cpp: already patched")
        return

    inc_anchor = "#include <QEvent>\n"
    if inc_anchor in text and "#include <QFile>\n" not in text:
        text = text.replace("#include <QEvent>\n", "#include <QEvent>\n#include <QFile>\n", 1)

    fn_anchor = """    PluginUiDialog * create_dialog(const QString& ui_file)
    {
        if ( !current_plugin )
            return nullptr;"""
    if fn_anchor not in text:
        raise SystemExit("ERROR: script_console.cpp create_dialog anchor not found")
    text = text.replace(
        fn_anchor,
        """    PluginUiDialog * create_dialog(const QString& ui_file)
    {
#ifndef GLAXNIMATE_PYTHON_ENABLED
        // GLAXNIMATE_ANDROID_NO_PYTHON_UI: QtUiTools/PluginUiDialog is unavailable on Android
        Q_UNUSED(ui_file);
        return nullptr;
#else
        if ( !current_plugin )
            return nullptr;""",
        1,
    )

    ret_anchor = """        return new PluginUiDialog(file, *current_plugin, parent);
    }"""
    if ret_anchor not in text:
        raise SystemExit("ERROR: script_console.cpp PluginUiDialog return anchor not found")
    text = text.replace(
        ret_anchor,
        """        return new PluginUiDialog(file, *current_plugin, parent);
#endif
    }""",
        1,
    )
    path.write_text(text, encoding="utf-8")
    print("glaxnimate script_console.cpp: Python-less PluginUiDialog stub patched")


def patch_desktop_ui_guards(root: Path) -> None:
    """Upstream guards mobile-UI behavior inside shared GUI sources with Q_OS_ANDROID.

    With MOBILE_UI=OFF on Android we want the desktop implementation (context menus,
    tree icons, dialogs, toolbars/docks), so switch those mobile-only guards to
    MOBILE_UI while leaving genuine Android platform fixes (soft keyboard, text
    font scaling, icon theme platform detection) intact.
    """
    files = [
        "src/gui/tools/select_tool.cpp",
        "src/gui/tools/edit_tool.cpp",
        "src/gui/tools/draw_tool.cpp",
        "src/gui/graphics/transform_graphics_item.cpp",
        "src/gui/item_models/document_node_model.cpp",
        "src/gui/widgets/shape_style/color_selector.cpp",
        "src/gui/widgets/shape_style/stroke_style_widget.cpp",
        "src/gui/widgets/timeline/frame_controls_widget.cpp",
        "src/gui/widgets/dialogs/trace_dialog.cpp",
        "src/gui/widgets/docks/layer_view.cpp",
        "src/gui/widgets/flow_layout.cpp",
        "src/gui/emoji/emoji_dialog.cpp",
    ]
    changed_any = False
    for rel in files:
        path = root / rel
        if not path.is_file():
            print(f"warning: {rel} not found; skipping UI guard patch")
            continue
        text = path.read_text(encoding="utf-8")
        new_text = text.replace("#ifndef Q_OS_ANDROID", "#ifndef MOBILE_UI").replace(
            "#ifdef Q_OS_ANDROID", "#ifdef MOBILE_UI"
        )
        if new_text != text:
            path.write_text(new_text, encoding="utf-8")
            changed_any = True
    if changed_any:
        print("glaxnimate shared GUI mobile guards switched to MOBILE_UI for desktop Android")
    else:
        print("glaxnimate shared GUI mobile guards: already patched or none")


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
        '  configure_file(\n\t"${sourceFileTemplate}"',
        "  # GLAXNIMATE_ANDROID_CPP: compile generated version info as C++ (includes Qt/QtColorWidgets headers)\n"
        '  configure_file(\n\t"${sourceFileTemplate}"',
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
    patch_desktop_target_cmake(root)
    patch_gui_cmake(root)
    patch_android_cmake(root)
    patch_video_cmake(root)
    patch_cairo_cmake(root)
    patch_trace_cmake(root)
    patch_data_cmake(root)
    patch_android_main(root)
    patch_android_main_window(root)
    patch_desktop_main(root)
    patch_glaxnimate_app(root)
    patch_data_paths(root)
    patch_import_export_dialog(root)
    patch_gw_impl_ui(root)
    patch_script_console(root)
    patch_desktop_ui_guards(root)
    patch_intent_handler(root)
    patch_qtcolorwidgets_versioning(root)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
