#!/usr/bin/env python3
"""Idempotent Android + GPU rendering patches for KDE Kdenlive:
1. src/main.cpp:
   - Use Qt::AA_UseOpenGLES + OpenGL ES 3.0 QSurfaceFormat on Q_OS_ANDROID (not desktop GL).
   - Register JVM with FFmpeg av_jni_set_java_vm() for hardware MediaCodec decode/encode.
   - Default MLT_AVFORMAT_HWACCEL=mediacodec on Android.
2. src/monitor/openglvideowidget.cpp:
   - Replace per-frame glDeleteTextures/glGenTextures/glTexImage2D with persistent GPU textures
     updated via glTexSubImage2D (reallocating only when dimensions/interpolation change).
   - Add BT.2020 colorspace matrix alongside BT.601 and BT.709 in the GLSL ES fragment shader.
3. src/mltconnection.cpp:
   - Resolve libmelt.so from nativeLibraryDir on Android and never exit(0) on modal melt prompts.
4. src/CMakeLists.txt:
   - Guard all_qmllint dependency when cross-compiling for Android.
"""

from pathlib import Path
import sys


def patch_main_cpp(path: Path) -> None:
    text = path.read_text(encoding="utf-8")
    if "KDENLIVE_ANDROID_GLES_MEDIACODEC" in text:
        print("kdenlive src/main.cpp: already patched")
        return

    include_anchor = 'extern "C" {\n#include <libavutil/avutil.h>\n}'
    if include_anchor not in text:
        # Try with leading space as seen in upstream main.cpp
        include_anchor = ' extern "C" {\n#include <libavutil/avutil.h>\n }'
    if include_anchor not in text:
        raise SystemExit("ERROR: Kdenlive src/main.cpp libavutil include anchor not found")

    text = text.replace(
        include_anchor,
        include_anchor
        + """
#ifdef Q_OS_ANDROID
#include <QFile>
#include <QIcon>
#include <QJniEnvironment>
#include <QSurfaceFormat>
#include "plasma_android.h"
extern "C" {
#include <libavcodec/jni.h>
}
#endif""",
        1,
    )

    gl_anchor = """#if defined(Q_OS_WIN)
    QQuickWindow::setGraphicsApi(QSGRendererInterface::Direct3D11);
#elif defined(Q_OS_MACOS)
    QQuickWindow::setGraphicsApi(QSGRendererInterface::Metal);
#else
    QQuickWindow::setGraphicsApi(QSGRendererInterface::OpenGL);
    QCoreApplication::setAttribute(Qt::AA_UseDesktopOpenGL, true);
#endif"""
    if gl_anchor not in text:
        raise SystemExit("ERROR: Kdenlive src/main.cpp graphics API anchor not found")

    gl_replacement = """#if defined(Q_OS_WIN)
    QQuickWindow::setGraphicsApi(QSGRendererInterface::Direct3D11);
#elif defined(Q_OS_MACOS)
    QQuickWindow::setGraphicsApi(QSGRendererInterface::Metal);
#elif defined(Q_OS_ANDROID)
    // KDENLIVE_ANDROID_GLES_MEDIACODEC
    QQuickWindow::setGraphicsApi(QSGRendererInterface::OpenGL);
    QCoreApplication::setAttribute(Qt::AA_UseOpenGLES, true);
    {
        QSurfaceFormat fmt;
        fmt.setRenderableType(QSurfaceFormat::OpenGLES);
        fmt.setVersion(3, 0);
        fmt.setDepthBufferSize(0);
        fmt.setStencilBufferSize(8);
        QSurfaceFormat::setDefaultFormat(fmt);
    }
    if (JavaVM *jvm = QJniEnvironment::javaVM()) {
        av_jni_set_java_vm(jvm, nullptr);
    }
    if (!qEnvironmentVariableIsSet("MLT_AVFORMAT_HWACCEL")) {
        qputenv("MLT_AVFORMAT_HWACCEL", "mediacodec");
    }
    qputenv("QT_QUICK_CONTROLS_STYLE", "Basic");
    qputenv("QT_ANDROID_DISABLE_ACCESSIBILITY", "1");
    {
        const QString iconsBase = QString::fromLocal8Bit(qgetenv("HOME")) + QStringLiteral("/icons");
        const QString breezeDarkRcc = iconsBase + QStringLiteral("/breeze/breeze-icons-dark.rcc");
        const QString breezeLightRcc = iconsBase + QStringLiteral("/breeze/breeze-icons.rcc");
        const QString rccFile = QFile::exists(breezeDarkRcc) ? breezeDarkRcc : breezeLightRcc;
        if (QFile::exists(rccFile)) {
            const bool ok = QResource::registerResource(rccFile, QStringLiteral("/icons/breeze"));
            if (!ok) {
                QResource::registerResource(rccFile);
            }
            if (QFile::exists(breezeDarkRcc)) {
                QResource::registerResource(breezeDarkRcc, QStringLiteral("/icons/breeze-dark"));
            }
            QStringList search = QIcon::themeSearchPaths();
            if (!search.contains(QStringLiteral(":/icons"))) {
                search.prepend(QStringLiteral(":/icons"));
            }
            if (!search.contains(iconsBase)) {
                search.prepend(iconsBase);
            }
            QIcon::setThemeSearchPaths(search);
            QIcon::setThemeName(QStringLiteral("breeze-dark"));
        }
    }
#else
    QQuickWindow::setGraphicsApi(QSGRendererInterface::OpenGL);
    QCoreApplication::setAttribute(Qt::AA_UseDesktopOpenGL, true);
#endif"""
    style_anchor = '        QQuickStyle::setStyle(QStringLiteral("org.kde.desktop"));'
    if style_anchor in text:
        text = text.replace(
            style_anchor,
            """#ifdef Q_OS_ANDROID
        QQuickStyle::setStyle(QStringLiteral("Basic"));
#else
        QQuickStyle::setStyle(QStringLiteral("org.kde.desktop"));
#endif""",
            1,
        )

    icon_anchor = "    KIconTheme::initTheme();"
    if icon_anchor in text and "setupIconThemePaths" not in text:
        text = text.replace(
            icon_anchor,
            """#ifdef Q_OS_ANDROID
    kdenlive_android::setupIconThemePaths();
#endif
    KIconTheme::initTheme();""",
            1,
        )

    wm_anchor = "    KStyleManager::initStyle();"
    if wm_anchor in text and "setupPlasmaAndPopupWM" not in text:
        text = text.replace(
            wm_anchor,
            """    KStyleManager::initStyle();
#ifdef Q_OS_ANDROID
    kdenlive_android::setupPlasmaAndPopupWM(app);
#endif""",
            1,
        )

    text = text.replace(gl_anchor, gl_replacement, 1)
    path.write_text(text, encoding="utf-8")
    print("kdenlive src/main.cpp: OpenGL ES 3.0 + MediaCodec JVM bridge + Basic QML style patched")


