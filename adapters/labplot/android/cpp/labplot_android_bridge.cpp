#include "labplot_android_bridge.h"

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

#define PLASMA_ANDROID_JNI_CLASS "com/anything/labplot/LabPlotActivity"
#define PLASMA_ANDROID_NATIVE_HANDLE_BACK_SYMBOL Java_com_anything_labplot_LabPlotActivity_nativeHandleBack
#define PLASMA_ANDROID_PREFER_WRITABLE_FILEDIALOG_DIR 1
#define PLASMA_ANDROID_APP_TITLE "LabPlot"
#include "plasma_android.h"

namespace labplot_android {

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
    const QString appPng = iconsBase + QStringLiteral("/hicolor/128x128/apps/labplot.png");
    if (QFile::exists(appPng)) {
        QIcon::setFallbackSearchPaths(QStringList() << (iconsBase + QStringLiteral("/hicolor/128x128/apps")) << iconsBase);
        app.setWindowIcon(QIcon(appPng));
    } else {
        const QIcon appIcon = QIcon::fromTheme(QStringLiteral("labplot"));
        if (!appIcon.isNull()) {
            app.setWindowIcon(appIcon);
        }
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

} // namespace labplot_android
