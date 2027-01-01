#include "calligrasheets_android_bridge.h"

#include <QApplication>
#include <QCoreApplication>
#include <QDir>
#include <QFile>
#include <QIcon>
#include <QMainWindow>
#include <QMenuBar>
#include <QMetaObject>
#include <QResource>
#include <QString>
#include <QStringList>
#include <QTimer>
#include <QToolBar>
#include <QUrl>
#include <QWidget>
#include <QDebug>

#include "KoAndroidHooks.h"
#include "KoApplication.h"

#ifdef Q_OS_ANDROID
#include <QJniObject>
#include <jni.h>
#endif

#define PLASMA_ANDROID_JNI_CLASS "com/anything/calligrasheets/CalligraSheetsActivity"
#define PLASMA_ANDROID_NATIVE_HANDLE_BACK_SYMBOL Java_com_anything_calligrasheets_CalligraSheetsActivity_nativeHandleBack
#define PLASMA_ANDROID_PREFER_WRITABLE_FILEDIALOG_DIR 1
#define PLASMA_ANDROID_APP_TITLE "Calligra Sheets"
#include "plasma_android.h"

namespace calligrasheets_android {

namespace {

bool g_ready = false;
QStringList g_pendingIntents;

void configureMainWindow(QMainWindow *mw)
{
    if (!mw) {
        return;
    }
    if (QMenuBar *mb = mw->menuBar()) {
        mb->setNativeMenuBar(false);
        mb->setVisible(true);
    }
    QToolBar *target = mw->findChild<QToolBar *>(QStringLiteral("mainToolBar"));
    if (!target) {
        const QList<QToolBar *> bars = mw->findChildren<QToolBar *>();
        for (QToolBar *tb : bars) {
            if (tb && !tb->actions().isEmpty()) {
                target = tb;
                break;
            }
        }
    }
    if (target) {
        target->setVisible(true);
    }
    plasma_android::attachAndroidToolbarButton(mw);
}

bool openDecodedUri(const QString &uriString)
{
    const QString trimmed = uriString.trimmed();
    if (trimmed.isEmpty()) {
        return false;
    }
    QUrl url;
    if (trimmed.startsWith(QLatin1Char('/'))) {
        url = QUrl::fromLocalFile(trimmed);
    } else {
        url = QUrl(trimmed);
    }
    if (!url.isValid()) {
        return false;
    }
    KoApplication *app = KoApplication::koApplication();
    if (!app) {
        return false;
    }
    return app->openDocumentUrl(url);
}

void flushPendingIntents()
{
    if (!g_ready || g_pendingIntents.isEmpty()) {
        return;
    }
    const QStringList pending = g_pendingIntents;
    g_pendingIntents.clear();
    for (const QString &uri : pending) {
        if (!openDecodedUri(uri)) {
            qWarning() << "calligrasheets_android: unable to open pending intent URI" << uri;
        }
    }
}

void configureAllMainWindows()
{
    const auto widgets = QApplication::topLevelWidgets();
    for (QWidget *w : widgets) {
        if (auto *mw = qobject_cast<QMainWindow *>(w)) {
            configureMainWindow(mw);
        }
    }
}

} // namespace

void setupApplication(QApplication &app)
{
#ifdef Q_OS_ANDROID
    app.addLibraryPath(QCoreApplication::applicationDirPath());
    const QString home = QString::fromLocal8Bit(qgetenv("HOME"));
    const QString iconsBase = home + QStringLiteral("/icons");
    const QString breezeDarkRcc = iconsBase + QStringLiteral("/breeze/breeze-icons-dark.rcc");
    if (QFile::exists(breezeDarkRcc)) {
        if (!QResource::registerResource(breezeDarkRcc, QStringLiteral("/icons/breeze-dark"))) {
            QResource::registerResource(breezeDarkRcc);
            QResource::registerResource(breezeDarkRcc, QStringLiteral("/icons/breeze-dark"));
        }
        QResource::registerResource(breezeDarkRcc, QStringLiteral("/icons/breeze"));
    }
    QStringList iconPaths = QIcon::themeSearchPaths();
    if (!iconPaths.contains(QStringLiteral(":/icons"))) {
        iconPaths.prepend(QStringLiteral(":/icons"));
    }
    if (!home.isEmpty() && QDir(iconsBase).exists() && !iconPaths.contains(iconsBase)) {
        iconPaths.prepend(iconsBase);
    }
    QIcon::setThemeSearchPaths(iconPaths);
    plasma_android::setupIconThemePaths();
    QIcon::setThemeName(QStringLiteral("breeze-dark"));
    QIcon::setFallbackThemeName(QStringLiteral("breeze"));
    const QString appPng = iconsBase + QStringLiteral("/hicolor/128x128/apps/calligrasheets.png");
    if (QFile::exists(appPng)) {
        QIcon::setFallbackSearchPaths(QStringList() << (iconsBase + QStringLiteral("/hicolor/128x128/apps")) << iconsBase);
        app.setWindowIcon(QIcon(appPng));
    } else {
        const QIcon ic = QIcon::fromTheme(QStringLiteral("calligrasheets"));
        if (!ic.isNull()) {
            app.setWindowIcon(ic);
        }
    }
    KoAndroidHooks::setMainWindowHook([](QMainWindow *mw) {
        configureMainWindow(mw);
        if (mw) {
            QPointer<QMainWindow> safe(mw);
            QTimer::singleShot(250, mw, [safe]() {
                if (safe) {
                    configureMainWindow(safe.data());
                }
            });
        }
    });
    plasma_android::setupPlasmaAndPopupWM(app);
#else
    Q_UNUSED(app);
#endif
}

void deliverIntent(const QString &uri)
{
    if (uri.isEmpty()) {
        return;
    }
    if (!g_ready) {
        g_pendingIntents.append(uri);
        return;
    }
    if (!openDecodedUri(uri)) {
        qWarning() << "calligrasheets_android: unable to open intent URI" << uri;
    }
}

void markReady()
{
    g_ready = true;
    configureAllMainWindows();
    flushPendingIntents();
    QTimer::singleShot(0, []() { configureAllMainWindows(); });
    QTimer::singleShot(350, []() { configureAllMainWindows(); });
    QTimer::singleShot(800, []() { configureAllMainWindows(); });
}

} // namespace calligrasheets_android

#ifdef Q_OS_ANDROID
extern "C" JNIEXPORT void JNICALL
Java_com_anything_calligrasheets_CalligraSheetsActivity_openIntent(JNIEnv *env, jclass, jstring jUri)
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
            calligrasheets_android::deliverIntent(uri);
        },
        Qt::QueuedConnection);
}
#endif