def patch_opengl_video_widget(path: Path) -> None:
    text = path.read_text(encoding="utf-8")
    if "KDENLIVE_ANDROID_PERSISTENT_TEX" in text:
        print("kdenlive openglvideowidget.cpp: already patched")
        return

    # 1. Add BT.2020 alongside BT.601 and BT.709 in the fragment shader.
    shader_old = """                                      "  } else {"                      // ITU-R 709
                                      "    coefficients = mat3("
                                      "      1.1643,  1.1643,  1.1643," // column 1
                                      "      0.0,   -0.213,  2.112,"  // column 2
                                      "      1.793, -0.533,  0.0);"   // column 3
                                      "  }" """
    # Trim trailing space from literal search
    shader_old = shader_old.rstrip()
    if shader_old in text:
        shader_new = """                                      "  } else if (colorspace == 2020) {" // ITU-R BT.2020
                                      "    coefficients = mat3("
                                      "      1.1643,  1.1643,  1.1643," // column 1
                                      "      0.0,   -0.1873, 2.1418," // column 2
                                      "      1.6787, -0.6504, 0.0);"  // column 3
                                      "  } else {"                      // ITU-R 709
                                      "    coefficients = mat3("
                                      "      1.1643,  1.1643,  1.1643," // column 1
                                      "      0.0,   -0.213,  2.112,"  // column 2
                                      "      1.793, -0.533,  0.0);"   // column 3
                                      "  }" """.rstrip()
        text = text.replace(shader_old, shader_new, 1)
    else:
        print("warning: BT.709 shader block changed; skipping BT.2020 addition")

    # 2. Persistent texture reuse (glTexSubImage2D instead of delete+gen+alloc every frame).
    upload_old = """static void uploadTextures(QOpenGLContext *context, const SharedFrame &frame, GLuint texture[], bool nearestNeighborInterpolation)
{
    int width = frame.get_image_width();
    int height = frame.get_image_height();
    const uint8_t *image = frame.get_image(mlt_image_yuv420p);
    QOpenGLFunctions *f = context->functions();

    // The planes of pixel data may not be a multiple of the default 4 bytes.
    f->glPixelStorei(GL_UNPACK_ALIGNMENT, 1);

    // Upload each plane of YUV to a texture.
    if (texture[0]) f->glDeleteTextures(3, texture);
    check_error(f);
    f->glGenTextures(3, texture);
    check_error(f);
    int interpolation = nearestNeighborInterpolation ? GL_NEAREST : GL_LINEAR;

    f->glBindTexture(GL_TEXTURE_2D, texture[0]);
    check_error(f);
    f->glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, interpolation);
    check_error(f);
    f->glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, interpolation);
    check_error(f);
    f->glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_S, GL_CLAMP_TO_EDGE);
    check_error(f);
    f->glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_T, GL_CLAMP_TO_EDGE);
    check_error(f);
    f->glTexImage2D(GL_TEXTURE_2D, 0, GL_LUMINANCE, width, height, 0, GL_LUMINANCE, GL_UNSIGNED_BYTE, image);
    check_error(f);

    f->glBindTexture(GL_TEXTURE_2D, texture[1]);
    check_error(f);
    f->glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, interpolation);
    check_error(f);
    f->glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, interpolation);
    check_error(f);
    f->glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_S, GL_CLAMP_TO_EDGE);
    check_error(f);
    f->glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_T, GL_CLAMP_TO_EDGE);
    check_error(f);
    f->glTexImage2D(GL_TEXTURE_2D, 0, GL_LUMINANCE, width / 2, height / 2, 0, GL_LUMINANCE, GL_UNSIGNED_BYTE, image + width * height);
    check_error(f);

    f->glBindTexture(GL_TEXTURE_2D, texture[2]);
    check_error(f);
    f->glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, interpolation);
    check_error(f);
    f->glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, interpolation);
    check_error(f);
    f->glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_S, GL_CLAMP_TO_EDGE);
    check_error(f);
    f->glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_T, GL_CLAMP_TO_EDGE);
    check_error(f);
    f->glTexImage2D(GL_TEXTURE_2D, 0, GL_LUMINANCE, width / 2, height / 2, 0, GL_LUMINANCE, GL_UNSIGNED_BYTE, image + width * height + width / 2 * height / 2);
    check_error(f);
    // Restore the default pixel alignment .
    f->glPixelStorei(GL_UNPACK_ALIGNMENT, 4);
}"""

    upload_new = """// KDENLIVE_ANDROID_PERSISTENT_TEX
// Reuse persistent Y/U/V GPU textures across frames with glTexSubImage2D instead of
// deleting and reallocating 3 textures every frame (major win on Adreno/Mali GPUs).
struct TexAllocCache {
    int width = 0;
    int height = 0;
    int interp = -1;
};

static void uploadTextures(QOpenGLContext *context, const SharedFrame &frame, GLuint texture[], bool nearestNeighborInterpolation)
{
    const int width = frame.get_image_width();
    const int height = frame.get_image_height();
    if (width <= 0 || height <= 0) {
        return;
    }
    const uint8_t *image = frame.get_image(mlt_image_yuv420p);
    if (!image) {
        return;
    }
    QOpenGLFunctions *f = context->functions();
    const int interpolation = nearestNeighborInterpolation ? GL_NEAREST : GL_LINEAR;

    static thread_local TexAllocCache s_cache[2];
    static thread_local GLuint s_cacheId[2] = {0, 0};
    int slot = -1;
    for (int s = 0; s < 2; ++s) {
        if (texture[0] && s_cacheId[s] == texture[0]) {
            slot = s;
            break;
        }
    }
    const bool needsAlloc = (!texture[0]) || (slot < 0)
        || (s_cache[slot].width != width) || (s_cache[slot].height != height);
    const bool needsParams = needsAlloc || (slot >= 0 && s_cache[slot].interp != interpolation);

    f->glPixelStorei(GL_UNPACK_ALIGNMENT, 1);

    if (!texture[0]) {
        f->glGenTextures(3, texture);
        check_error(f);
        slot = 0;
        s_cacheId[slot] = texture[0];
    } else if (slot < 0) {
        slot = (s_cacheId[0] == 0) ? 0 : 1;
        s_cacheId[slot] = texture[0];
    }

    const int cw = width / 2;
    const int ch = height / 2;
    const uint8_t *planes[3] = {
        image,
        image + width * height,
        image + width * height + cw * ch,
    };
    const int widths[3] = {width, cw, cw};
    const int heights[3] = {height, ch, ch};

    for (int i = 0; i < 3; ++i) {
        f->glBindTexture(GL_TEXTURE_2D, texture[i]);
        check_error(f);
        if (needsParams) {
            f->glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, interpolation);
            f->glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, interpolation);
            f->glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_S, GL_CLAMP_TO_EDGE);
            f->glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_T, GL_CLAMP_TO_EDGE);
        }
        if (needsAlloc) {
            f->glTexImage2D(GL_TEXTURE_2D, 0, GL_LUMINANCE, widths[i], heights[i], 0, GL_LUMINANCE, GL_UNSIGNED_BYTE, planes[i]);
        } else {
            f->glTexSubImage2D(GL_TEXTURE_2D, 0, 0, 0, widths[i], heights[i], GL_LUMINANCE, GL_UNSIGNED_BYTE, planes[i]);
        }
        check_error(f);
    }
    s_cache[slot] = {width, height, interpolation};
    f->glPixelStorei(GL_UNPACK_ALIGNMENT, 4);
}"""
    if upload_old not in text:
        raise SystemExit("ERROR: Kdenlive openglvideowidget.cpp uploadTextures anchor not found")
    text = text.replace(upload_old, upload_new, 1)
    path.write_text(text, encoding="utf-8")
    print("kdenlive openglvideowidget.cpp: persistent GL textures + BT.2020 patched")


