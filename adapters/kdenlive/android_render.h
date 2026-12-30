#pragma once

// In-process MLT rendering engine for Kdenlive on Android.
//
// Why in-process instead of spawning libkdenlive_render.so -> libmelt.so:
//   1. Qt6Core on Android calls QJniEnvironment::getJniEnv() inside QCoreApplicationPrivate::init(),
//      which null-derefs and SIGSEGVs in any forked child executable with no JavaVM*.
//   2. Standalone libmelt.so segfaults when loading lib_mltplugin_qt6.so without QApplication.
//   3. Running in-process shares the live JavaVM*, av_jni_set_java_vm(), Mlt::Repository, and
//      lib_mltplugin_qt6.so, and enables MediaCodec hardware video encoding (h264/hevc_mediacodec
//      with ndk_codec=1 + safe mpeg4 fallback).

#include <QCoreApplication>
#include <QDateTime>
#include <QDir>
#include <QDomDocument>
#include <QFile>
#include <QFileInfo>
#include <QHash>
#include <QMetaObject>
#include <QMutex>
#include <QMutexLocker>
#include <QPointer>
#include <QTextStream>
#include <QThread>
#include <QUrl>

#include <atomic>
#include <memory>
#include <thread>

#include <mlt++/Mlt.h>

#include "mainwindow.h"

