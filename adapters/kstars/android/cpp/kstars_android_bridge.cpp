#include "kstars_android_bridge.h"

#include <QApplication>
#include <QDir>
#include <QFile>
#include <QIcon>
#include <QMainWindow>
#include <QResource>
#include <QStandardPaths>
#include <QString>
#include <QStringList>

#ifdef Q_OS_ANDROID
#include <QJniObject>
#include <QQmlEngine>
#include <jni.h>
#endif

#define PLASMA_ANDROID_JNI_CLASS "com/anything/kstars/KStarsActivity"
#define PLASMA_ANDROID_NATIVE_HANDLE_BACK_SYMBOL Java_com_anything_kstars_KStarsActivity_nativeHandleBack
#define PLASMA_ANDROID_PREFER_WRITABLE_FILEDIALOG_DIR 1
#define PLASMA_ANDROID_APP_TITLE "KStars"
#include "plasma_android.h"

namespace kstars_android {

void setupApplication(QApplication &app)
{
#ifdef Q_OS_ANDROID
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
    const QString qmlDir = home + QStringLiteral("/qml");
    if (QDir(qmlDir).exists()) {
        QQmlEngine::addImportPath(qmlDir);
    }
    const QString importsDir = home + QStringLiteral("/imports");
    if (QDir(importsDir).exists()) {
        QQmlEngine::addImportPath(importsDir);
    }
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

} // namespace kstars_android
