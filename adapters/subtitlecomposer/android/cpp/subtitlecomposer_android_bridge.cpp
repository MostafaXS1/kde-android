#include "subtitlecomposer_android_bridge.h"

#include <QApplication>
#include <QDir>
#include <QFile>
#include <QFileInfo>
#include <QIcon>
#include <QMainWindow>
#include <QMetaObject>
#include <QMimeDatabase>
#include <QMimeType>
#include <QResource>
#include <QString>
#include <QStringList>
#include <QUrl>

#ifdef Q_OS_ANDROID
#include <QJniObject>
#include <jni.h>
#endif

#define PLASMA_ANDROID_JNI_CLASS "com/anything/subtitlecomposer/SubtitleComposerActivity"
#define PLASMA_ANDROID_NATIVE_HANDLE_BACK_SYMBOL Java_com_anything_subtitlecomposer_SubtitleComposerActivity_nativeHandleBack
#define PLASMA_ANDROID_PREFER_WRITABLE_FILEDIALOG_DIR 1
#define PLASMA_ANDROID_APP_TITLE "Subtitle Composer"
#include "plasma_android.h"

#include "appglobal.h"
#include "application.h"
#include "mainwindow.h"

namespace subtitlecomposer_android {

static QStringList g_pendingIntents;
static bool g_ready = false;

static bool isSubtitleExtension(const QString &suffix)
{
    static const QStringList exts = {
        QStringLiteral("srt"), QStringLiteral("ass"), QStringLiteral("ssa"),
        QStringLiteral("vtt"), QStringLiteral("sub"), QStringLiteral("idx"),
        QStringLiteral("sbv"), QStringLiteral("mpl"), QStringLiteral("mpl2"),
        QStringLiteral("mpsub"), QStringLiteral("microdvd"), QStringLiteral("txt"),
        QStringLiteral("smi"), QStringLiteral("sami"), QStringLiteral("lrc"),
    };
    return exts.contains(suffix);
}

static bool isSubtitleMime(const QMimeType &mime)
{
    static const QStringList mimeList = {
        QStringLiteral("application/x-subrip"),
        QStringLiteral("text/x-ssa"),
        QStringLiteral("text/x-ass"),
        QStringLiteral("text/vtt"),
        QStringLiteral("text/x-microdvd"),
        QStringLiteral("text/x-mpsub"),
        QStringLiteral("text/x-subviewer"),
        QStringLiteral("text/x-mplsub"),
        QStringLiteral("text/x-tmplayer"),
        QStringLiteral("text/x-tmplayer+"),
        QStringLiteral("application/x-vobsub"),
    };
    for (const QString &m : mimeList) {
        if (mime.inherits(m)) {
            return true;
        }
    }
    return false;
}

static bool isMediaMime(const QMimeType &mime)
{
    const QString name = mime.name();
    if (name.startsWith(QLatin1String("video/")) || name.startsWith(QLatin1String("audio/"))) {
        return true;
    }
    static const QStringList mimeList = {
        QStringLiteral("video/webm"),
        QStringLiteral("video/x-msvideo"),
        QStringLiteral("video/mp2t"),
        QStringLiteral("application/x-matroska"),
        QStringLiteral("video/x-matroska"),
        QStringLiteral("video/mp4"),
        QStringLiteral("video/mpeg"),
        QStringLiteral("video/ogg"),
    };
    for (const QString &m : mimeList) {
        if (mime.inherits(m)) {
            return true;
        }
    }
    return false;
}

static bool isMediaExtension(const QString &suffix)
{
    static const QStringList exts = {
        QStringLiteral("avi"), QStringLiteral("divx"), QStringLiteral("flv"),
        QStringLiteral("m2ts"), QStringLiteral("mkv"), QStringLiteral("mov"),
        QStringLiteral("mp4"), QStringLiteral("mpeg"), QStringLiteral("mpg"),
        QStringLiteral("m4v"), QStringLiteral("ogm"), QStringLiteral("ogv"),
        QStringLiteral("rmvb"), QStringLiteral("ts"), QStringLiteral("vob"),
        QStringLiteral("webm"), QStringLiteral("wmv"), QStringLiteral("3gp"),
        QStringLiteral("aac"), QStringLiteral("ac3"), QStringLiteral("ape"),
        QStringLiteral("flac"), QStringLiteral("la"), QStringLiteral("m4a"),
        QStringLiteral("mac"), QStringLiteral("mp+"), QStringLiteral("mp2"),
        QStringLiteral("mp3"), QStringLiteral("mpc"), QStringLiteral("mpp"),
        QStringLiteral("ofr"), QStringLiteral("oga"), QStringLiteral("ogg"),
        QStringLiteral("opus"), QStringLiteral("pac"), QStringLiteral("ra"),
        QStringLiteral("spx"), QStringLiteral("tta"), QStringLiteral("wav"),
        QStringLiteral("wma"), QStringLiteral("wv"),
    };
    return exts.contains(suffix);
}

void flushPendingIntents()
{
    if (!g_ready || g_pendingIntents.isEmpty()) {
        return;
    }
    SubtitleComposer::Application *app = SubtitleComposer::app();
    if (!app || !app->mainWindow()) {
        return;
    }
    const QStringList pending = g_pendingIntents;
    g_pendingIntents.clear();
    for (const QString &uri : pending) {
        const QUrl url = QUrl::fromEncoded(uri.toUtf8());
        if (!url.isValid()) {
            continue;
        }
        const QString localPath = url.toLocalFile();
        const QString suffix = QFileInfo(localPath).suffix().toLower();
        const QMimeType mime = localPath.isEmpty() ? QMimeType() : QMimeDatabase().mimeTypeForFile(localPath, QMimeDatabase::MatchExtension);
        if (isMediaExtension(suffix) || isMediaMime(mime)) {
            qInfo() << "SubtitleComposerAndroidBridge opening media intent:" << url.toString();
            app->openVideo(url);
        } else if (isSubtitleExtension(suffix) || isSubtitleMime(mime) || !localPath.isEmpty()) {
            qInfo() << "SubtitleComposerAndroidBridge opening subtitle intent:" << url.toString();
            app->openSubtitle(url);
        }
    }
}

void deliverIntent(const QString &uri)
{
    if (uri.isEmpty()) {
        return;
    }
    if (!g_ready || !SubtitleComposer::app() || !SubtitleComposer::app()->mainWindow()) {
        g_pendingIntents.append(uri);
        return;
    }
    g_pendingIntents.append(uri);
    flushPendingIntents();
}

void markReady()
{
    g_ready = true;
    flushPendingIntents();
}

void setupApplication(QApplication &app)
{
#ifdef Q_OS_ANDROID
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
#else
    Q_UNUSED(app);
#endif
}

void attachToolbarButton(QMainWindow *mw)
{
    if (!mw) {
        return;
    }
    plasma_android::attachAndroidToolbarButton(mw);
}

} // namespace subtitlecomposer_android

#ifdef Q_OS_ANDROID
extern "C" JNIEXPORT void JNICALL
Java_com_anything_subtitlecomposer_SubtitleComposerActivity_openIntent(JNIEnv *env, jclass, jstring jUri)
{
    if (!jUri) {
        return;
    }
    const char *utf = env->GetStringUTFChars(jUri, nullptr);
    if (!utf) {
        return;
    }
    const QString uri = QString::fromUtf8(utf);
    env->ReleaseStringUTFChars(jUri, utf);
    if (uri.isEmpty() || !QCoreApplication::instance()) {
        return;
    }
    QMetaObject::invokeMethod(QCoreApplication::instance(), [uri]() {
        subtitlecomposer_android::deliverIntent(uri);
    }, Qt::QueuedConnection);
}
#endif