namespace kdenlive_android {

struct RenderJobControl {
    std::atomic<bool> aborted{false};
};

inline QMutex &renderJobsMutex()
{
    static QMutex m;
    return m;
}

inline QHash<QString, std::shared_ptr<RenderJobControl>> &renderJobsMap()
{
    static QHash<QString, std::shared_ptr<RenderJobControl>> map;
    return map;
}

inline void registerRenderJob(const QString &url, const std::shared_ptr<RenderJobControl> &ctrl)
{
    QMutexLocker lock(&renderJobsMutex());
    renderJobsMap().insert(url, ctrl);
}

inline void unregisterRenderJob(const QString &url, const std::shared_ptr<RenderJobControl> &ctrl)
{
    QMutexLocker lock(&renderJobsMutex());
    auto it = renderJobsMap().find(url);
    if (it != renderJobsMap().end() && it.value() == ctrl) {
        renderJobsMap().erase(it);
    }
}

inline bool abortAndroidRenderJob(const QString &url)
{
    QMutexLocker lock(&renderJobsMutex());
    auto it = renderJobsMap().find(url);
    if (it != renderJobsMap().end() && it.value()) {
        it.value()->aborted.store(true);
        return true;
    }
    return false;
}

inline void abortAllAndroidRenderJobs()
{
    QMutexLocker lock(&renderJobsMutex());
    for (auto it = renderJobsMap().begin(); it != renderJobsMap().end(); ++it) {
        if (it.value()) {
            it.value()->aborted.store(true);
        }
    }
}

inline QString normalizeTargetPath(QString target)
{
    if (target.startsWith(QLatin1String("file:"), Qt::CaseInsensitive)) {
        target = QUrl(target).toLocalFile();
    }
    return QDir::cleanPath(QDir::fromNativeSeparators(target));
}

inline QString defaultBitrateForProfile(const Mlt::Profile &profile)
{
    const qint64 pixels = qint64(qMax(1, profile.width())) * qint64(qMax(1, profile.height()));
    if (pixels >= 3840LL * 2160LL) {
        return QStringLiteral("24M");
    }
    if (pixels >= 1920LL * 1080LL) {
        return QStringLiteral("8M");
    }
    if (pixels >= 1280LL * 720LL) {
        return QStringLiteral("4M");
    }
    return QStringLiteral("2M");
}

inline void applyConsumerPropsForAndroid(Mlt::Consumer &consumer,
                                         const QDomElement &consumerEl,
                                         const Mlt::Profile &profile,
                                         bool forceMpeg4Fallback)
{
    const QDomNamedNodeMap attrs = consumerEl.attributes();
    QString format;
    QString vcodec;
    QString acodec;
    bool hasBitrate = false;

    for (int i = 0; i < attrs.count(); ++i) {
        const QDomAttr a = attrs.item(i).toAttr();
        const QString name = a.name();
        const QString val = a.value();
        if (name == QLatin1String("mlt_service") || name == QLatin1String("target")
            || name == QLatin1String("in") || name == QLatin1String("out")
            || name == QLatin1String("real_time") || name == QLatin1String("terminate_on_pause")) {
            continue;
        }
        if (name == QLatin1String("f")) {
            format = val.toLower();
        } else if (name == QLatin1String("vcodec") || name == QLatin1String("c:v")) {
            vcodec = val.toLower();
        } else if (name == QLatin1String("acodec") || name == QLatin1String("c:a")) {
            acodec = val.toLower();
        } else if (name == QLatin1String("vb") || name == QLatin1String("b") || name == QLatin1String("b:v")) {
            hasBitrate = true;
        }
    }

    // Map encoders absent from our MediaCodec FFmpeg build onto hardware MediaCodec encoders
    // (or mpeg4 fallback). Verified live on M2007J20CG: h264_mediacodec + yuv420p + ndk_codec=1
    // and hevc_mediacodec + nv12 + ndk_codec=1 both exit RC=0 with valid MP4 output.
    QString mappedVcodec = vcodec;
    QString mappedPixFmt;
    bool isMediaCodec = false;
    if (forceMpeg4Fallback) {
        mappedVcodec = QStringLiteral("mpeg4");
        mappedPixFmt = QStringLiteral("yuv420p");
    } else if (vcodec == QLatin1String("libx264") || vcodec == QLatin1String("h264")
               || vcodec == QLatin1String("libopenh264") || vcodec == QLatin1String("h264_nvenc")
               || vcodec == QLatin1String("h264_vaapi") || vcodec == QLatin1String("h264_qsv")) {
        mappedVcodec = QStringLiteral("h264_mediacodec");
        mappedPixFmt = QStringLiteral("yuv420p");
        isMediaCodec = true;
    } else if (vcodec == QLatin1String("libx265") || vcodec == QLatin1String("hevc")
               || vcodec == QLatin1String("hevc_nvenc") || vcodec == QLatin1String("hevc_vaapi")) {
        mappedVcodec = QStringLiteral("hevc_mediacodec");
        mappedPixFmt = QStringLiteral("nv12");
        isMediaCodec = true;
    } else if (vcodec == QLatin1String("libvpx-vp9") || vcodec == QLatin1String("vp9")) {
        mappedVcodec = QStringLiteral("vp9_mediacodec");
        mappedPixFmt = QStringLiteral("yuv420p");
        isMediaCodec = true;
    } else if (vcodec == QLatin1String("libvpx") || vcodec == QLatin1String("vp8")) {
        mappedVcodec = QStringLiteral("vp8_mediacodec");
        mappedPixFmt = QStringLiteral("yuv420p");
        isMediaCodec = true;
    } else if (vcodec == QLatin1String("libaom-av1") || vcodec == QLatin1String("libsvtav1")) {
        mappedVcodec = QStringLiteral("av1_mediacodec");
        mappedPixFmt = QStringLiteral("yuv420p");
        isMediaCodec = true;
    } else if (vcodec.endsWith(QLatin1String("_mediacodec"))) {
        isMediaCodec = true;
        mappedPixFmt = vcodec.startsWith(QLatin1String("hevc")) ? QStringLiteral("nv12") : QStringLiteral("yuv420p");
    }

    QString mappedAcodec = acodec;
    if (acodec == QLatin1String("libmp3lame") || acodec == QLatin1String("libfdk_aac")
        || acodec == QLatin1String("libvo_aacenc")) {
        mappedAcodec = (format == QLatin1String("webm")) ? QStringLiteral("opus") : QStringLiteral("aac");
    } else if (acodec == QLatin1String("libopus")) {
        mappedAcodec = QStringLiteral("opus");
    } else if (acodec == QLatin1String("libvorbis")) {
        mappedAcodec = QStringLiteral("vorbis");
    }

    const bool dropCodecSpecific = isMediaCodec || forceMpeg4Fallback;
    for (int i = 0; i < attrs.count(); ++i) {
        const QDomAttr a = attrs.item(i).toAttr();
        const QString name = a.name();
        const QString val = a.value();
        if (name == QLatin1String("mlt_service") || name == QLatin1String("target")
            || name == QLatin1String("in") || name == QLatin1String("out")
            || name == QLatin1String("real_time") || name == QLatin1String("terminate_on_pause")) {
            continue;
        }
        if (name == QLatin1String("vcodec") || name == QLatin1String("c:v")
            || name == QLatin1String("acodec") || name == QLatin1String("c:a")
            || name == QLatin1String("pix_fmt")) {
            continue;
        }
        if (dropCodecSpecific && (name == QLatin1String("preset") || name == QLatin1String("crf")
            || name == QLatin1String("tune") || name == QLatin1String("x264-params")
            || name == QLatin1String("x265-params") || name == QLatin1String("x264opts")
            || name == QLatin1String("x265opts") || name == QLatin1String("vprofile")
            || name == QLatin1String("profile:v") || name == QLatin1String("level")
            || name == QLatin1String("qp") || name == QLatin1String("rc-lookahead")
            || name == QLatin1String("deadline") || name == QLatin1String("cpu-used")
            || name == QLatin1String("row-mt") || name == QLatin1String("tile-columns")
            || name == QLatin1String("aq-mode") || name == QLatin1String("aq-strength")
            || name == QLatin1String("subq") || name == QLatin1String("refs")
            || name == QLatin1String("bf") || name == QLatin1String("me_method")
            || name == QLatin1String("sc_threshold") || name == QLatin1String("keyint_min")
            || name == QLatin1String("properties") || name == QLatin1String("passes"))) {
            continue;
        }
        consumer.set(name.toUtf8().constData(), val.toUtf8().constData());
    }

    if (!mappedVcodec.isEmpty()) {
        consumer.set("vcodec", mappedVcodec.toUtf8().constData());
    }
    if (!mappedPixFmt.isEmpty()) {
        consumer.set("pix_fmt", mappedPixFmt.toUtf8().constData());
    }
    if (isMediaCodec) {
        consumer.set("ndk_codec", "1");
        if (!hasBitrate) {
            consumer.set("vb", defaultBitrateForProfile(profile).toUtf8().constData());
        }
    } else if (forceMpeg4Fallback) {
        consumer.set("qscale", "3");
    }
    if (!mappedAcodec.isEmpty()) {
        consumer.set("acodec", mappedAcodec.toUtf8().constData());
    }
    consumer.set("real_time", -1);
    consumer.set("terminate_on_pause", 1);
}

inline bool startAndroidRenderJob(const QStringList &rendererArgs,
                                  const QString &displayTarget,
                                  MainWindow *mw)
{
    if (!mw || rendererArgs.size() < 3) {
        return false;
    }

    QString playlistPath;
    QString outputOverride;
    bool debugMode = false;
    QStringList pos;
    for (int i = 0; i < rendererArgs.size(); ++i) {
        const QString &arg = rendererArgs[i];
        if ((arg == QLatin1String("-o") || arg == QLatin1String("--output")) && i + 1 < rendererArgs.size()) {
            outputOverride = rendererArgs[++i];
        } else if (arg == QLatin1String("--pid") && i + 1 < rendererArgs.size()) {
            ++i;
        } else if (arg == QLatin1String("--subtitle") && i + 1 < rendererArgs.size()) {
            ++i;
        } else if (arg == QLatin1String("--debug")) {
            debugMode = true;
        } else {
            pos.append(arg);
        }
    }
    if (pos.size() < 3 || pos[0] != QLatin1String("delivery")) {
        qWarning() << "AndroidRender: unsupported render mode args=" << rendererArgs;
        return false;
    }
    playlistPath = pos[2];

    QFile xmlFile(playlistPath);
    QDomDocument doc;
    if (!xmlFile.open(QIODevice::ReadOnly)) {
        const QString err = QStringLiteral("Failed to open render playlist: %1").arg(playlistPath);
        qWarning() << "AndroidRender:" << err;
        QMetaObject::invokeMethod(mw, "setRenderingFinished", Qt::QueuedConnection,
                                  Q_ARG(QString, displayTarget), Q_ARG(int, -2), Q_ARG(QString, err));
        return true;
    }
    if (!doc.setContent(&xmlFile)) {
        xmlFile.close();
        const QString err = QStringLiteral("Failed to parse render playlist XML: %1").arg(playlistPath);
        qWarning() << "AndroidRender:" << err;
        QMetaObject::invokeMethod(mw, "setRenderingFinished", Qt::QueuedConnection,
                                  Q_ARG(QString, displayTarget), Q_ARG(int, -2), Q_ARG(QString, err));
        return true;
    }
    xmlFile.close();

    const QDomElement root = doc.documentElement();
    const QDomElement consumerEl = root.firstChildElement(QStringLiteral("consumer"));
    const QDomElement profileEl = root.firstChildElement(QStringLiteral("profile"));
    QString targetPath = !outputOverride.isEmpty()
        ? normalizeTargetPath(outputOverride)
        : normalizeTargetPath(consumerEl.attribute(QStringLiteral("target")));
    if (targetPath.isEmpty()) {
        targetPath = normalizeTargetPath(displayTarget);
    }
    const QString reportUrl = !displayTarget.isEmpty() ? displayTarget : targetPath;
    const int inPt = consumerEl.attribute(QStringLiteral("in"), QStringLiteral("-1")).toInt();
    const int outPt = consumerEl.attribute(QStringLiteral("out"), QStringLiteral("-1")).toInt();

    QFileInfo outInfo(targetPath);
    QDir().mkpath(outInfo.absolutePath());

    // Capture XML metadata for worker thread
    const QString consumerXml = [&]() {
        QString s;
        QTextStream ts(&s);
        consumerEl.save(ts, 0);
        return s;
    }();
    const QString profileXml = [&]() {
        QString s;
        QTextStream ts(&s);
        profileEl.save(ts, 0);
        return s;
    }();

    const bool erasePlaylist = !debugMode && playlistPath.startsWith(QDir::tempPath());
    auto ctrl = std::make_shared<RenderJobControl>();
    registerRenderJob(reportUrl, ctrl);
    if (targetPath != reportUrl) {
        registerRenderJob(targetPath, ctrl);
    }
    QPointer<MainWindow> safeMw(mw);

    qInfo() << "AndroidRender: starting in-process MLT render playlist=" << playlistPath
            << "target=" << targetPath << "in=" << inPt << "out=" << outPt;

    std::thread([safeMw, ctrl, playlistPath, targetPath, reportUrl, consumerXml, profileXml,
                 inPt, outPt, erasePlaylist]() {
        auto notifyProgress = [&](int pct, int frame, int total) {
            if (safeMw) {
                QMetaObject::invokeMethod(safeMw.data(), "setRenderingProgress", Qt::QueuedConnection,
                                          Q_ARG(QString, reportUrl),
                                          Q_ARG(int, pct),
                                          Q_ARG(int, frame),
                                          Q_ARG(int, total));
            }
        };
        auto notifyFinished = [&](int status, const QString &error) {
            unregisterRenderJob(reportUrl, ctrl);
            if (targetPath != reportUrl) {
                unregisterRenderJob(targetPath, ctrl);
            }
            if (erasePlaylist) {
                QFile::remove(playlistPath);
            }
            if (safeMw) {
                QMetaObject::invokeMethod(safeMw.data(), "setRenderingFinished", Qt::QueuedConnection,
                                          Q_ARG(QString, reportUrl),
                                          Q_ARG(int, status),
                                          Q_ARG(QString, error));
            }
        };

        QDomDocument cDoc, pDoc;
        cDoc.setContent(consumerXml);
        pDoc.setContent(profileXml);
        const QDomElement cEl = cDoc.documentElement();
        const QDomElement pEl = pDoc.documentElement();

        Mlt::Profile profile;
        if (!pEl.isNull()) {
            const int w = pEl.attribute(QStringLiteral("width")).toInt();
            const int h = pEl.attribute(QStringLiteral("height")).toInt();
            if (w > 0 && h > 0) {
                profile.set_width(w);
                profile.set_height(h);
                profile.set_progressive(pEl.attribute(QStringLiteral("progressive"), QStringLiteral("1")).toInt());
                profile.set_sample_aspect(
                    qMax(1, pEl.attribute(QStringLiteral("sample_aspect_num"), QStringLiteral("1")).toInt()),
                    qMax(1, pEl.attribute(QStringLiteral("sample_aspect_den"), QStringLiteral("1")).toInt()));
                profile.set_display_aspect(
                    qMax(1, pEl.attribute(QStringLiteral("display_aspect_num"), QStringLiteral("16")).toInt()),
                    qMax(1, pEl.attribute(QStringLiteral("display_aspect_den"), QStringLiteral("9")).toInt()));
                profile.set_frame_rate(
                    qMax(1, pEl.attribute(QStringLiteral("frame_rate_num"), QStringLiteral("30")).toInt()),
                    qMax(1, pEl.attribute(QStringLiteral("frame_rate_den"), QStringLiteral("1")).toInt()));
                profile.set_colorspace(pEl.attribute(QStringLiteral("colorspace"), QStringLiteral("709")).toInt());
                profile.set_explicit(1);
            }
        }

        const QString xmlRes = QStringLiteral("xml:%1").arg(playlistPath);
        auto runAttempt = [&](bool forceMpeg4, QString &outErr) -> bool {
            std::unique_ptr<Mlt::Producer> base(new Mlt::Producer(profile, nullptr, xmlRes.toUtf8().constData()));
            if (!base || !base->is_valid()) {
                outErr = QStringLiteral("Failed to load MLT playlist: %1").arg(playlistPath);
                return false;
            }
            std::unique_ptr<Mlt::Producer> prod;
            if (inPt >= 0 && outPt >= inPt) {
                prod.reset(base->cut(inPt, outPt));
                if (!prod || !prod->is_valid()) {
                    prod = std::move(base);
                }
            } else {
                prod = std::move(base);
            }

            const int totalFrames = qMax(1, prod->get_playtime());
            const QString targetSpec = QStringLiteral("avformat:%1").arg(targetPath);
            std::unique_ptr<Mlt::Consumer> cons(new Mlt::Consumer(profile, targetSpec.toUtf8().constData()));
            if (!cons || !cons->is_valid()) {
                outErr = QStringLiteral("MLT avformat consumer could not be created for %1").arg(targetPath);
                return false;
            }
            applyConsumerPropsForAndroid(*cons, cEl, profile, forceMpeg4);

            qInfo() << "AndroidRender: attempt forceMpeg4=" << forceMpeg4
                    << "vcodec=" << cons->get("vcodec")
                    << "acodec=" << cons->get("acodec")
                    << "pix_fmt=" << cons->get("pix_fmt")
                    << "totalFrames=" << totalFrames;

            cons->connect(*prod);
            notifyProgress(0, 0, totalFrames);
            if (cons->start() != 0) {
                outErr = QStringLiteral("Failed to start avformat consumer (vcodec=%1)")
                             .arg(QString::fromUtf8(cons->get("vcodec") ? cons->get("vcodec") : ""));
                return false;
            }

            int lastPct = -1;
            while (!cons->is_stopped()) {
                if (ctrl->aborted.load()) {
                    cons->stop();
                    QFile::remove(targetPath);
                    outErr = QStringLiteral("aborted");
                    return false;
                }
                const int pos = qMax(0, int(cons->position()));
                const int pct = qBound(0, (pos * 100) / totalFrames, 99);
                if (pct > lastPct) {
                    lastPct = pct;
                    notifyProgress(pct, pos, totalFrames);
                }
                QThread::msleep(150);
            }
            cons->stop();
            cons->purge();

            const QFileInfo doneInfo(targetPath);
            if (!doneInfo.exists() || doneInfo.size() <= 0) {
                outErr = QStringLiteral("Render finished with empty or missing file (vcodec=%1)")
                             .arg(QString::fromUtf8(cons->get("vcodec") ? cons->get("vcodec") : ""));
                return false;
            }
            notifyProgress(100, totalFrames, totalFrames);
            qInfo() << "AndroidRender: finished OK size=" << doneInfo.size() << "bytes path=" << targetPath;
            return true;
        };

        QString err;
        bool ok = runAttempt(false, err);
        if (!ok && ctrl->aborted.load()) {
            notifyFinished(-3, QString());
            return;
        }
        if (!ok) {
            qWarning() << "AndroidRender: primary attempt failed (" << err << "); retrying with mpeg4+aac";
            QFile::remove(targetPath);
            QString err2;
            ok = runAttempt(true, err2);
            if (!ok && ctrl->aborted.load()) {
                notifyFinished(-3, QString());
                return;
            }
            if (!ok) {
                qCritical() << "AndroidRender: FAILED primary=" << err << "fallback=" << err2;
                notifyFinished(-2, err + QStringLiteral("\nFallback: ") + err2);
                return;
            }
        }
        notifyFinished(-1, QString());
    }).detach();

    return true;
}

} // namespace kdenlive_android