def patch_mlt_connection(path: Path) -> None:
    text = path.read_text(encoding="utf-8")
    if "KDENLIVE_ANDROID_MLT_PATHS" in text:
        print("kdenlive src/mltconnection.cpp: already patched")
        return

    anchor = "QString MltConnection::locateMeltExe(const QString &profilePath)\n{"
    if anchor not in text:
        raise SystemExit("ERROR: Kdenlive src/mltconnection.cpp locateMeltExe anchor not found")

    factory_anchor = "    m_repository = std::unique_ptr<Mlt::Repository>(Mlt::Factory::init());"
    if factory_anchor in text:
        text = text.replace(
            factory_anchor,
            """#ifdef Q_OS_ANDROID
    // MLT built with RELOCATABLE=ON ignores MLT_REPOSITORY when directory is NULL;
    // pass nativeLibraryDir explicitly so lib_mltplugin_*.so modules load.
    const QByteArray mltRepo = qEnvironmentVariableIsSet("MLT_REPOSITORY")
        ? qgetenv("MLT_REPOSITORY")
        : qApp->applicationDirPath().toUtf8();
    m_repository = std::unique_ptr<Mlt::Repository>(Mlt::Factory::init(mltRepo.constData()));
    if (m_repository) {
        QScopedPointer<Mlt::Properties> p(m_repository->producers());
        QScopedPointer<Mlt::Properties> c(m_repository->consumers());
        QScopedPointer<Mlt::Properties> fl(m_repository->filters());
        qInfo() << "MLT Android repository:" << mltRepo
                << "producers=" << (p ? p->count() : -1)
                << "consumers=" << (c ? c->count() : -1)
                << "filters=" << (fl ? fl->count() : -1);
    } else {
        qCritical() << "MLT Android Factory::init failed for" << mltRepo;
    }
#else
    m_repository = std::unique_ptr<Mlt::Repository>(Mlt::Factory::init());
#endif""",
            1,
        )

    text = text.replace(
        anchor,
        anchor
        + """
#ifdef Q_OS_ANDROID
    // KDENLIVE_ANDROID_MLT_PATHS: executables live as lib*.so in nativeLibraryDir.
    const QString androidMelt = qApp->applicationDirPath() + QStringLiteral("/libmelt.so");
    if (QFile::exists(androidMelt)) {
        return androidMelt;
    }
    qWarning() << "libmelt.so not found in nativeLibraryDir; continuing without external melt";
    return QString();
#endif""",
        1,
    )

    dialog_guard = """    if (!qEnvironmentVariableIsSet("MLT_TESTS")) {
        // Cannot find the MLT profiles, ask user for location"""
    if dialog_guard in text:
        text = text.replace(
            dialog_guard,
            """#ifndef Q_OS_ANDROID
    if (!qEnvironmentVariableIsSet("MLT_TESTS")) {
        // Cannot find the MLT profiles, ask user for location""",
            1,
        )
        end_guard = """    } else {
        qWarning() << "Not asking user for MLT profil path, because we are in a test environment";
        return;
    }"""
        if end_guard in text:
            text = text.replace(
                end_guard,
                end_guard
                + """
#else
    return;
#endif""",
                1,
            )

    path.write_text(text, encoding="utf-8")
    print("kdenlive src/mltconnection.cpp: Android libmelt.so & modal guard patched")


def patch_src_cmake(path: Path) -> None:
    text = path.read_text(encoding="utf-8")
    target_line = "add_dependencies(kdenlive all_qmllint)"
    if target_line in text and "if(NOT ANDROID)\n    add_dependencies(kdenlive all_qmllint)" not in text:
        text = text.replace(
            target_line,
            """if(NOT ANDROID)
    add_dependencies(kdenlive all_qmllint)
else()
    set_target_properties(kdenlive PROPERTIES
        PREFIX "lib"
        QT_ANDROID_PACKAGE_SOURCE_DIR "${CMAKE_SOURCE_DIR}/android-kdenlive")
endif()""",
            1,
        )
        path.write_text(text, encoding="utf-8")
        print("kdenlive src/CMakeLists.txt: guarded all_qmllint + set lib prefix & QT_ANDROID_PACKAGE_SOURCE_DIR")
    else:
        print("kdenlive src/CMakeLists.txt: all_qmllint already guarded")


def patch_splash_cpp(path: Path) -> None:
    text = path.read_text(encoding="utf-8")
    if "KDENLIVE_ANDROID_SPLASH_GUARD" in text:
        print("kdenlive src/dialogs/splash.cpp: already patched")
        return

    anchor = """    m_rootObject = m_engine->rootObjects().at(0);
    if (showWelcome) {"""
    if anchor not in text:
        print("warning: splash.cpp rootObjects().at(0) anchor not found; skipping guard")
        return

    replacement = """    // KDENLIVE_ANDROID_SPLASH_GUARD
    if (m_engine->rootObjects().isEmpty()) {
        qCritical() << "Splash QML failed to load; continuing without crash";
        return;
    }
    m_rootObject = m_engine->rootObjects().at(0);
    if (showWelcome) {"""
    text = text.replace(anchor, replacement, 1)
    path.write_text(text, encoding="utf-8")
    print("kdenlive src/dialogs/splash.cpp: empty rootObjects() guard patched")


