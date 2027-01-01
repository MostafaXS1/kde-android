#include "kalzium_android_bridge.h"

#include <QApplication>
#include <QDir>
#include <QFile>
#include <QIcon>
#include <QMainWindow>
#include <QResource>
#include <QString>
#include <QStringList>

#ifdef Q_OS_ANDROID
#include <QJniObject>
#include <jni.h>
#endif

#define PLASMA_ANDROID_JNI_CLASS "com/anything/kalzium/KalziumActivity"
#define PLASMA_ANDROID_NATIVE_HANDLE_BACK_SYMBOL Java_com_anything_kalzium_KalziumActivity_nativeHandleBack
#define PLASMA_ANDROID_PREFER_WRITABLE_FILEDIALOG_DIR 1
#define PLASMA_ANDROID_APP_TITLE "Kalzium"
#include "plasma_android.h"

namespace kalzium_android {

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

} // namespace kalzium_android
