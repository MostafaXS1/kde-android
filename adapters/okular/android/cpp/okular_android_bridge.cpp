#include "okular_android_bridge.h"

#include <QApplication>
#include <QCoreApplication>
#include <QDir>
#include <QFile>
#include <QFileInfo>
#include <QIcon>
#include <QMainWindow>
#include <QMetaObject>
#include <QResource>
#include <QString>
#include <QStringList>
#include <QTimer>
#include <QUrl>
#include <QWidget>

#ifdef Q_OS_ANDROID
#include <QJniObject>
#include <jni.h>
#endif

#define PLASMA_ANDROID_JNI_CLASS "com/anything/okular/OkularActivity"
#define PLASMA_ANDROID_NATIVE_HANDLE_BACK_SYMBOL Java_com_anything_okular_OkularActivity_nativeHandleBack
#define PLASMA_ANDROID_PREFER_WRITABLE_FILEDIALOG_DIR 1
#define PLASMA_ANDROID_APP_TITLE "Okular"
#include "plasma_android.h"
#include "../shellutils.h"

namespace okular_android {

static QStringList g_pendingIntents;
static bool g_ready = false;

static bool invokeOpenDocument(QWidget *shell, const QUrl &url, const QString &options)
{
    if (!shell || !url.isValid()) {
        return false;
    }
    bool ok = false;
    const bool invoked = QMetaObject::invokeMethod(
        shell,
        "openDocument",
        Qt::DirectConnection,
        Q_RETURN_ARG(bool, ok),
        Q_ARG(QString, url.toString()),
        Q_ARG(QString, options));
    return invoked && ok;
}

static bool openDocumentUri(const QString &uri)
{
    const QString trimmed = uri.trimmed();
    if (trimmed.isEmpty()) {
        return false;
    }
    QUrl url = trimmed.startsWith(QLatin1Char('/'))
        ? QUrl::fromLocalFile(trimmed)
        : QUrl(trimmed);
    if (!url.isValid()) {
        return false;
    }

    QWidget *shell = nullptr;
    for (QWidget *w : QApplication::topLevelWidgets()) {
        if (w && w->isWindow() && QByteArray(w->metaObject()->className()) == QByteArrayLiteral("Shell")) {
            shell = w;
            break;
        }
    }
    if (!shell) {
        if (QWidget *active = QApplication::activeWindow()) {
            if (QByteArray(active->metaObject()->className()) == QByteArrayLiteral("Shell")) {
                shell = active;
            }
        }
    }
    if (!shell) {
        return false;
    }

    const QString plainOptions =
        ShellUtils::serializeOptions(false, false, false, false, false, QString(), QString(), QString());
    if (invokeOpenDocument(shell, url, plainOptions)) {
        return true;
    }
    const QString replaceOptions =
        ShellUtils::serializeOptions(false, false, false, true, false, QString(), QString(), QString());
    return invokeOpenDocument(shell, url, replaceOptions);
}

void flushPendingIntents()
{
    if (!g_ready || g_pendingIntents.isEmpty()) {
        return;
    }
    const QStringList pending = g_pendingIntents;
    g_pendingIntents.clear();
    for (const QString &uri : pending) {
        if (!openDocumentUri(uri)) {
            qWarning() << "okular_android: unable to deliver pending intent URI" << uri;
        }
    }
}

void deliverIntent(const QString &uri)
{
    if (uri.isEmpty()) {
        return;
    }
    g_pendingIntents.append(uri);
    if (g_ready) {
        flushPendingIntents();
    }
}

void setupApplication(QApplication &app)
{
#ifdef Q_OS_ANDROID
    app.addLibraryPath(QCoreApplication::applicationDirPath());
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
    QApplication::setWindowIcon(QIcon::fromTheme(QStringLiteral("okular")));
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

void markReady()
{
    g_ready = true;
    flushPendingIntents();
    for (QWidget *w : QApplication::topLevelWidgets()) {
        if (auto *mw = qobject_cast<QMainWindow *>(w)) {
            plasma_android::attachAndroidToolbarButton(mw);
        }
    }
    QTimer::singleShot(700, []() {
        if (!QCoreApplication::instance()) {
            return;
        }
        for (QWidget *w : QApplication::topLevelWidgets()) {
            if (auto *mw = qobject_cast<QMainWindow *>(w)) {
                plasma_android::attachAndroidToolbarButton(mw);
            }
        }
    });
}

} // namespace okular_android

#ifdef Q_OS_ANDROID
extern "C" JNIEXPORT void JNICALL
Java_com_anything_okular_OkularActivity_openIntent(JNIEnv *env, jclass, jstring jUri)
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
    QMetaObject::invokeMethod(
        QCoreApplication::instance(),
        [uri]() {
            okular_android::deliverIntent(uri);
        },
        Qt::QueuedConnection);
}
#endif