def patch_wizard_cpp(path: Path) -> None:
    text = path.read_text(encoding="utf-8")
    if "KDENLIVE_ANDROID_WIZARD_V3" in text:
        print("kdenlive src/dialogs/wizard.cpp: already patched")
        return

    render_anchor = """#ifdef Q_OS_WIN
    kdenliverenderpath = QCoreApplication::applicationDirPath() + QStringLiteral("/kdenlive_render.exe");
#else
    kdenliverenderpath = QCoreApplication::applicationDirPath() + QStringLiteral("/kdenlive_render");
#endif"""
    if render_anchor in text:
        text = text.replace(
            render_anchor,
            """#ifdef Q_OS_WIN
    kdenliverenderpath = QCoreApplication::applicationDirPath() + QStringLiteral("/kdenlive_render.exe");
#elif defined(Q_OS_ANDROID)
    // KDENLIVE_ANDROID_WIZARD_V3: bundled as libkdenlive_render.so (actual export runs in-process).
    kdenliverenderpath = QCoreApplication::applicationDirPath() + QStringLiteral("/libkdenlive_render.so");
#else
    kdenliverenderpath = QCoreApplication::applicationDirPath() + QStringLiteral("/kdenlive_render");
#endif""",
            1,
        )
    else:
        print("warning: wizard.cpp fixKdenliveRenderPath anchor not found")

    # Resolve built-in Android FFmpeg tools packaged in nativeLibraryDir as libffmpeg.so/libffplay.so/libffprobe.so.
    ff_anchors = [
        (
            '    if (KdenliveSettings::ffmpegpath().isEmpty() || !QFileInfo::exists(KdenliveSettings::ffmpegpath())) {\n        exepath = QStandardPaths::findExecutable(QStringLiteral("ffmpeg%1").arg(FFMPEG_SUFFIX), mltpath);',
            '    if (KdenliveSettings::ffmpegpath().isEmpty() || !QFileInfo::exists(KdenliveSettings::ffmpegpath())) {\n#ifdef Q_OS_ANDROID\n        const QString bundledFfmpeg = qApp->applicationDirPath() + QStringLiteral("/libffmpeg.so");\n        if (QFileInfo::exists(bundledFfmpeg)) {\n            exepath = bundledFfmpeg;\n            KdenliveSettings::setFfmpegpath(bundledFfmpeg);\n        }\n        if (exepath.isEmpty())\n#endif\n        exepath = QStandardPaths::findExecutable(QStringLiteral("ffmpeg%1").arg(FFMPEG_SUFFIX), mltpath);',
        ),
        (
            '    if (KdenliveSettings::ffplaypath().isEmpty() || !QFileInfo::exists(KdenliveSettings::ffplaypath())) {\n        playpath = QStandardPaths::findExecutable(QStringLiteral("ffplay%1").arg(FFMPEG_SUFFIX), mltpath);',
            '    if (KdenliveSettings::ffplaypath().isEmpty() || !QFileInfo::exists(KdenliveSettings::ffplaypath())) {\n#ifdef Q_OS_ANDROID\n        const QString bundledFfplay = qApp->applicationDirPath() + QStringLiteral("/libffplay.so");\n        if (QFileInfo::exists(bundledFfplay)) {\n            playpath = bundledFfplay;\n            KdenliveSettings::setFfplaypath(bundledFfplay);\n        }\n        if (playpath.isEmpty())\n#endif\n        playpath = QStandardPaths::findExecutable(QStringLiteral("ffplay%1").arg(FFMPEG_SUFFIX), mltpath);',
        ),
        (
            '    if (KdenliveSettings::ffprobepath().isEmpty() || !QFileInfo::exists(KdenliveSettings::ffprobepath())) {\n        probepath = QStandardPaths::findExecutable(QStringLiteral("ffprobe%1").arg(FFMPEG_SUFFIX), mltpath);',
            '    if (KdenliveSettings::ffprobepath().isEmpty() || !QFileInfo::exists(KdenliveSettings::ffprobepath())) {\n#ifdef Q_OS_ANDROID\n        const QString bundledFfprobe = qApp->applicationDirPath() + QStringLiteral("/libffprobe.so");\n        if (QFileInfo::exists(bundledFfprobe)) {\n            probepath = bundledFfprobe;\n            KdenliveSettings::setFfprobepath(bundledFfprobe);\n        }\n        if (probepath.isEmpty())\n#endif\n        probepath = QStandardPaths::findExecutable(QStringLiteral("ffprobe%1").arg(FFMPEG_SUFFIX), mltpath);',
        ),
    ]
    for old_f, new_f in ff_anchors:
        if old_f in text:
            text = text.replace(old_f, new_f, 1)
        else:
            print(f"warning: wizard.cpp ffmpeg anchor not found: {old_f[:55]!r}")

    sdl_anchor = """        } else {
            // SDL module
            m_errors.append(i18n("<li>Missing MLT module: <b>sdl</b> or <b>rtaudio</b><br/>required for audio output</li>"));
            m_systemCheckIsOk = false;
        }"""
    if sdl_anchor in text:
        text = text.replace(
            sdl_anchor,
            """        } else {
#ifdef Q_OS_ANDROID
            m_warnings.append(i18n("<li>Audio consumer: SDL2/RtAudio not bundled on Android yet</li>"));
#else
            // SDL module
            m_errors.append(i18n("<li>Missing MLT module: <b>sdl</b> or <b>rtaudio</b><br/>required for audio output</li>"));
            m_systemCheckIsOk = false;
#endif
        }""",
            1,
        )
    else:
        print("warning: wizard.cpp sdl/rtaudio anchor not found")

    # Hide desktop-only VAAPI/NVIDIA checkboxes and show Android MediaCodec status.
    # Frei0r, avfilter.subtitles, glaxnimate, ffmpeg, ffplay, ffprobe are now bundled and checked live.
    hw_anchor = """#if defined(Q_OS_MAC)
        cb_vaapi->setVisible(false);
#endif"""
    if hw_anchor in text:
        text = text.replace(
            hw_anchor,
            """#if defined(Q_OS_MAC) || defined(Q_OS_ANDROID)
        cb_vaapi->setVisible(false);
#endif
#if defined(Q_OS_ANDROID)
        cb_nvidia->setVisible(false);
        auto *mcLabel = new QLabel(i18n("Hardware acceleration: Android MediaCodec (H.264 / HEVC)"), this);
        m_startLayout->addWidget(mcLabel);
#endif""",
            1,
        )

    path.write_text(text, encoding="utf-8")
    print("kdenlive src/dialogs/wizard.cpp: libkdenlive_render.so + bundled ffmpeg/ffplay/ffprobe + live checks patched")


def patch_renderwidget_cpp(path: Path) -> None:
    text = path.read_text(encoding="utf-8")
    if "KDENLIVE_ANDROID_INPROC_RENDER" in text:
        print("kdenlive src/dialogs/renderwidget.cpp: already patched")
        return

    inc_anchor = '#include "render/renderrequest.h"'
    if inc_anchor not in text:
        raise SystemExit("ERROR: renderwidget.cpp renderrequest.h include anchor not found")
    text = text.replace(
        inc_anchor,
        inc_anchor
        + """
#ifdef Q_OS_ANDROID
// KDENLIVE_ANDROID_INPROC_RENDER
#include "android_render.h"
#endif""",
        1,
    )

    doc_anchor = """void RenderWidget::updateDocumentPath()
{
    m_view.out_file->setStartDir(QUrl::fromLocalFile(pCore->currentDoc()->projectRenderFolder()));
    if (m_view.out_file->text().isEmpty()) {
        return;
    }
    const QString fileName = QFileInfo(m_view.out_file->text()).fileName();
    m_view.out_file->setText(pCore->currentDoc()->projectRenderFolder() + "/" + fileName);
    parseScriptFiles();
}"""
    if doc_anchor in text:
        text = text.replace(
            doc_anchor,
            """void RenderWidget::updateDocumentPath()
{
    QString renderFolder = pCore->currentDoc()->projectRenderFolder();
#ifdef Q_OS_ANDROID
    if (renderFolder.isEmpty() || renderFolder.startsWith(QLatin1String("/data/"))
        || renderFolder.contains(QLatin1String("/Android/data/"))) {
        for (const QString &cand : {QStringLiteral("/storage/emulated/0/Movies"),
                                    QStringLiteral("/storage/emulated/0/Download"),
                                    QStringLiteral("/storage/emulated/0")}) {
            if (QDir(cand).exists()) {
                renderFolder = cand;
                break;
            }
        }
    }
#endif
    m_view.out_file->setStartDir(QUrl::fromLocalFile(renderFolder));
    if (m_view.out_file->text().isEmpty()) {
        return;
    }
    const QString fileName = QFileInfo(m_view.out_file->text()).fileName();
    m_view.out_file->setText(renderFolder + "/" + fileName);
    parseScriptFiles();
}""",
            1,
        )
    else:
        print("warning: renderwidget.cpp updateDocumentPath anchor not found")

    start_anchor = """void RenderWidget::startRendering(RenderJobItem *item)
{
    auto rendererArgs = item->data(1, ParametersRole).toStringList();
    qDebug() << "starting kdenlive_render process using: " << KdenliveSettings::kdenliverendererpath();"""
    if start_anchor not in text:
        raise SystemExit("ERROR: renderwidget.cpp startRendering anchor not found")
    text = text.replace(
        start_anchor,
        """void RenderWidget::startRendering(RenderJobItem *item)
{
    auto rendererArgs = item->data(1, ParametersRole).toStringList();
#ifdef Q_OS_ANDROID
    if (kdenlive_android::startAndroidRenderJob(rendererArgs, item->text(1), pCore->window())) {
        KNotification::event(QStringLiteral("RenderStarted"), i18n("Rendering %1 started", item->text(1)), QPixmap());
        return;
    }
#endif
    qDebug() << "starting kdenlive_render process using: " << KdenliveSettings::kdenliverendererpath();""",
        1,
    )

    winid_anchor = """    winId(); // Make sure window gets created before getting the handle
    QWindow *handle = windowHandle();
    if ((handle != nullptr) && conf->hasGroup("RenderDialogSize")) {
        KWindowConfig::restoreWindowSize(handle, conf->group("RenderDialogSize"));
        resize(handle->size());
    }"""
    if winid_anchor in text:
        text = text.replace(
            winid_anchor,
            """#ifndef Q_OS_ANDROID
    winId(); // Make sure window gets created before getting the handle
    QWindow *handle = windowHandle();
    if ((handle != nullptr) && conf->hasGroup("RenderDialogSize")) {
        KWindowConfig::restoreWindowSize(handle, conf->group("RenderDialogSize"));
        resize(handle->size());
    }
#endif""",
            1,
        )
    else:
        print("warning: renderwidget.cpp winId() anchor not found")

    path.write_text(text, encoding="utf-8")
    print("kdenlive src/dialogs/renderwidget.cpp: in-process Android MLT export + Movies output path + winId guard patched")


def patch_kdenlivedoc_cpp(path: Path) -> None:
    text = path.read_text(encoding="utf-8")
    if "KDENLIVE_ANDROID_MOVIES_DIR" in text:
        print("kdenlive src/doc/kdenlivedoc.cpp: already patched")
        return

    anchor = "    return QStandardPaths::writableLocation(QStandardPaths::MoviesLocation);"
    if anchor not in text:
        print("warning: kdenlivedoc.cpp MoviesLocation anchor not found")
        return
    replacement = """#ifdef Q_OS_ANDROID
    // KDENLIVE_ANDROID_MOVIES_DIR: Android MoviesLocation resolves inside /Android/data/<pkg>/files/Movies.
    if (QDir(QStringLiteral("/storage/emulated/0/Movies")).exists()) {
        return QStringLiteral("/storage/emulated/0/Movies");
    }
#endif
    return QStandardPaths::writableLocation(QStandardPaths::MoviesLocation);"""
    text = text.replace(anchor, replacement)
    path.write_text(text, encoding="utf-8")
    print("kdenlive src/doc/kdenlivedoc.cpp: default render/data folders redirected to /storage/emulated/0/Movies")


def patch_v16_fixes(root: Path) -> None:
    # 1. Initialize MainWindow::m_mousePosition (fixes garbage "137:03:55:08" timeline readout).
    mw_h = root / "src/mainwindow.h"
    if mw_h.is_file():
        txt = mw_h.read_text(encoding="utf-8")
        if "int m_mousePosition = 0;" not in txt and "    int m_mousePosition;" in txt:
            txt = txt.replace("    int m_mousePosition;", "    int m_mousePosition = 0;", 1)
            mw_h.write_text(txt, encoding="utf-8")
            print("kdenlive src/mainwindow.h: initialized m_mousePosition = 0")

    # 2. Default render preset -> MP4-H264/AAC (Hardware).
    kcfg = root / "src/kdenlivesettings.kcfg"
    if kcfg.is_file():
        txt = kcfg.read_text(encoding="utf-8")
        old_def = "      <default>MP4-H264/AAC</default>"
        new_def = "      <default>MP4-H264/AAC (Hardware)</default>"
        if old_def in txt:
            txt = txt.replace(old_def, new_def, 1)
            kcfg.write_text(txt, encoding="utf-8")
            print("kdenlive src/kdenlivesettings.kcfg: default renderProfile -> MP4-H264/AAC (Hardware)")

    # 3. RenderWidget: disable KLineEdit completion popup (prevents QAndroidInputContext deadlock SIGABRT)
    #    and fall back to MP4-H264/AAC (Hardware) if saved preset is invalid/unavailable on Android.
    rw = root / "src/dialogs/renderwidget.cpp"
    if rw.is_file():
        txt = rw.read_text(encoding="utf-8")
        if "KDENLIVE_ANDROID_V16_RENDER_FIXES" not in txt:
            if "#include <KCompletion>" not in txt and "#include <KLineEdit>" in txt:
                txt = txt.replace("#include <KLineEdit>", "#include <KCompletion>\n#include <KLineEdit>", 1)
            le_anchor = "    connect(m_view.out_file->lineEdit(), &KLineEdit::editingFinished, this, &RenderWidget::slotUpdateUrl);"
            if le_anchor in txt:
                txt = txt.replace(
                    le_anchor,
                    le_anchor + """
#ifdef Q_OS_ANDROID
    // KDENLIVE_ANDROID_V16_RENDER_FIXES: KCompletionBox top-level popup triggers eglSurface deadlock SIGABRT during IME.
    m_view.out_file->lineEdit()->setCompletionMode(KCompletion::CompletionNone);
#endif""",
                    1,
                )
            else:
                print("warning: renderwidget.cpp out_file KLineEdit anchor not found")

            fi_anchor = """    if (!index.isValid() && RenderPresetRepository::get()->presetExists(KdenliveSettings::renderProfile())) {
        index = m_treeModel->findPreset(KdenliveSettings::renderProfile());
    }"""
            if fi_anchor in txt:
                txt = txt.replace(
                    fi_anchor,
                    fi_anchor + """
#ifdef Q_OS_ANDROID
    if (!index.isValid() || profile == QLatin1String("MP4-H264/AAC")
        || (profile.isEmpty() && KdenliveSettings::renderProfile() == QLatin1String("MP4-H264/AAC"))) {
        const QString hwName = QStringLiteral("MP4-H264/AAC (Hardware)");
        const QModelIndex hwIdx = m_treeModel->findPreset(hwName);
        if (hwIdx.isValid()) {
            index = hwIdx;
        }
    }
#endif""",
                    1,
                )
            else:
                print("warning: renderwidget.cpp focusItem anchor not found")
            rw.write_text(txt, encoding="utf-8")
            print("kdenlive src/dialogs/renderwidget.cpp: disabled KCompletionBox + HW preset fallback patched")

    # 4. Fix QtDragManager IllegalStateException: "Drag shadow dimensions must not be negative"
    #    by ensuring non-empty drag pixmaps and explicit non-negative drag->setHotSpot(...).
    bin_cpp = root / "src/bin/bin.cpp"
    if bin_cpp.is_file():
        txt = bin_cpp.read_text(encoding="utf-8")
        if "KDENLIVE_ANDROID_DRAG_HOTSPOT" not in txt:
            old_b = """    QSize size = pix.size() / 2;
    QImage image(size, QImage::Format_ARGB32_Premultiplied);"""
            new_b = """    QSize size = pix.size() / 2;
#ifdef Q_OS_ANDROID
    // KDENLIVE_ANDROID_DRAG_HOTSPOT
    size = QSize(qMax(16, size.width()), qMax(16, size.height()));
#endif
    QImage image(size, QImage::Format_ARGB32_Premultiplied);"""
            if old_b in txt:
                txt = txt.replace(old_b, new_b, 1)
            old_p = "    drag->setPixmap(QPixmap::fromImage(image));"
            new_p = """    drag->setPixmap(QPixmap::fromImage(image));
#ifdef Q_OS_ANDROID
    drag->setHotSpot(QPoint(image.width() / 2, image.height() / 2));
#endif"""
            if old_p in txt:
                txt = txt.replace(old_p, new_p, 1)
                bin_cpp.write_text(txt, encoding="utf-8")
                print("kdenlive src/bin/bin.cpp: drag pixmap size + hotspot patched")
            else:
                print("warning: bin.cpp drag->setPixmap anchor not found")

    mon_cpp = root / "src/monitor/monitor.cpp"
    if mon_cpp.is_file():
        txt = mon_cpp.read_text(encoding="utf-8")
        if "KDENLIVE_ANDROID_MON_DRAG_HOTSPOT" not in txt:
            old_m = "    drag->exec(Qt::CopyAction);\n    Q_EMIT pCore->processDragEnd();"
            new_m = """#ifdef Q_OS_ANDROID
    // KDENLIVE_ANDROID_MON_DRAG_HOTSPOT
    if (drag->pixmap().isNull() || drag->pixmap().width() <= 0 || drag->pixmap().height() <= 0) {
        QPixmap fallback(32, 32);
        fallback.fill(QColor(0x3d, 0xae, 0xe9));
        drag->setPixmap(fallback);
    }
    drag->setHotSpot(QPoint(qMax(0, drag->pixmap().width() / 2), qMax(0, drag->pixmap().height() / 2)));
#endif
    drag->exec(Qt::CopyAction);
    Q_EMIT pCore->processDragEnd();"""
            if old_m in txt:
                txt = txt.replace(old_m, new_m, 1)
                mon_cpp.write_text(txt, encoding="utf-8")
                print("kdenlive src/monitor/monitor.cpp: drag hotspot patched")
            else:
                print("warning: monitor.cpp drag->exec anchor not found")

    tag_cpp = root / "src/bin/tagwidget.cpp"
    if tag_cpp.is_file():
        txt = tag_cpp.read_text(encoding="utf-8")
        if "KDENLIVE_ANDROID_TAG_DRAG_HOTSPOT" not in txt:
            old_t = "    drag->setPixmap(defaultAction()->icon().pixmap(22, 22));"
            new_t = """    drag->setPixmap(defaultAction()->icon().pixmap(22, 22));
#ifdef Q_OS_ANDROID
    // KDENLIVE_ANDROID_TAG_DRAG_HOTSPOT
    drag->setHotSpot(QPoint(qMax(0, drag->pixmap().width() / 2), qMax(0, drag->pixmap().height() / 2)));
#endif"""
            if old_t in txt:
                txt = txt.replace(old_t, new_t, 1)
                tag_cpp.write_text(txt, encoding="utf-8")
                print("kdenlive src/bin/tagwidget.cpp: drag hotspot patched")

    eff_cpp = root / "src/effects/effectstack/view/effectstackview.cpp"
    if eff_cpp.is_file():
        txt = eff_cpp.read_text(encoding="utf-8")
        if "KDENLIVE_ANDROID_EFF_DRAG_HOTSPOT" not in txt:
            old_e = "    auto *drag = new QDrag(this);\n    drag->setPixmap(pix);"
            new_e = """    auto *drag = new QDrag(this);
    drag->setPixmap(pix);
#ifdef Q_OS_ANDROID
    // KDENLIVE_ANDROID_EFF_DRAG_HOTSPOT
    drag->setHotSpot(QPoint(qMax(0, pix.width() / 2), qMax(0, pix.height() / 2)));
#endif"""
            if old_e in txt:
                txt = txt.replace(old_e, new_e, 1)
                eff_cpp.write_text(txt, encoding="utf-8")
                print("kdenlive src/effects/effectstack/view/effectstackview.cpp: drag hotspot patched")


def patch_v17_fixes(root: Path) -> None:
    # 1. Prevent bogus startup timeline mouse position ("137:03:55:08 / 00:00:00:00").
    tw = root / "src/timeline2/view/timelinewidget.cpp"
    if tw.is_file():
        txt = tw.read_text(encoding="utf-8")
        old_em = "    Q_EMIT updateTimelineMousePos(int((offset + mapFromGlobal(QCursor::pos()).x()) / timelineController.scaleFactor()), timelineController.duration());"
        new_em = """    const double sf = timelineController.scaleFactor();
#ifdef Q_OS_ANDROID
    if (sf <= 0.01 || !underMouse()) {
        return;
    }
#endif
    const int calcPos = int((offset + mapFromGlobal(QCursor::pos()).x()) / (sf > 0.0 ? sf : 1.0));
    Q_EMIT updateTimelineMousePos(qMax(0, calcPos), timelineController.duration());"""
        if old_em in txt:
            tw.write_text(txt.replace(old_em, new_em, 1), encoding="utf-8")
            print("kdenlive src/timeline2/view/timelinewidget.cpp: guarded emitMousePos scale/hover")

    mw = root / "src/mainwindow.cpp"
    if mw.is_file():
        txt = mw.read_text(encoding="utf-8")
        old_mp = """    if (pos >= 0) {
        m_mousePosition = pos;
    }"""
        new_mp = """    if (pos >= 0) {
#ifdef Q_OS_ANDROID
        // Ignore bogus startup/unhovered timeline cursor positions (e.g. 137:03:55:08).
        const bool hovering = getCurrentTimeline() && getCurrentTimeline()->underMouse();
        if (hovering || pos <= qMax(duration, 0) + 90000) {
            m_mousePosition = pos;
        }
#else
        m_mousePosition = pos;
#endif
    }"""
        if old_mp in txt:
            mw.write_text(txt.replace(old_mp, new_mp, 1), encoding="utf-8")
            print("kdenlive src/mainwindow.cpp: guarded slotUpdateMousePosition against bogus startup pos")

    # 2. Widen Splash.qml Resolution/FPS ComboBoxes so "Full HD 1920x1080" never truncates,
    #    and ensure background Image in Splash.qml / Simplesplash.qml loads synchronously behind
    #    content with explicit error logging if Qt6 ES3 rejects the texture.
    import re
    for qml_rel in ("src/dialogs/Splash.qml", "src/dialogs/Simplesplash.qml"):
        sp = root / qml_rel
        if not sp.is_file():
            continue
        txt = sp.read_text(encoding="utf-8")
        if qml_rel.endswith("Splash.qml"):
            old_pc = """                                    ComboBox {
                                        id: profileCombo"""
            new_pc = """                                    ComboBox {
                                        id: profileCombo
                                        implicitWidth: 230
                                        Layout.minimumWidth: 230"""
            if old_pc in txt and "implicitWidth: 230" not in txt:
                txt = txt.replace(old_pc, new_pc, 1)
            old_fc = """                                    ComboBox {
                                        id: fpsCombo"""
            new_fc = """                                    ComboBox {
                                        id: fpsCombo
                                        implicitWidth: 130
                                        Layout.minimumWidth: 130"""
            if old_fc in txt and "implicitWidth: 130" not in txt:
                txt = txt.replace(old_fc, new_fc, 1)
        if "splash-background" in txt and "Splash background load failed" not in txt:
            def _patch_bg_img(m: re.Match) -> str:
                body = m.group(0)
                if "asynchronous:" in body:
                    body = re.sub(r"asynchronous\s*:\s*true", "asynchronous: false", body)
                inject = (
                    "\n            z: -1"
                    "\n            asynchronous: false"
                    "\n            onStatusChanged: if (status === Image.Error) "
                    "console.warn('Splash background load failed:', source, status)"
                )
                if "z:" in body:
                    inject = inject.replace("\n            z: -1", "")
                if "asynchronous: false" in body:
                    inject = inject.replace("\n            asynchronous: false", "")
                return body[:-1] + inject + "\n        }"
            txt_new, count = re.subn(
                r"Image\s*\{[^{}]*splash-background[^{}]*\}",
                _patch_bg_img,
                txt,
                count=1,
            )
            if count:
                txt = txt_new
                print(f"kdenlive {qml_rel}: patched background Image (z:-1, sync load, error log)")
        sp.write_text(txt, encoding="utf-8")
        print(f"kdenlive {qml_rel}: splash fixes applied")

    # 3. Point default KdenliveSettings ffmpeg/ffplay/ffprobe paths at bundled nativeLibraryDir binaries on Android.
    main_cpp = root / "src/main.cpp"
    if main_cpp.is_file():
        txt = main_cpp.read_text(encoding="utf-8")
        anchor = "    kdenlive_android::setupPlasmaAndPopupWM(app);"
        if anchor in txt and "libffmpeg.so" not in txt:
            repl = anchor + """
    {
        const QString libDir = app.applicationDirPath();
        const QString bundledFfmpeg = libDir + QStringLiteral("/libffmpeg.so");
        const QString bundledFfprobe = libDir + QStringLiteral("/libffprobe.so");
        const QString bundledFfplay = libDir + QStringLiteral("/libffplay.so");
        if (QFile::exists(bundledFfmpeg)) {
            KdenliveSettings::setFfmpegpath(bundledFfmpeg);
        }
        if (QFile::exists(bundledFfprobe)) {
            KdenliveSettings::setFfprobepath(bundledFfprobe);
        }
        if (QFile::exists(bundledFfplay)) {
            KdenliveSettings::setFfplaypath(bundledFfplay);
        }
    }"""
            txt = txt.replace(anchor, repl, 1)
            main_cpp.write_text(txt, encoding="utf-8")
            print("kdenlive src/main.cpp: configured bundled libffmpeg/libffprobe/libffplay paths")


def patch_renderserver_cpp(path: Path) -> None:
    text = path.read_text(encoding="utf-8")
    if "KDENLIVE_ANDROID_INPROC_ABORT" in text:
        print("kdenlive src/render/renderserver.cpp: already patched")
        return

    inc_anchor = '#include "mainwindow.h"'
    if inc_anchor not in text:
        raise SystemExit("ERROR: renderserver.cpp mainwindow.h include anchor not found")
    text = text.replace(
        inc_anchor,
        inc_anchor
        + """
#ifdef Q_OS_ANDROID
// KDENLIVE_ANDROID_INPROC_ABORT
#include "android_render.h"
#endif""",
        1,
    )

    abort_anchor = """void RenderServer::abortJob(const QString &job)
{
    if (m_jobSocket.contains(job)) {"""
    if abort_anchor in text:
        text = text.replace(
            abort_anchor,
            """void RenderServer::abortJob(const QString &job)
{
#ifdef Q_OS_ANDROID
    if (kdenlive_android::abortAndroidRenderJob(job)) {
        return;
    }
#endif
    if (m_jobSocket.contains(job)) {""",
            1,
        )

    abort_all_anchor = """void RenderServer::abortAllJobs()
{
    for (auto i = m_jobSocket.cbegin(), end = m_jobSocket.cend(); i != end; ++i) {"""
    if abort_all_anchor in text:
        text = text.replace(
            abort_all_anchor,
            """void RenderServer::abortAllJobs()
{
#ifdef Q_OS_ANDROID
    kdenlive_android::abortAllAndroidRenderJobs();
#endif
    for (auto i = m_jobSocket.cbegin(), end = m_jobSocket.cend(); i != end; ++i) {""",
            1,
        )

    path.write_text(text, encoding="utf-8")
    print("kdenlive src/render/renderserver.cpp: in-process render abort hooks patched")


def patch_clipcreationdialog_cpp(path: Path) -> None:
    text = path.read_text(encoding="utf-8")
    if "KDENLIVE_ANDROID_QFILEDIALOG" in text:
        print("kdenlive src/dialogs/clipcreationdialog.cpp: already patched")
        return

    inc_anchor = "#include <QDialog>"
    if inc_anchor in text and "#include <QFileDialog>" not in text:
        text = text.replace(inc_anchor, "#include <QDialog>\n#include <QFileDialog>", 1)

    folder_anchor = """    QString clipFolder = KRecentDirs::dir(QStringLiteral(":KdenliveClipFolder"));
    if (!QFileInfo::exists(clipFolder)) {
        clipFolder = QStandardPaths::writableLocation(QStandardPaths::MoviesLocation);
    }"""
    start_anchor = """    QScopedPointer<QDialog> dlg(new QDialog(static_cast<QWidget *>(doc->parent())));"""
    end_anchor = """    qDebug() << "/////////// found list" << list;"""

    if folder_anchor not in text or start_anchor not in text or end_anchor not in text:
        print("warning: clipcreationdialog.cpp anchors not found; skipping")
        return

    folder_replacement = """    QString clipFolder = KRecentDirs::dir(QStringLiteral(":KdenliveClipFolder"));
    if (!QFileInfo::exists(clipFolder)) {
        clipFolder = QStandardPaths::writableLocation(QStandardPaths::MoviesLocation);
    }
#ifdef Q_OS_ANDROID
    if (!QFileInfo::exists(clipFolder) || clipFolder.startsWith(QLatin1String("/data/")) || clipFolder.contains(QLatin1String("/Android/data/"))) {
        for (const QString &cand : {QStringLiteral("/storage/emulated/0/Movies"),
                                    QStringLiteral("/storage/emulated/0/Download"),
                                    QStringLiteral("/storage/emulated/0/DCIM"),
                                    QStringLiteral("/storage/emulated/0")}) {
            if (QDir(cand).exists()) {
                clipFolder = cand;
                break;
            }
        }
    }
#endif"""
    text = text.replace(folder_anchor, folder_replacement, 1)

    s_idx = text.index(start_anchor)
    e_idx = text.index(end_anchor, s_idx)
    orig_block = text[s_idx:e_idx]

    android_block = """    KSharedConfig::Ptr conf = KSharedConfig::openConfig();
    QPointer<QWindow> handle;
#ifdef Q_OS_ANDROID
    // KDENLIVE_ANDROID_QFILEDIALOG: KFileWidget requires an out-of-process kioworker/kio_file
    // helper that is not bundled on Android, leaving folder listings empty and failing stat().
    // Use Qt's in-process QFileDialog (QFileSystemModel) inside PlasmaWindowFrame instead.
    QFileDialog fileDlg(static_cast<QWidget *>(doc->parent()), i18n("Add Clip"), clipFolder);
    fileDlg.setOption(QFileDialog::DontUseNativeDialog, true);
    fileDlg.setOption(QFileDialog::ReadOnly, true);
    fileDlg.setFileMode(QFileDialog::ExistingFiles);
    fileDlg.setNameFilter(i18n(
        "Media files (*.mp4 *.mkv *.mov *.webm *.avi *.m4v *.ts *.mts *.mpg *.mpeg *.3gp "
        "*.mp3 *.wav *.aac *.flac *.ogg *.m4a *.opus "
        "*.png *.jpg *.jpeg *.webp *.bmp *.gif *.svg);;All files (*)"));
    QList<QUrl> sidebarUrls;
    for (const QString &cand : {QStringLiteral("/storage/emulated/0/Movies"),
                                QStringLiteral("/storage/emulated/0/Download"),
                                QStringLiteral("/storage/emulated/0/DCIM"),
                                QStringLiteral("/storage/emulated/0/Music"),
                                QStringLiteral("/storage/emulated/0/Pictures"),
                                QStringLiteral("/storage/emulated/0")}) {
        if (QDir(cand).exists()) {
            sidebarUrls.append(QUrl::fromLocalFile(cand));
        }
    }
    if (!sidebarUrls.isEmpty()) {
        fileDlg.setSidebarUrls(sidebarUrls);
    }
    fileDlg.resize(1100, 680);
    if (fileDlg.exec() == QDialog::Accepted) {
        KdenliveSettings::setAutoimagesequence(b->isChecked());
        KdenliveSettings::setIgnoresubdirstructure(bf->isChecked());
        list = fileDlg.selectedUrls();
        if (!list.isEmpty()) {
            KRecentDirs::add(QStringLiteral(":KdenliveClipFolder"),
                             list.constFirst().adjusted(QUrl::RemoveFilename).toLocalFile());
        }
    }
    delete f;
#else
""" + orig_block.replace("    KSharedConfig::Ptr conf = KSharedConfig::openConfig();\n", "").replace("    QWindow *handle = dlg->windowHandle();", "    handle = dlg->windowHandle();") + """#endif
"""
    text = text[:s_idx] + android_block + text[e_idx:]
    path.write_text(text, encoding="utf-8")
    print("kdenlive src/dialogs/clipcreationdialog.cpp: Android QFileDialog (DontUseNativeDialog) patched")


def main() -> int:
    if len(sys.argv) != 2:
        print("Usage: patch_kdenlive.py <kdenlive-source-dir>", file=sys.stderr)
        return 2
    root = Path(sys.argv[1])
    patch_main_cpp(root / "src/main.cpp")
    patch_opengl_video_widget(root / "src/monitor/openglvideowidget.cpp")
    patch_mlt_connection(root / "src/mltconnection.cpp")
    patch_src_cmake(root / "src/CMakeLists.txt")
    patch_splash_cpp(root / "src/dialogs/splash.cpp")
    patch_wizard_cpp(root / "src/dialogs/wizard.cpp")
    patch_clipcreationdialog_cpp(root / "src/dialogs/clipcreationdialog.cpp")
    patch_renderwidget_cpp(root / "src/dialogs/renderwidget.cpp")
    patch_renderserver_cpp(root / "src/render/renderserver.cpp")
    patch_kdenlivedoc_cpp(root / "src/doc/kdenlivedoc.cpp")
    patch_v16_fixes(root)
    patch_v17_fixes(root)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
