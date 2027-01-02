#pragma once

#ifndef PLASMA_ANDROID_JNI_CLASS
#define PLASMA_ANDROID_JNI_CLASS "com/anything/kdenlive/KdenliveActivity"
#endif
#ifndef PLASMA_ANDROID_NATIVE_HANDLE_BACK_SYMBOL
#define PLASMA_ANDROID_NATIVE_HANDLE_BACK_SYMBOL Java_com_anything_kdenlive_KdenliveActivity_nativeHandleBack
#endif
#ifndef PLASMA_ANDROID_APP_TITLE
#define PLASMA_ANDROID_APP_TITLE "Kdenlive"
#endif

// KDE Plasma 6 (Breeze Dark) styling + lightweight in-app popup window manager for Kdenlive on Android.
//
// On Android, Qt's QAndroidPlatformWindow has no desktop window manager: QDialogs and popups open
// bare and undecorated (often stretched full-screen over the splash/workspace), and without a KDE
// widget style plugin Qt falls back to old-style controls. This header:
//   1. Registers bundled Breeze/Breeze-Dark icon theme search paths.
//   2. Applies the Plasma 6 Breeze Dark QPalette and QSS on top of Qt's Fusion base style.
//   3. Installs PlasmaPopupWM, a lightweight in-app window manager hosting QDialogs/floating tools
//      in draggable, resizable Plasma-styled window frames with titlebar, maximize/restore, close,
//      z-order raising, modal dimming backdrop, and Escape/Back closing.

#include <QAbstractSpinBox>
#include <QAction>
#include <QApplication>
#include <QCheckBox>
#include <QColor>
#include <QComboBox>
#include <QContextMenuEvent>
#include <QDebug>
#include <QDialog>
#include <QDir>
#include <QFileInfo>
#include <QDrag>
#include <QEvent>
#include <QFile>
#include <QFileDialog>
#include <QFont>
#include <QHash>
#include <QHBoxLayout>
#include <QHeaderView>
#include <QIcon>
#include <QIntValidator>
#include <QKeyEvent>
#include <QKeySequence>
#include <QLabel>
#include <QLineEdit>
#include <QList>
#include <QMainWindow>
#include <QMenuBar>
#include <QCoreApplication>
#include <QGuiApplication>
#include <QMetaObject>
#include <QMouseEvent>
#include <QPainter>
#include <QPainterPath>
#include <QPalette>
#include <QPen>
#include <QPointer>
#include <QPushButton>
#include <QRect>
#include <QResizeEvent>
#include <QScreen>
#include <QSizeGrip>
#include <QSplashScreen>
#include <QSplitter>
#include <QStandardPaths>
#include <QStyle>
#include <QStyleFactory>
#include <QTimer>
#include <QToolBar>
#include <QToolButton>
#include <QTouchEvent>
#include <QTreeView>
#include <QUrl>
#include <QVBoxLayout>
#include <QWheelEvent>
#include <QWidget>
#include <atomic>
#include <chrono>
#include <climits>
#include <functional>
#ifdef Q_OS_ANDROID
#include <QJniObject>
#include <jni.h>
#if __has_include(<KCompletion>) && __has_include(<KLineEdit>)
#include <KCompletion>
#include <KLineEdit>
#define KDENLIVE_ANDROID_HAS_KLINEEDIT 1
#endif
#endif

namespace kdenlive_android {

inline constexpr int kDefaultLongPressMs = 500;
inline constexpr int kMinLongPressMs = 135;
inline constexpr int kMaxLongPressMs = 4000;

inline QString longPressFilePath()
{
    QString base = QString::fromLocal8Bit(qgetenv("HOME"));
    if (base.isEmpty()) {
        base = QStandardPaths::writableLocation(QStandardPaths::AppDataLocation);
    }
    return base.isEmpty() ? QString() : (base + QStringLiteral("/long_press_ms.txt"));
}

// Shared storage root used as the default location for file dialogs / file pickers across
// all kde-android apps (instead of "/", /data/app/..., or app-private /data/user/0/...).
inline QString androidDefaultStorageDir()
{
    for (const QString &cand : {QStringLiteral("/storage/emulated/0"), QStringLiteral("/sdcard")}) {
        if (QDir(cand).exists()) {
            return cand;
        }
    }
    return QStringLiteral("/storage/emulated/0");
}

inline bool shouldResetFileDialogDir(const QString &dir)
{
    if (dir.isEmpty() || dir == QLatin1String("/")
        || dir == QLatin1String("/sdcard") || dir == QLatin1String("/storage/self/primary")) {
        return true;
    }
    if (dir == QLatin1String("/data") || dir.startsWith(QLatin1String("/data/"))
        || dir == QLatin1String("/system") || dir.startsWith(QLatin1String("/system/"))
        || dir == QLatin1String("/vendor") || dir.startsWith(QLatin1String("/vendor/"))
        || dir == QLatin1String("/apex") || dir.startsWith(QLatin1String("/apex/"))
        || dir == QLatin1String("/product") || dir.startsWith(QLatin1String("/product/"))) {
        return true;
    }
    if (dir.contains(QLatin1String("/Android/data/")) || dir.endsWith(QLatin1String("/Android/data"))
        || dir.contains(QLatin1String("/Android/obb/")) || dir.endsWith(QLatin1String("/Android/obb"))) {
        return true;
    }
    return false;
}

inline QList<QWidget *> findKFileWidgets(QWidget *w)
{
    QList<QWidget *> result;
    if (!w) {
        return result;
    }
    if (w->inherits("KFileWidget")) {
        result.append(w);
    }
    for (QWidget *c : w->findChildren<QWidget *>()) {
        if (c && c->inherits("KFileWidget")) {
            result.append(c);
        }
    }
    return result;
}

inline void resetKFileWidgetDirectory(QWidget *w, const QString &storageRoot)
{
    const QUrl target = QUrl::fromLocalFile(storageRoot);
    for (QWidget *kfw : findKFileWidgets(w)) {
        const bool setDirOk = QMetaObject::invokeMethod(
            kfw, "setDirectory", Qt::DirectConnection, Q_ARG(QUrl, target));
        if (!setDirOk) {
            QMetaObject::invokeMethod(
                kfw, "setStartDir", Qt::DirectConnection, Q_ARG(QUrl, target));
        }
        qInfo() << "PlasmaPopupWM KFileWidget directory ->" << storageRoot
                << "(setDirectory ok=" << setDirOk << ")";
    }
}

inline void enforceMainWindowTopBars(QMainWindow *mw, bool force = false);

inline bool getImmersiveEnabled()
{
#ifdef Q_OS_ANDROID
    return QJniObject::callStaticMethod<jboolean>(
        PLASMA_ANDROID_JNI_CLASS, "isImmersiveEnabled", "()Z");
#else
    return true;
#endif
}

#ifdef Q_OS_ANDROID
inline void notifyPlasmaInsets(bool immersive)
{
    const QJniObject ctx = QNativeInterface::QAndroidApplication::context();
    if (!ctx.isValid()) {
        return;
    }
    QJniObject::callStaticMethod<void>(
        "com/anything/common/PlasmaInsetsHelper", "setImmersive",
        "(Landroid/content/Context;Z)V", ctx.object<jobject>(), jboolean(immersive));
}

inline void installPlasmaInsets()
{
    const QJniObject ctx = QNativeInterface::QAndroidApplication::context();
    if (!ctx.isValid()) {
        return;
    }
    QJniObject::callStaticMethod<void>(
        "com/anything/common/PlasmaInsetsHelper", "install",
        "(Landroid/content/Context;)V", ctx.object<jobject>());
}
#endif

inline void setImmersiveEnabled(bool enabled, QWidget *mainWin = nullptr)
{
#ifdef Q_OS_ANDROID
    QJniObject::callStaticMethod<void>(
        PLASMA_ANDROID_JNI_CLASS, "setImmersiveEnabled", "(Z)V", jboolean(enabled));
    notifyPlasmaInsets(enabled);
#endif
    if (mainWin && mainWin->isWindow()) {
        const Qt::WindowStates st = mainWin->windowState();
        if (enabled) {
            mainWin->setWindowState(st | Qt::WindowFullScreen);
        } else {
            mainWin->setWindowState((st & ~Qt::WindowFullScreen) | Qt::WindowMaximized);
        }
    }
    if (auto *mw = qobject_cast<QMainWindow *>(mainWin)) {
        QPointer<QMainWindow> safeMw(mw);
        QTimer::singleShot(0, mw, [safeMw]() {
            if (safeMw) {
                enforceMainWindowTopBars(safeMw.data(), true);
            }
        });
        QTimer::singleShot(200, mw, [safeMw]() {
            if (safeMw) {
                enforceMainWindowTopBars(safeMw.data(), true);
            }
        });
    }
}

inline int getLongPressMs()
{
#ifdef Q_OS_ANDROID
    const int v = QJniObject::callStaticMethod<jint>(
        PLASMA_ANDROID_JNI_CLASS, "getLongPressMs", "()I");
    return qBound(kMinLongPressMs, v, kMaxLongPressMs);
#else
    QFile f(longPressFilePath());
    if (f.open(QIODevice::ReadOnly | QIODevice::Text)) {
        bool ok = false;
        const int v = QString::fromUtf8(f.readAll()).trimmed().toInt(&ok);
        if (ok) {
            return qBound(kMinLongPressMs, v, kMaxLongPressMs);
        }
    }
    return kDefaultLongPressMs;
#endif
}

inline void setLongPressMs(int ms)
{
    const int clamped = qBound(kMinLongPressMs, ms, kMaxLongPressMs);
#ifdef Q_OS_ANDROID
    QJniObject::callStaticMethod<void>(
        PLASMA_ANDROID_JNI_CLASS, "setLongPressMs", "(I)V", jint(clamped));
#endif
    const QString path = longPressFilePath();
    if (!path.isEmpty()) {
        QFile f(path);
        if (f.open(QIODevice::WriteOnly | QIODevice::Truncate | QIODevice::Text)) {
            f.write(QByteArray::number(clamped));
        }
    }
}

inline void triggerLongPressHaptic()
{
#ifdef Q_OS_ANDROID
    QJniObject::callStaticMethod<void>(
        PLASMA_ANDROID_JNI_CLASS, "performLongPressHaptic", "()V");
#endif
}

inline bool isAllFilesAccessGranted()
{
#ifdef Q_OS_ANDROID
    return QJniObject::callStaticMethod<jboolean>(
        "com/anything/common/StoragePermissionHelper", "isAllFilesAccessGranted", "()Z");
#else
    return true;
#endif
}

inline void openAllFilesAccessSettings()
{
#ifdef Q_OS_ANDROID
    QJniObject::callStaticMethod<void>(
        "com/anything/common/StoragePermissionHelper", "openAllFilesAccessSettings", "()V");
#endif
}

inline void showAndroidSettingsDialog(QMainWindow *mw)
{
    auto *dlg = new QDialog(mw);
    dlg->setAttribute(Qt::WA_DeleteOnClose, true);
    dlg->setWindowTitle(QStringLiteral("Android Settings"));

    auto *root = new QVBoxLayout(dlg);
    root->setContentsMargins(16, 16, 16, 16);
    root->setSpacing(12);

    auto *immersiveBox = new QCheckBox(QStringLiteral("Fullscreen (Immersive Mode)"), dlg);
    immersiveBox->setChecked(getImmersiveEnabled());
    QObject::connect(immersiveBox, &QCheckBox::toggled, dlg, [mw](bool checked) {
        setImmersiveEnabled(checked, mw);
    });
    root->addWidget(immersiveBox);

    auto *storageRow = new QHBoxLayout();
    storageRow->setSpacing(8);
    auto *storageLabel = new QLabel(dlg);
    auto *grantStorageBtn = new QPushButton(QStringLiteral("Grant All Files Access"), dlg);
    auto refreshStorage = [storageLabel, grantStorageBtn]() {
        const bool granted = isAllFilesAccessGranted();
        storageLabel->setText(granted
            ? QStringLiteral("All Files Access: Granted")
            : QStringLiteral("All Files Access: Not granted"));
        grantStorageBtn->setEnabled(!granted);
    };
    refreshStorage();
    QObject::connect(grantStorageBtn, &QPushButton::clicked, dlg, []() {
        openAllFilesAccessSettings();
    });
    QObject::connect(qApp, &QGuiApplication::applicationStateChanged, dlg,
        [refreshStorage](Qt::ApplicationState state) {
            if (state == Qt::ApplicationActive) {
                refreshStorage();
            }
        });
    storageRow->addWidget(storageLabel);
    storageRow->addStretch(1);
    storageRow->addWidget(grantStorageBtn);
    root->addLayout(storageRow);

    auto *row = new QHBoxLayout();
    row->setSpacing(8);
    auto *label = new QLabel(QStringLiteral("Right-click hold delay (ms):"), dlg);
    auto *edit = new QLineEdit(QString::number(getLongPressMs()), dlg);
    edit->setPlaceholderText(QStringLiteral("135-4000"));
    edit->setValidator(new QIntValidator(kMinLongPressMs, kMaxLongPressMs, edit));
    edit->setFixedWidth(100);
    row->addWidget(label);
    row->addWidget(edit);
    row->addStretch(1);
    root->addLayout(row);

    auto *hint = new QLabel(
        QStringLiteral("Press and hold anywhere to trigger a right-click immediately once the delay passes (135–4000 ms)."),
        dlg);
    hint->setWordWrap(true);
    hint->setStyleSheet(QStringLiteral("color: #9ba3aa; font-size: 12px;"));
    root->addWidget(hint);

    QObject::connect(edit, &QLineEdit::textChanged, dlg, [](const QString &text) {
        bool ok = false;
        const int v = text.trimmed().toInt(&ok);
        if (ok && v >= kMinLongPressMs && v <= kMaxLongPressMs) {
            setLongPressMs(v);
        }
    });
    QObject::connect(edit, &QLineEdit::editingFinished, dlg, [edit]() {
        bool ok = false;
        const int parsed = edit->text().trimmed().toInt(&ok);
        const int clamped = qBound(kMinLongPressMs, ok ? parsed : getLongPressMs(), kMaxLongPressMs);
        setLongPressMs(clamped);
        edit->setText(QString::number(clamped));
    });

    auto *btnRow = new QHBoxLayout();
    btnRow->addStretch(1);
    auto *closeBtn = new QPushButton(QStringLiteral("OK"), dlg);
    closeBtn->setDefault(true);
    QObject::connect(closeBtn, &QPushButton::clicked, dlg, [dlg, edit]() {
        bool ok = false;
        const int parsed = edit->text().trimmed().toInt(&ok);
        const int clamped = qBound(kMinLongPressMs, ok ? parsed : getLongPressMs(), kMaxLongPressMs);
        setLongPressMs(clamped);
        dlg->accept();
    });
    btnRow->addWidget(closeBtn);
    root->addLayout(btnRow);

    dlg->resize(480, 270);
    dlg->open();
}

inline void reapplyImmersiveModeDelayed()
{
#ifdef Q_OS_ANDROID
    QJniObject::callStaticMethod<void>(
        PLASMA_ANDROID_JNI_CLASS, "reapplyImmersiveMode", "()V");
#endif
}

// Disable floating KCompletionBox / QCompleter popups on Android: spawning a top-level QWindow
// during QAndroidInputContext::runOnQtThread() hits Qt6's eglSurface() deadlock protector -> SIGABRT.
// Normalize missing/awkward Android hardware & virtual keyboard events for desktop shortcuts.
inline bool isTextInputObject(QObject *obj)
{
    if (!obj) {
        return false;
    }
    if (qobject_cast<QLineEdit *>(obj) || qobject_cast<QAbstractSpinBox *>(obj)) {
        return true;
    }
    if (auto *cb = qobject_cast<QComboBox *>(obj)) {
        return cb->isEditable();
    }
    const char *cn = obj->metaObject()->className();
    if (cn) {
        const QByteArray name(cn);
        if (name.contains("TextEdit") || name.contains("TextInput")
            || name.contains("TextField") || name.contains("TextArea")
            || name.contains("LineEdit") || name.contains("SpinBox")
            || name.contains("KTextEdit")
            || name.contains("KTextEditor::View")) {
            return true;
        }
    }
    // KTextEditor::ViewPrivate and other custom text widgets accept input methods
    // without inheriting QTextEdit/QLineEdit; don't remap Backspace->Delete there.
    if (auto *widget = qobject_cast<QWidget *>(obj)) {
        if (widget->testAttribute(Qt::WA_InputMethodEnabled)) {
            return true;
        }
    }
    return false;
}

inline void disableCompletionPopups(QWidget *root)
{
    if (!root) {
        return;
    }
    auto disableOne = [](QWidget *w) {
        if (!w) {
            return;
        }
#ifdef KDENLIVE_ANDROID_HAS_KLINEEDIT
        if (auto *kle = qobject_cast<KLineEdit *>(w)) {
            if (kle->completionMode() != KCompletion::CompletionNone) {
                kle->setCompletionMode(KCompletion::CompletionNone);
            }
        }
#endif
        if (auto *le = qobject_cast<QLineEdit *>(w)) {
            if (le->completer()) {
                le->setCompleter(nullptr);
            }
        } else if (auto *cb = qobject_cast<QComboBox *>(w)) {
            if (cb->completer()) {
                cb->setCompleter(nullptr);
            }
        }
    };
    disableOne(root);
    for (QLineEdit *le : root->findChildren<QLineEdit *>()) {
        disableOne(le);
    }
    for (QComboBox *cb : root->findChildren<QComboBox *>()) {
        disableOne(cb);
    }
}

inline void attachAndroidToolbarButton(QMainWindow *mw, int attempt = 0)
{
    if (!mw || mw->property("_plasma_android_btn_added").toBool()) {
        return;
    }
    QToolBar *extraTb = nullptr;
    QToolBar *mainTb = nullptr;
    QToolBar *topMostTb = nullptr;
    int topMostY = INT_MAX;
    QStringList diag;
    for (QToolBar *tb : mw->findChildren<QToolBar *>()) {
        if (!tb) {
            continue;
        }
        const QString name = tb->objectName();
        diag << QStringLiteral("%1(vis=%2,hid=%3,act=%4,ori=%5)")
                    .arg(name.isEmpty() ? QStringLiteral("<anon>") : name)
                    .arg(tb->isVisible() ? 1 : 0)
                    .arg(tb->isHidden() ? 1 : 0)
                    .arg(tb->actions().size())
                    .arg(int(tb->orientation()));
        if (tb->orientation() != Qt::Horizontal) {
            continue;
        }
        if (name == QLatin1String("extraToolBar")) {
            extraTb = tb;
        } else if (name == QLatin1String("mainToolBar")) {
            mainTb = tb;
        }
        if (tb->actions().isEmpty()) {
            continue;
        }
        if (tb->parentWidget() == mw) {
            const int y = tb->mapTo(mw, QPoint(0, 0)).y();
            if (y < topMostY) {
                topMostY = y;
                topMostTb = tb;
            }
        }
    }
    QToolBar *preferred = extraTb ? extraTb : mainTb;
    QToolBar *target = nullptr;
    if (preferred && !preferred->actions().isEmpty()) {
        target = preferred;
    } else if (topMostTb) {
        target = topMostTb;
    } else if (preferred) {
        target = preferred;
    }
    if (!target) {
        if (attempt < 6) {
            if (attempt == 0) {
                qWarning() << "PlasmaPopupWM no eligible toolbar yet; toolbars=" << diag;
            }
            QPointer<QMainWindow> safeMw(mw);
            QTimer::singleShot(attempt == 0 ? 400 : 1000, mw, [safeMw, attempt]() {
                attachAndroidToolbarButton(safeMw.data(), attempt + 1);
            });
        } else {
            qWarning() << "PlasmaPopupWM failed to locate toolbar after retries; toolbars=" << diag;
        }
        return;
    }
    if (!target->isVisible() || target->isHidden()) {
        target->show();
        target->setVisible(true);
    }
    mw->setProperty("_plasma_android_btn_added", true);
    target->addSeparator();
    auto *btn = new QToolButton(target);
    btn->setText(QStringLiteral("Android"));
    btn->setIcon(QIcon::fromTheme(QStringLiteral("preferences-system")));
    btn->setToolButtonStyle(Qt::ToolButtonTextBesideIcon);
    btn->setToolTip(QStringLiteral("Android Settings (Immersive Mode, Right-Click Hold Delay & All Files Access)"));
    btn->setFocusPolicy(Qt::NoFocus);
    QPointer<QMainWindow> safeMw(mw);
    QObject::connect(btn, &QToolButton::clicked, mw, [safeMw]() {
        if (safeMw) {
            showAndroidSettingsDialog(safeMw.data());
        }
    });
    target->addWidget(btn);
    qInfo() << "PlasmaPopupWM attached Android settings button to toolbar" << target->objectName()
            << "menuBarVisible=" << (mw->menuBar() && mw->menuBar()->isVisible())
            << "toolbars=" << diag;
}

// Force a real in-window QMenuBar plus primary toolbar on Android, where Qt 6.11 defaults to
// a native platform menu bar that is unreachable with the app's NoActionBar theme.
// Guarded once per QMainWindow so later user toggles (e.g. Ctrl+M) still work.
inline void enforceMainWindowTopBars(QMainWindow *mw, bool force)
{
    if (!mw || !mw->isWindow() || (!force && mw->property("_plasma_topbar_enforced").toBool())) {
        return;
    }
    mw->setProperty("_plasma_topbar_enforced", true);
    if (QMenuBar *mb = mw->menuBar()) {
        mb->setNativeMenuBar(false);
        mb->setVisible(true);
        mb->show();
    }
    QToolBar *preferred = nullptr;
    QToolBar *fallback = nullptr;
    for (QToolBar *tb : mw->findChildren<QToolBar *>()) {
        if (!tb || tb->orientation() != Qt::Horizontal) {
            continue;
        }
        const QString name = tb->objectName();
        if (!preferred && !tb->actions().isEmpty()) {
            if (name == QLatin1String("mainToolBar") || name == QLatin1String("extraToolBar")) {
                preferred = tb;
            }
        }
        if (!fallback && !tb->actions().isEmpty()) {
            fallback = tb;
        }
    }
    if (!preferred) {
        for (QToolBar *tb : mw->findChildren<QToolBar *>()) {
            if (!tb || tb->orientation() != Qt::Horizontal) {
                continue;
            }
            const QString name = tb->objectName();
            if (name == QLatin1String("mainToolBar") || name == QLatin1String("extraToolBar")) {
                preferred = tb;
                break;
            }
        }
    }
    QToolBar *target = preferred ? preferred : fallback;
    if (target) {
        if (force || !target->isVisible() || target->isHidden()) {
            target->show();
            target->setVisible(true);
        }
    }
    qInfo() << "PlasmaPopupWM topbar enforce: menuBarVisible="
            << (mw->menuBar() && mw->menuBar()->isVisible())
            << "menuBarNative=" << (mw->menuBar() && mw->menuBar()->isNativeMenuBar())
            << "menuBarActions=" << (mw->menuBar() ? mw->menuBar()->actions().size() : -1)
            << "toolbar=" << (target ? target->objectName() : QStringLiteral("<none>"))
            << "toolbarVisible=" << (target && target->isVisible())
            << "toolbarActions=" << (target ? target->actions().size() : -1);
}

inline void setupIconThemePaths()
{
    QStringList paths = QIcon::themeSearchPaths();
    const QString home = QString::fromLocal8Bit(qgetenv("HOME"));
    const QString xdgData = QString::fromLocal8Bit(qgetenv("XDG_DATA_HOME"));
    const QStringList extras = {
        home + QStringLiteral("/icons"),
        home + QStringLiteral("/calligra/icons"),
        xdgData + QStringLiteral("/icons"),
        QStandardPaths::writableLocation(QStandardPaths::AppDataLocation) + QStringLiteral("/icons"),
    };
    for (const QString &p : extras) {
        if (!p.isEmpty() && QDir(p).exists() && !paths.contains(p)) {
            paths.prepend(p);
        }
    }
    QIcon::setThemeSearchPaths(paths);

    bool hasDark = false;
    bool hasBreeze = false;
    for (const QString &p : paths) {
        QDir d(p);
        if (d.exists(QStringLiteral("breeze-dark"))) {
            hasDark = true;
        }
        if (d.exists(QStringLiteral("breeze"))) {
            hasBreeze = true;
        }
    }
    if (hasDark) {
        QIcon::setThemeName(QStringLiteral("breeze-dark"));
        QIcon::setFallbackThemeName(hasBreeze ? QStringLiteral("breeze") : QStringLiteral("breeze-dark"));
    } else if (hasBreeze) {
        QIcon::setThemeName(QStringLiteral("breeze"));
        QIcon::setFallbackThemeName(QStringLiteral("breeze"));
    }
}

// Collect every directory holding Calligra/app-specific PNG/SVG/XPM icons under
// filesDir (share/icons, share/calligra/icons, share/<app>/icons, *pics) into
// QIcon::fallbackSearchPaths(). Android's QStandardPaths::GenericDataLocation points
// at external app storage, so KIconThemes/QIcon theme lookup cannot find these files
// by theme directory; the fallback path lookup (used by QIcon and KIconLoader) does.
inline void setupIconFallbackPaths()
{
    const QString home = QString::fromLocal8Bit(qgetenv("HOME"));
    if (home.isEmpty()) {
        return;
    }
    QStringList paths = QIcon::fallbackSearchPaths();
    auto addIconDir = [&paths](const QString &dirPath) {
        QDir d(dirPath);
        if (!d.exists()) {
            return;
        }
        const QStringList files = d.entryList(
            QStringList() << QStringLiteral("*.png") << QStringLiteral("*.svg")
                          << QStringLiteral("*.svgz") << QStringLiteral("*.xpm"),
            QDir::Files);
        if (!files.isEmpty() && !paths.contains(dirPath)) {
            paths.append(dirPath);
        }
    };
    std::function<void(const QString &, int)> addTree = [&](const QString &dirPath, int depth) {
        QDir d(dirPath);
        if (!d.exists()) {
            return;
        }
        addIconDir(dirPath);
        if (depth <= 0) {
            return;
        }
        const QFileInfoList subs = d.entryInfoList(QDir::Dirs | QDir::NoDotAndDotDot);
        for (const QFileInfo &fi : subs) {
            addTree(fi.absoluteFilePath(), depth - 1);
        }
    };
    std::function<void(const QString &, int)> findIconRoots = [&](const QString &dirPath, int depth) {
        QDir d(dirPath);
        if (!d.exists()) {
            return;
        }
        const QFileInfoList subs = d.entryInfoList(QDir::Dirs | QDir::NoDotAndDotDot);
        for (const QFileInfo &fi : subs) {
            const QString name = fi.fileName();
            if (name == QStringLiteral("icons") || name == QStringLiteral("pics")) {
                addTree(fi.absoluteFilePath(), 5);
            } else if (depth > 0) {
                findIconRoots(fi.absoluteFilePath(), depth - 1);
            }
        }
    };
    findIconRoots(home, 3);
    QIcon::setFallbackSearchPaths(paths);
}

inline void applyPlasmaBreezeDark(QApplication &app)
{
    // Qt 6.11 Android defaults QMenuBar to a native platform menu bar (Options menu), which is
    // unreachable with the apps' NoActionBar activity theme; keep menu bars in-window.
    QCoreApplication::setAttribute(Qt::AA_DontUseNativeMenuBar, true);
    app.addLibraryPath(app.applicationDirPath());
    const QStringList styleKeys = QStyleFactory::keys();
    qInfo() << "Available Qt styles:" << styleKeys << "libPaths=" << app.libraryPaths();

    bool usingBreeze = false;
    if (QStyle *breeze = QStyleFactory::create(QStringLiteral("Breeze"))) {
        app.setStyle(breeze);
        usingBreeze = true;
    } else if (QStyle *breezeLower = QStyleFactory::create(QStringLiteral("breeze"))) {
        app.setStyle(breezeLower);
        usingBreeze = true;
    } else if (QStyle *fusion = QStyleFactory::create(QStringLiteral("Fusion"))) {
        app.setStyle(fusion);
    }
    qInfo() << (usingBreeze ? "Using native KDE Breeze 6 QStyle (1:1 desktop menu spacing)"
                            : "Breeze 6 QStyle unavailable; using Fusion + breezemetrics.h QSS fallback")
            << "active=" << (app.style() ? app.style()->objectName() : QStringLiteral("<null>"));

    // Authentic KDE Plasma 6 Breeze Dark palette
    QPalette pal;
    const QColor windowBg(0x20, 0x23, 0x26);
    const QColor baseBg(0x14, 0x16, 0x18);
    const QColor altBaseBg(0x1d, 0x1f, 0x22);
    const QColor buttonBg(0x2a, 0x2e, 0x32);
    const QColor tooltipBg(0x29, 0x2c, 0x30);
    const QColor textFg(0xef, 0xf0, 0xf1);
    const QColor mutedFg(0x73, 0x78, 0x7d);
    const QColor placeholderFg(0x7f, 0x8c, 0x8d);
    const QColor accent(0x3d, 0xae, 0xe9);
    const QColor highlight(0x1d, 0x99, 0xf3);
    const QColor mid(0x6b, 0x74, 0x7e);
    const QColor light(0x83, 0x8d, 0x98);
    const QColor dark(0x11, 0x13, 0x15);

    pal.setColor(QPalette::Window, windowBg);
    pal.setColor(QPalette::WindowText, textFg);
    pal.setColor(QPalette::Base, baseBg);
    pal.setColor(QPalette::AlternateBase, altBaseBg);
    pal.setColor(QPalette::ToolTipBase, tooltipBg);
    pal.setColor(QPalette::ToolTipText, textFg);
    pal.setColor(QPalette::Text, textFg);
    pal.setColor(QPalette::PlaceholderText, placeholderFg);
    pal.setColor(QPalette::Button, buttonBg);
    pal.setColor(QPalette::ButtonText, textFg);
    pal.setColor(QPalette::BrightText, Qt::white);
    pal.setColor(QPalette::Link, accent);
    pal.setColor(QPalette::LinkVisited, QColor(0x9b, 0x59, 0xb6));
    pal.setColor(QPalette::Highlight, highlight);
    pal.setColor(QPalette::HighlightedText, Qt::white);
    pal.setColor(QPalette::Light, light);
    pal.setColor(QPalette::Midlight, QColor(0x44, 0x4a, 0x52));
    pal.setColor(QPalette::Mid, mid);
    pal.setColor(QPalette::Dark, dark);
    pal.setColor(QPalette::Shadow, QColor(0x0c, 0x0e, 0x10));

    pal.setColor(QPalette::Disabled, QPalette::WindowText, mutedFg);
    pal.setColor(QPalette::Disabled, QPalette::Text, mutedFg);
    pal.setColor(QPalette::Disabled, QPalette::ButtonText, mutedFg);
    pal.setColor(QPalette::Disabled, QPalette::Highlight, mid);
    pal.setColor(QPalette::Disabled, QPalette::HighlightedText, mutedFg);

    app.setPalette(pal);

    // Ensure readable Plasma sizing on high-DPI Android displays
    QFont font = app.font();
    if (font.pointSizeF() > 0.0 && font.pointSizeF() < 10.0) {
        font.setPointSizeF(10.0);
        app.setFont(font);
    }

    // Always apply PlasmaPopupWM decoration QSS so in-app dialogs keep KWin/Breeze 6 chrome.
    // When native Breeze 6 QStyle is loaded, skip all widget QSS so QMenu/QMenuBar/QPushButton
    // render with literal 1:1 desktop KDE Breeze 6 metrics.
    static const char *kPlasmaFusionFallbackQss = R"QSS(
QWidget {
    color: #eff0f1;
    selection-background-color: #1d99f3;
    selection-color: #ffffff;
}
QMainWindow, QDialog {
    background-color: #202326;
}
QDialog {
    border: 1px solid #3f444a;
}
QLabel {
    background: transparent;
}
QPushButton {
    background-color: #2e3338;
    color: #eff0f1;
    border: 1px solid #484d52;
    border-radius: 5px;
    padding: 5px 12px;
    min-height: 20px;
}
QPushButton:hover {
    background-color: #363c42;
    border-color: #3daee9;
}
QPushButton:pressed {
    background-color: #1e5f87;
    border-color: #3daee9;
}
QPushButton:default {
    background-color: #1d7db8;
    border-color: #3daee9;
    color: #ffffff;
}
QPushButton:default:hover {
    background-color: #2392d6;
}
QPushButton:disabled {
    background-color: #232629;
    color: #73787d;
    border-color: #34383d;
}
QToolButton {
    background-color: transparent;
    color: #eff0f1;
    border: 1px solid transparent;
    border-radius: 4px;
    padding: 3px 5px;
}
QToolButton:hover {
    background-color: rgba(61, 174, 233, 45);
    border-color: rgba(61, 174, 233, 140);
}
QToolButton:pressed, QToolButton:checked {
    background-color: rgba(61, 174, 233, 85);
    border-color: #3daee9;
}
QLineEdit, QTextEdit, QPlainTextEdit, QAbstractSpinBox, QComboBox {
    background-color: #141618;
    color: #eff0f1;
    border: 1px solid #41464b;
    border-radius: 4px;
    padding: 4px 7px;
}
QLineEdit:focus, QTextEdit:focus, QPlainTextEdit:focus, QAbstractSpinBox:focus, QComboBox:focus {
    border-color: #3daee9;
}
QComboBox::drop-down {
    border: none;
    width: 22px;
}
QComboBox QAbstractItemView {
    background-color: #232629;
    border: 1px solid #3c4045;
    border-radius: 5px;
    selection-background-color: #1d99f3;
    padding: 4px;
}
QCheckBox, QRadioButton {
    spacing: 6px;
    padding: 2px 2px;
}
QCheckBox::indicator, QRadioButton::indicator {
    width: 18px;
    height: 18px;
}
QGroupBox {
    border: 1px solid #3c4045;
    border-radius: 5px;
    margin-top: 12px;
    padding: 10px 8px 8px 8px;
    background-color: #232629;
}
QGroupBox::title {
    subcontrol-origin: margin;
    subcontrol-position: top left;
    left: 10px;
    padding: 0 5px;
    color: #bdc3c7;
    font-weight: 600;
}
QTabWidget::pane {
    border: 1px solid #3c4045;
    border-radius: 5px;
    background-color: #202326;
    top: -1px;
}
QTabBar::tab {
    background-color: #26292d;
    color: #bdc3c7;
    border: none;
    border-bottom: 2px solid transparent;
    padding: 5px 10px;
    margin-right: 1px;
}
QTabBar::tab:hover {
    color: #eff0f1;
    background-color: #2d3136;
}
QTabBar::tab:selected {
    color: #eff0f1;
    background-color: #202326;
    border-bottom: 2px solid #3daee9;
}
QScrollBar:vertical {
    background: transparent;
    width: 10px;
    margin: 2px;
}
QScrollBar::handle:vertical {
    background: rgba(189, 195, 199, 85);
    border-radius: 4px;
    min-height: 28px;
}
QScrollBar::handle:vertical:hover {
    background: #3daee9;
}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical,
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {
    background: none;
    height: 0px;
}
QScrollBar:horizontal {
    background: transparent;
    height: 10px;
    margin: 2px;
}
QScrollBar::handle:horizontal {
    background: rgba(189, 195, 199, 85);
    border-radius: 4px;
    min-width: 28px;
}
QScrollBar::handle:horizontal:hover {
    background: #3daee9;
}
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal,
QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal {
    background: none;
    width: 0px;
}
QProgressBar {
    background-color: #141618;
    border: 1px solid #3c4045;
    border-radius: 5px;
    text-align: center;
    min-height: 16px;
}
QProgressBar::chunk {
    background-color: #3daee9;
    border-radius: 4px;
}
QSlider::groove:horizontal {
    height: 4px;
    background: #3c4045;
    border-radius: 2px;
}
QSlider::sub-page:horizontal {
    background: #3daee9;
    border-radius: 2px;
}
QSlider::handle:horizontal {
    width: 16px;
    height: 16px;
    margin: -6px 0;
    border-radius: 8px;
    background: #eff0f1;
    border: 2px solid #3daee9;
}
/* Exact KDE/breeze/kstyle/breezemetrics.h menu metrics:
 * Frame_FrameRadius=5, Menu_FrameWidth=0, MenuItem_MarginWidth=4,
 * MenuItem_HighlightGap=4, MenuItem_ExtraLeftMargin=4, MenuItem_MarginHeight=4,
 * MenuItem_ItemSpacing=2, MenuItem_AcceleratorSpace=16, MenuItem_TextLeftMargin=8,
 * MenuBarItem_MarginWidth=10, MenuBarItem_MarginHeight=6
 */
QMenuBar {
    background-color: #1b1e20;
    color: #eff0f1;
    border-bottom: 1px solid #31363b;
}
QMenuBar::item {
    padding: 6px 10px;
    border-radius: 4px;
}
QMenuBar::item:selected {
    background-color: rgba(61, 174, 233, 60);
}
QMenu {
    background-color: #232629;
    border: 1px solid #3c4045;
    border-radius: 5px;
    padding: 4px;
}
QMenu::item {
    padding: 4px 16px 4px 8px;
    margin: 0px;
    border-radius: 4px;
}
QMenu::item:selected {
    background-color: #1d99f3;
    color: #ffffff;
}
QMenu::separator {
    height: 1px;
    background: #3c4045;
    margin: 4px 6px;
}
QHeaderView::section {
    background-color: #262a2e;
    color: #bdc3c7;
    border: none;
    border-right: 1px solid #363a3f;
    border-bottom: 1px solid #363a3f;
    padding: 5px 8px;
}
QTreeView, QListView, QTableView {
    background-color: #141618;
    alternate-background-color: #191c1f;
    border: 1px solid #383c41;
    border-radius: 5px;
}
QTreeView::item:selected, QListView::item:selected, QTableView::item:selected {
    background-color: #1d99f3;
    color: #ffffff;
}
QStatusBar {
    background-color: #1b1e20;
    color: #bdc3c7;
    border-top: 1px solid #31363b;
}
QToolTip {
    background-color: #292c30;
    color: #eff0f1;
    border: 1px solid #4d5258;
    border-radius: 5px;
    padding: 4px 7px;
}
QSplitter::handle {
    background-color: #31363b;
}
QSplitter::handle:hover {
    background-color: #3daee9;
}
)QSS";

    static const char *kPlasmaDecorationQss = R"QSS(
/* Breeze/KWin 6 styled in-app floating window chrome for Android dialogs/popups */
#plasmaPopupOverlay {
    background-color: rgba(12, 14, 18, 155);
}
#plasmaPopupFrame {
    background-color: #202326;
    border: 1px solid #3daee9;
    border-radius: 6px;
}
#plasmaPopupFrame[active="false"] {
    border: 1px solid #3c4045;
}
#plasmaTitleBar {
    background-color: #292d32;
    border-top-left-radius: 5px;
    border-top-right-radius: 5px;
    border-bottom: 1px solid #3c4045;
}
#plasmaTitleBar[active="false"] {
    background-color: #202326;
    border-bottom: 1px solid #2e3236;
}
#plasmaTitleLabel {
    color: #eff0f1;
    font-weight: 600;
    font-size: 13px;
    background: transparent;
}
#plasmaTitleLabel[active="false"] {
    color: #7f8c8d;
}
#plasmaWinBtn, #plasmaCloseBtn {
    background-color: transparent;
    border: none;
    padding: 0px;
}
#plasmaResizeGrip {
    background-color: transparent;
}
)QSS";

    QString qss = app.styleSheet();
    if (!usingBreeze) {
        qss += QString::fromUtf8(kPlasmaFusionFallbackQss);
    }
    qss += QString::fromUtf8(kPlasmaDecorationQss);
    app.setStyleSheet(qss);
}

class PlasmaWinButton : public QPushButton
{
public:
    enum class Kind { Maximize, Restore, Close };

    PlasmaWinButton(Kind kind, QWidget *parent = nullptr)
        : QPushButton(parent)
        , m_kind(kind)
    {
        setFocusPolicy(Qt::NoFocus);
        setAttribute(Qt::WA_Hover, true);
        setFixedSize(26, 26);
        setFlat(true);
    }

    void setKind(Kind kind)
    {
        if (m_kind != kind) {
            m_kind = kind;
            update();
        }
    }

    void setActiveFrame(bool active)
    {
        if (m_activeFrame != active) {
            m_activeFrame = active;
            update();
        }
    }

protected:
    void paintEvent(QPaintEvent *) override
    {
        QPainter p(this);
        p.setRenderHint(QPainter::Antialiasing, true);

        const bool hovered = underMouse();
        const bool down = isDown();
        const QRectF bounds = QRectF(rect()).adjusted(1.5, 1.5, -1.5, -1.5);

        if (m_kind == Kind::Close) {
            if (down) {
                p.setPen(Qt::NoPen);
                p.setBrush(QColor(0xb0, 0x30, 0x3d));
                p.drawEllipse(bounds);
            } else if (hovered) {
                p.setPen(Qt::NoPen);
                p.setBrush(QColor(0xda, 0x44, 0x53));
                p.drawEllipse(bounds);
            }
        } else if (down) {
            p.setPen(Qt::NoPen);
            p.setBrush(QColor(255, 255, 255, 52));
            p.drawEllipse(bounds);
        } else if (hovered) {
            p.setPen(Qt::NoPen);
            p.setBrush(QColor(255, 255, 255, 30));
            p.drawEllipse(bounds);
        }

        const QColor fg = (hovered || down)
            ? QColor(Qt::white)
            : (m_activeFrame ? QColor(0xcf, 0xd4, 0xd8) : QColor(0x7f, 0x8c, 0x8d));
        QPen pen(fg, 1.35, Qt::SolidLine, Qt::RoundCap, Qt::RoundJoin);
        p.setPen(pen);
        p.setBrush(Qt::NoBrush);

        const QPointF c = QRectF(rect()).center();
        if (m_kind == Kind::Close) {
            const qreal r = 4.2;
            p.drawLine(QPointF(c.x() - r, c.y() - r), QPointF(c.x() + r, c.y() + r));
            p.drawLine(QPointF(c.x() + r, c.y() - r), QPointF(c.x() - r, c.y() + r));
        } else if (m_kind == Kind::Maximize) {
            p.drawRoundedRect(QRectF(c.x() - 4.5, c.y() - 4.5, 9.0, 9.0), 1.0, 1.0);
        } else {
            // Overlapping restore squares matching Breeze/KWin 6
            p.drawRoundedRect(QRectF(c.x() - 2.3, c.y() - 4.8, 7.2, 7.2), 1.0, 1.0);
            p.setBrush(m_activeFrame ? QColor(0x29, 0x2d, 0x32) : QColor(0x20, 0x23, 0x26));
            p.drawRoundedRect(QRectF(c.x() - 4.9, c.y() - 2.2, 7.2, 7.2), 1.0, 1.0);
        }
    }

private:
    Kind m_kind;
    bool m_activeFrame = true;
};

class PlasmaWindowFrame;

class PlasmaPopupOverlay : public QWidget
{
public:
    explicit PlasmaPopupOverlay(QWidget *host)
        : QWidget(host)
    {
        setObjectName(QStringLiteral("plasmaPopupOverlay"));
        setAttribute(Qt::WA_StyledBackground, true);
        setAttribute(Qt::WA_NoMousePropagation, true);
        setAutoFillBackground(false);
        setGeometry(host->rect());
        hide();
    }

    void syncGeometry()
    {
        if (QWidget *p = parentWidget()) {
            const QRect r = p->rect();
            if (r.width() > 0 && r.height() > 0 && geometry() != r) {
                setGeometry(r);
            }
        }
    }

    void updateVisibility();
    void bringToFront(PlasmaWindowFrame *frame);
    void syncFrameStates();
    PlasmaWindowFrame *topFrame() const;

    QList<QPointer<PlasmaWindowFrame>> frames;

protected:
    void mousePressEvent(QMouseEvent *event) override
    {
        // Consume clicks on the dimmed backdrop so modal popups don't click through to the canvas.
        event->accept();
    }

    void mouseReleaseEvent(QMouseEvent *event) override
    {
        event->accept();
    }

    void mouseDoubleClickEvent(QMouseEvent *event) override
    {
        event->accept();
    }

    void wheelEvent(QWheelEvent *event) override
    {
        event->accept();
    }
};

class PlasmaTitleBar : public QWidget
{
public:
    PlasmaTitleBar(QWidget *frame, QLabel *titleLabel)
        : QWidget(frame)
        , m_frame(frame)
        , m_titleLabel(titleLabel)
    {
        setObjectName(QStringLiteral("plasmaTitleBar"));
        setAttribute(Qt::WA_StyledBackground, true);
        setProperty("active", true);
        setFixedHeight(34);
    }

    void setMaximized(bool max) { m_maximized = max; }
    bool isMaximized() const { return m_maximized; }

    QLabel *titleLabel() const { return m_titleLabel; }

protected:
    void mousePressEvent(QMouseEvent *event) override
    {
        if (event->button() == Qt::LeftButton && m_frame) {
            if (QWidget *overlay = m_frame->parentWidget()) {
                m_frame->raise();
                overlay->update();
            }
            m_dragging = true;
            m_snapMaxPending = false;
            m_pressGlobal = event->globalPosition().toPoint();
            m_dragOffset = m_pressGlobal - m_frame->pos();
            event->accept();
            return;
        }
        QWidget::mousePressEvent(event);
    }

    void mouseMoveEvent(QMouseEvent *event) override
    {
        if (m_dragging && m_frame && m_frame->parentWidget()) {
            const QPoint gp = event->globalPosition().toPoint();
            if (m_maximized) {
                // Dragging downward from a maximized titlebar restores the window under the pointer.
                if (gp.y() - m_pressGlobal.y() > 14) {
                    const qreal fracX = qBound(0.15, qreal(event->position().x()) / qMax(1, width()), 0.85);
                    if (auto *maxBtn = m_frame->findChild<QPushButton *>(QStringLiteral("plasmaWinBtn"))) {
                        maxBtn->click();
                    }
                    m_dragOffset = QPoint(int(m_frame->width() * fracX), qMin(17, m_frame->height() / 2));
                } else {
                    event->accept();
                    return;
                }
            }
            QWidget *overlay = m_frame->parentWidget();
            const QPoint overlayPt = overlay->mapFromGlobal(gp);
            // KWin 6-style top-edge quick-maximize trigger on release.
            m_snapMaxPending = (overlayPt.y() <= 4);

            QPoint next = gp - m_dragOffset;
            const QRect bounds = overlay->rect();
            const int maxX = qMax(0, bounds.width() - m_frame->width());
            const int maxY = qMax(0, bounds.height() - m_frame->height());
            next.setX(qBound(0, next.x(), maxX));
            next.setY(qBound(0, next.y(), maxY));
            m_frame->move(next);
            event->accept();
            return;
        }
        QWidget::mouseMoveEvent(event);
    }

    void mouseReleaseEvent(QMouseEvent *event) override
    {
        if (m_dragging) {
            const bool snap = m_snapMaxPending && !m_maximized;
            m_dragging = false;
            m_snapMaxPending = false;
            if (snap && m_frame) {
                if (auto *maxBtn = m_frame->findChild<QPushButton *>(QStringLiteral("plasmaWinBtn"))) {
                    maxBtn->click();
                }
            }
            event->accept();
            return;
        }
        QWidget::mouseReleaseEvent(event);
    }

    void mouseDoubleClickEvent(QMouseEvent *event) override
    {
        if (event->button() == Qt::LeftButton && m_frame) {
            if (auto *maxBtn = m_frame->findChild<QPushButton *>(QStringLiteral("plasmaWinBtn"))) {
                maxBtn->click();
            }
            event->accept();
            return;
        }
        QWidget::mouseDoubleClickEvent(event);
    }

private:
    QPointer<QWidget> m_frame;
    QLabel *m_titleLabel = nullptr;
    bool m_dragging = false;
    bool m_maximized = false;
    bool m_snapMaxPending = false;
    QPoint m_pressGlobal;
    QPoint m_dragOffset;
};

class PlasmaResizeHandle : public QWidget
{
public:
    enum Edge { Left = 1, Right = 2, Top = 4, Bottom = 8 };

    PlasmaResizeHandle(QWidget *frame, int edges, bool drawGrip = false)
        : QWidget(frame)
        , m_frame(frame)
        , m_edges(edges)
        , m_drawGrip(drawGrip)
    {
        setAttribute(Qt::WA_NoMousePropagation, true);
        if ((edges == (Left | Top)) || (edges == (Right | Bottom))) {
            setCursor(Qt::SizeFDiagCursor);
        } else if ((edges == (Right | Top)) || (edges == (Left | Bottom))) {
            setCursor(Qt::SizeBDiagCursor);
        } else if (edges & (Left | Right)) {
            setCursor(Qt::SizeHorCursor);
        } else {
            setCursor(Qt::SizeVerCursor);
        }
    }

protected:
    void paintEvent(QPaintEvent *) override
    {
        if (!m_drawGrip) {
            return;
        }
        QPainter p(this);
        p.setRenderHint(QPainter::Antialiasing, true);
        p.setPen(QPen(QColor(0x6b, 0x74, 0x7e, 180), 1.2, Qt::SolidLine, Qt::RoundCap));
        const int w = width();
        const int h = height();
        p.drawLine(w - 11, h - 3, w - 3, h - 11);
        p.drawLine(w - 7, h - 3, w - 3, h - 7);
    }

    void mousePressEvent(QMouseEvent *event) override
    {
        if (event->button() == Qt::LeftButton && m_frame) {
            if (QWidget *overlay = m_frame->parentWidget()) {
                m_frame->raise();
                overlay->update();
            }
            m_resizing = true;
            m_startGlobal = event->globalPosition().toPoint();
            m_startGeom = m_frame->geometry();
            event->accept();
            return;
        }
        QWidget::mousePressEvent(event);
    }

    void mouseMoveEvent(QMouseEvent *event) override
    {
        if (!m_resizing || !m_frame || !m_frame->parentWidget()) {
            QWidget::mouseMoveEvent(event);
            return;
        }
        const QPoint delta = event->globalPosition().toPoint() - m_startGlobal;
        const QRect bounds = m_frame->parentWidget()->rect().adjusted(6, 6, -6, -6);
        const int minW = qMin(360, bounds.width());
        const int minH = qMin(240, bounds.height());
        QRect r = m_startGeom;

        if (m_edges & Left) {
            const int newLeft = qBound(bounds.left(), m_startGeom.left() + delta.x(), m_startGeom.right() - minW + 1);
            r.setLeft(newLeft);
        } else if (m_edges & Right) {
            const int newRight = qBound(m_startGeom.left() + minW - 1, m_startGeom.right() + delta.x(), bounds.right());
            r.setRight(newRight);
        }

        if (m_edges & Top) {
            const int newTop = qBound(bounds.top(), m_startGeom.top() + delta.y(), m_startGeom.bottom() - minH + 1);
            r.setTop(newTop);
        } else if (m_edges & Bottom) {
            const int newBottom = qBound(m_startGeom.top() + minH - 1, m_startGeom.bottom() + delta.y(), bounds.bottom());
            r.setBottom(newBottom);
        }

        if (r != m_frame->geometry()) {
            m_frame->setGeometry(r);
        }
        event->accept();
    }

    void mouseReleaseEvent(QMouseEvent *event) override
    {
        if (m_resizing) {
            m_resizing = false;
            event->accept();
            return;
        }
        QWidget::mouseReleaseEvent(event);
    }

private:
    QPointer<QWidget> m_frame;
    int m_edges = 0;
    bool m_drawGrip = false;
    bool m_resizing = false;
    QPoint m_startGlobal;
    QRect m_startGeom;
};

class PlasmaWindowFrame : public QWidget
{
public:
    PlasmaWindowFrame(PlasmaPopupOverlay *overlay, QWidget *content)
        : QWidget(overlay)
        , m_overlay(overlay)
        , m_content(content)
    {
        setObjectName(QStringLiteral("plasmaPopupFrame"));
        setAttribute(Qt::WA_StyledBackground, true);
        setProperty("active", true);

        // No QGraphicsDropShadowEffect: on Android OpenGL ES over QQuickWidget surfaces it
        // allocates a large offscreen software pixmap and can clip the frame to a tiny rect.

        auto *root = new QVBoxLayout(this);
        root->setContentsMargins(1, 1, 1, 1);
        root->setSpacing(0);
        root->setSizeConstraint(QLayout::SetNoConstraint);

        m_isFileDialog = isFilePickerWidget(content);
        auto *titleLabel = new QLabel(resolvedTitle(content, m_isFileDialog));
        titleLabel->setObjectName(QStringLiteral("plasmaTitleLabel"));
        titleLabel->setProperty("active", true);
        m_titleBar = new PlasmaTitleBar(this, titleLabel);

        auto *barLayout = new QHBoxLayout(m_titleBar);
        barLayout->setContentsMargins(10, 0, 6, 0);
        barLayout->setSpacing(6);

        m_iconLabel = new QLabel(m_titleBar);
        m_iconLabel->setFixedSize(18, 18);
        updateIcon();
        barLayout->addWidget(m_iconLabel);
        barLayout->addWidget(titleLabel, 1);

        m_maxBtn = new PlasmaWinButton(PlasmaWinButton::Kind::Maximize, m_titleBar);
        m_maxBtn->setObjectName(QStringLiteral("plasmaWinBtn"));
        connect(m_maxBtn, &QPushButton::clicked, this, [this]() { toggleMaximize(); });
        barLayout->addWidget(m_maxBtn);

        m_closeBtn = new PlasmaWinButton(PlasmaWinButton::Kind::Close, m_titleBar);
        m_closeBtn->setObjectName(QStringLiteral("plasmaCloseBtn"));
        connect(m_closeBtn, &QPushButton::clicked, this, [this]() { closePopup(); });
        barLayout->addWidget(m_closeBtn);

        root->addWidget(m_titleBar);

        m_body = new QWidget(this);
        auto *bodyLayout = new QVBoxLayout(m_body);
        bodyLayout->setContentsMargins(8, 8, 8, 8);
        bodyLayout->setSpacing(0);
        bodyLayout->setSizeConstraint(QLayout::SetNoConstraint);
        root->addWidget(m_body, 1);

        // 4-edge + 3-corner (avoiding top-right close button) Breeze/KWin 6 resize handles.
        // Side/bottom strips sit strictly in the 8px frame margin so child widgets are never covered.
        m_resizeLeft = new PlasmaResizeHandle(this, PlasmaResizeHandle::Left);
        m_resizeRight = new PlasmaResizeHandle(this, PlasmaResizeHandle::Right);
        m_resizeTop = new PlasmaResizeHandle(this, PlasmaResizeHandle::Top);
        m_resizeBottom = new PlasmaResizeHandle(this, PlasmaResizeHandle::Bottom);
        m_resizeTL = new PlasmaResizeHandle(this, PlasmaResizeHandle::Top | PlasmaResizeHandle::Left);
        m_resizeBL = new PlasmaResizeHandle(this, PlasmaResizeHandle::Bottom | PlasmaResizeHandle::Left);
        m_resizeBR = new PlasmaResizeHandle(this, PlasmaResizeHandle::Bottom | PlasmaResizeHandle::Right, true);
        m_resizeBR->setObjectName(QStringLiteral("plasmaResizeGrip"));

        // Remember original owner/flags/modality so dismissing restores reusable dialogs cleanly
        // and never double-frees stack-allocated dialogs.
        m_origParent = content->parentWidget();
        m_origFlags = content->windowFlags();
        m_origModality = content->windowModality();
        m_origShowModal = content->testAttribute(Qt::WA_ShowModal);

        // Embed the dialog inside the frame body. Clear Qt modality flags on the embedded child
        // so Qt's activeModalWidget() check never blocks sibling titlebar buttons/drag/resize;
        // PlasmaPopupOverlay blocks all clicks outside the active frame (and disables lower frames).
        content->setProperty("_plasma_wm_wrapping", true);
        content->setAttribute(Qt::WA_ShowModal, false);
        content->setWindowModality(Qt::NonModal);
        content->setParent(m_body, Qt::Widget);
        bodyLayout->addWidget(content);
        content->show();
        content->setProperty("_plasma_wm_wrapping", false);

        if (auto *dlg = qobject_cast<QDialog *>(content)) {
            connect(dlg, &QDialog::finished, this, [this](int) {
                QTimer::singleShot(0, this, [this]() { dismissFrame(); });
            });
        }
        connect(content, &QObject::destroyed, this, [this]() { dismissFrame(); });

        placeInitial(overlay->frames.size());
        show();
        overlay->bringToFront(this);
        bodyLayout->activate();
        root->activate();
        positionGrip();

        // Post-layout safety pass: ensures KFileWidget / complex dialogs settle into full geometry
        // with an activated titlebar and body after QEvent::Show returns.
        QTimer::singleShot(0, this, [this]() {
            if (m_dismissed || !m_overlay) {
                return;
            }
            clampToOverlay();
            if (m_isFileDialog || (m_content && m_content->inherits("RenderWidget"))) {
                const QRect b = m_overlay->rect().adjusted(12, 12, -12, -12);
                const int w = qBound(qMin(360, b.width()), int(b.width() * 0.88), qMax(360, int(b.width() * 0.92)));
                const int h = qBound(qMin(240, b.height()), int(b.height() * 0.86), qMax(240, int(b.height() * 0.90)));
                setGeometry(b.left() + (b.width() - w) / 2, b.top() + (b.height() - h) / 2, w, h);
            }
            if (m_isFileDialog && m_content) {
                for (QSplitter *sp : m_content->findChildren<QSplitter *>()) {
                    if (sp->orientation() == Qt::Horizontal && sp->count() >= 2) {
                        const QList<int> cur = sp->sizes();
                        const int total = cur.value(0) + cur.value(1);
                        if (total > 320 && cur.value(0) < 160) {
                            sp->setSizes({175, total - 175});
                        }
                    }
                }
                for (QTreeView *tv : m_content->findChildren<QTreeView *>()) {
                    if (tv->header() && tv->header()->count() >= 3) {
                        if (tv->columnWidth(1) < 96) {
                            tv->setColumnWidth(1, 96);
                        }
                        if (tv->columnWidth(2) < 120) {
                            tv->setColumnWidth(2, 120);
                        }
                    }
                }
            }
            disableCompletionPopups(m_content.data());
            if (m_content && m_content->layout()) {
                m_content->layout()->activate();
            }
            if (!m_isFileDialog && m_content && !m_content->inherits("RenderWidget")) {
                const QRect b = m_overlay->rect().adjusted(12, 12, -12, -12);
                const int maxW = qMax(360, int(b.width() * 0.92));
                const int maxH = qMax(240, int(b.height() * 0.90));
                const int minW = qMin(360, maxW);
                const int minH = qMin(240, maxH);
                QSize postHint = m_content->sizeHint()
                                     .expandedTo(m_content->minimumSizeHint())
                                     .expandedTo(m_content->minimumSize());
                if (m_content->layout()) {
                    postHint = postHint.expandedTo(m_content->layout()->totalSizeHint())
                                   .expandedTo(m_content->layout()->totalMinimumSize());
                }
                if (postHint.height() < 220) {
                    postHint.setWidth(qMax(560, postHint.width()));
                }
                const int desiredW = qBound(minW, postHint.width() + 24, maxW);
                const int desiredH = qBound(minH, postHint.height() + 58, maxH);
                if (desiredW > width() || desiredH > height()) {
                    const int nw = qMax(width(), desiredW);
                    const int nh = qMax(height(), desiredH);
                    const int nx = qBound(b.left(), b.left() + (b.width() - nw) / 2, qMax(b.left(), b.right() - nw + 1));
                    const int ny = qBound(b.top(), b.top() + (b.height() - nh) / 2, qMax(b.top(), b.bottom() - nh + 1));
                    setGeometry(nx, ny, nw, nh);
                }
            }
            if (m_body && m_body->layout()) {
                m_body->layout()->activate();
            }
            if (layout()) {
                layout()->activate();
            }
            if (m_titleBar) {
                m_titleBar->updateGeometry();
                m_titleBar->update();
            }
            syncTitle();
            positionGrip();
            if (m_content) {
                QWidget *fw = m_content->focusWidget();
                if (!fw) {
                    fw = m_content.data();
                }
                if (fw && (!QApplication::focusWidget() || !isAncestorOf(QApplication::focusWidget()))) {
                    fw->setFocus(Qt::ActiveWindowFocusReason);
                }
            }
            update();
            qInfo() << "PlasmaPopupWM post-layout:"
                    << "class=" << (m_content ? m_content->metaObject()->className() : "<null>")
                    << "title=" << (m_content ? m_content->windowTitle() : QString())
                    << "fileDlg=" << m_isFileDialog
                    << "overlay=" << m_overlay->rect()
                    << "frame=" << geometry()
                    << "titleBar=" << (m_titleBar ? m_titleBar->geometry() : QRect())
                    << "body=" << (m_body ? m_body->geometry() : QRect())
                    << "content=" << (m_content ? m_content->geometry() : QRect())
                    << "hint=" << (m_content ? m_content->sizeHint() : QSize());
        });
    }

    QWidget *content() const { return m_content.data(); }

    void syncTitle()
    {
        if (!m_content) {
            return;
        }
        if (!m_isFileDialog) {
            m_isFileDialog = isFilePickerWidget(m_content.data());
        }
        m_titleBar->titleLabel()->setText(resolvedTitle(m_content.data(), m_isFileDialog));
        updateIcon();
    }

    void closePopup()
    {
        qInfo() << "PlasmaPopupWM closePopup:"
                << (m_content ? m_content->metaObject()->className() : "<null>");
        if (!m_content) {
            dismissFrame();
            return;
        }
        if (auto *dlg = qobject_cast<QDialog *>(m_content.data())) {
            dlg->reject();
        } else {
            m_content->close();
        }
    }

    void setActiveFrame(bool active)
    {
        if (property("active").toBool() == active) {
            return;
        }
        auto repolish = [active](QWidget *w) {
            if (!w) {
                return;
            }
            w->setProperty("active", active);
            if (QStyle *s = w->style()) {
                s->unpolish(w);
                s->polish(w);
            }
            w->update();
        };
        repolish(this);
        repolish(m_titleBar);
        if (m_titleBar) {
            repolish(m_titleBar->titleLabel());
        }
        if (m_maxBtn) {
            m_maxBtn->setActiveFrame(active);
        }
        if (m_closeBtn) {
            m_closeBtn->setActiveFrame(active);
        }
    }

    void toggleMaximize()
    {
        if (!m_overlay) {
            return;
        }
        m_overlay->syncGeometry();
        const QRect bounds = m_overlay->rect().adjusted(6, 6, -6, -6);
        if (!m_titleBar->isMaximized()) {
            m_restoreRect = geometry();
            m_titleBar->setMaximized(true);
            m_maxBtn->setKind(PlasmaWinButton::Kind::Restore);
            setGeometry(bounds);
            setResizeHandlesVisible(false);
        } else {
            m_titleBar->setMaximized(false);
            m_maxBtn->setKind(PlasmaWinButton::Kind::Maximize);
            if (m_restoreRect.isValid()) {
                setGeometry(m_restoreRect);
                clampToOverlay();
            } else {
                placeInitial(0);
            }
            setResizeHandlesVisible(true);
        }
        if (layout()) {
            layout()->activate();
        }
        positionGrip();
        update();
        qInfo() << "PlasmaPopupWM toggleMaximize: max=" << m_titleBar->isMaximized()
                << "frame=" << geometry() << "bounds=" << bounds;
    }

    void clampToOverlay()
    {
        if (!m_overlay) {
            return;
        }
        const QRect bounds = m_overlay->rect().adjusted(6, 6, -6, -6);
        if (bounds.width() < 240 || bounds.height() < 180) {
            return;
        }
        const int minW = qMin(360, bounds.width());
        const int minH = qMin(240, bounds.height());
        setMinimumSize(minW, minH);
        if (m_titleBar->isMaximized()) {
            setGeometry(bounds);
            positionGrip();
            return;
        }
        int w = qBound(minW, width(), bounds.width());
        int h = qBound(minH, height(), bounds.height());
        int x = qBound(bounds.left(), this->x(), qMax(bounds.left(), bounds.right() - w + 1));
        int y = qBound(bounds.top(), this->y(), qMax(bounds.top(), bounds.bottom() - h + 1));
        setGeometry(x, y, w, h);
        positionGrip();
    }

    void dismissFrame()
    {
        if (m_dismissed) {
            return;
        }
        m_dismissed = true;
        qInfo() << "PlasmaPopupWM dismissFrame:"
                << (m_content ? m_content->metaObject()->className() : "<null>");
        hide();
        if (m_content) {
            // Detach before the frame deletes m_body so caller-owned dialogs are never double-freed
            // and reusable dialog instances can be framed again on their next show().
            m_content->setProperty("_plasma_wm_wrapping", true);
            m_content->hide();
            m_content->setParent(m_origParent.data(), m_origFlags);
            m_content->setWindowModality(m_origModality);
            m_content->setAttribute(Qt::WA_ShowModal, m_origShowModal);
            m_content->setProperty("_plasma_wm_wrapped", false);
            m_content->setProperty("_plasma_wm_wrapping", false);
        }
        if (m_overlay) {
            m_overlay->frames.removeAll(this);
            m_overlay->updateVisibility();
        }
        deleteLater();
    }

protected:
    void resizeEvent(QResizeEvent *event) override
    {
        QWidget::resizeEvent(event);
        positionGrip();
    }

    void mousePressEvent(QMouseEvent *event) override
    {
        if (m_overlay) {
            m_overlay->bringToFront(this);
        }
        QWidget::mousePressEvent(event);
    }

private:
    static bool isFilePickerWidget(QWidget *w)
    {
        if (!w) {
            return false;
        }
        if (w->inherits("QFileDialog") || w->inherits("KFileWidget")) {
            return true;
        }
        const auto children = w->findChildren<QWidget *>();
        for (QWidget *c : children) {
            if (c && c->inherits("KFileWidget")) {
                return true;
            }
        }
        return false;
    }

    static QString resolvedTitle(QWidget *w, bool isFileDlg)
    {
        const QString t = w ? w->windowTitle() : QString();
        if (!t.isEmpty()) {
            return t;
        }
        return isFileDlg ? QStringLiteral("Add Clip") : QStringLiteral(PLASMA_ANDROID_APP_TITLE);
    }

    void setResizeHandlesVisible(bool visible)
    {
        QWidget *handles[] = {
            m_resizeLeft, m_resizeRight, m_resizeTop, m_resizeBottom,
            m_resizeTL, m_resizeBL, m_resizeBR
        };
        for (QWidget *h : handles) {
            if (h) {
                h->setVisible(visible);
            }
        }
    }

    void positionGrip()
    {
        if (!m_resizeBR) {
            return;
        }
        const int w = width();
        const int h = height();
        const int edge = 8;
        const int topEdge = 6;
        const int corner = 16;
        const int topRightClear = 70; // keep maximize/close buttons fully clickable

        m_resizeLeft->setGeometry(0, corner, edge, qMax(0, h - 2 * corner));
        m_resizeRight->setGeometry(w - edge, qMax(34, corner), edge, qMax(0, h - qMax(34, corner) - corner));
        m_resizeTop->setGeometry(corner, 0, qMax(0, w - corner - topRightClear), topEdge);
        m_resizeBottom->setGeometry(corner, h - edge, qMax(0, w - 2 * corner), edge);
        m_resizeTL->setGeometry(0, 0, corner, topEdge + 4);
        m_resizeBL->setGeometry(0, h - corner, corner, corner);
        m_resizeBR->setGeometry(w - corner, h - corner, corner, corner);

        QWidget *handles[] = {
            m_resizeLeft, m_resizeRight, m_resizeTop, m_resizeBottom,
            m_resizeTL, m_resizeBL, m_resizeBR
        };
        for (QWidget *hnd : handles) {
            if (hnd) {
                hnd->raise();
            }
        }
    }

    void updateIcon()
    {
        if (!m_iconLabel) {
            return;
        }
        QIcon icon = m_content ? m_content->windowIcon() : QIcon();
        if (icon.isNull()) {
            icon = qApp->windowIcon();
        }
        if (!icon.isNull()) {
            m_iconLabel->setPixmap(icon.pixmap(16, 16));
            m_iconLabel->show();
        } else {
            m_iconLabel->hide();
        }
    }

    void placeInitial(int cascadeIndex)
    {
        if (!m_overlay) {
            return;
        }
        m_overlay->syncGeometry();
        const QRect bounds = m_overlay->rect().adjusted(12, 12, -12, -12);
        const int maxW = qMax(360, int(bounds.width() * 0.92));
        const int maxH = qMax(240, int(bounds.height() * 0.90));
        const int minW = qMin(360, maxW);
        const int minH = qMin(240, maxH);
        setMinimumSize(minW, minH);

        int w = minW;
        int h = minH;
        const bool isSpacious = m_isFileDialog || (m_content && m_content->inherits("RenderWidget"));
        if (isSpacious) {
            // Spacious tablet/phone layout for file dialogs and the Rendering dialog.
            w = qBound(minW, int(bounds.width() * 0.88), maxW);
            h = qBound(minH, int(bounds.height() * 0.86), maxH);
        } else {
            QSize hint = m_content ? m_content->sizeHint() : QSize(640, 420);
            if (m_content) {
                hint = hint.expandedTo(m_content->minimumSizeHint()).expandedTo(m_content->minimumSize());
                if (m_content->layout()) {
                    hint = hint.expandedTo(m_content->layout()->totalSizeHint())
                               .expandedTo(m_content->layout()->totalMinimumSize());
                }
            }
            if (hint.width() < 260 || hint.height() < 80) {
                hint = QSize(qMax(520, hint.width()), qMax(360, hint.height()));
            }
            if (hint.height() < 220) {
                // Short prompt/Warning/Question dialogs need breathing room so Breeze text + buttons never clip.
                hint.setWidth(qMax(560, hint.width()));
            }
            if (m_content && m_content->width() > hint.width() && m_content->width() < bounds.width()) {
                hint.setWidth(m_content->width());
            }
            if (m_content && m_content->height() > hint.height() && m_content->height() < bounds.height()) {
                hint.setHeight(m_content->height());
            }
            // Account for 34px Breeze/KWin titlebar + frame border + body margins
            const QSize desired(hint.width() + 24, hint.height() + 58);
            w = qBound(minW, desired.width(), maxW);
            h = qBound(minH, desired.height(), maxH);
        }
        const int offset = (cascadeIndex % 5) * 24;
        const int x = qBound(bounds.left(), bounds.left() + (bounds.width() - w) / 2 + offset, qMax(bounds.left(), bounds.right() - w + 1));
        const int y = qBound(bounds.top(), bounds.top() + (bounds.height() - h) / 2 + offset, qMax(bounds.top(), bounds.bottom() - h + 1));
        setGeometry(x, y, w, h);
    }

    QPointer<PlasmaPopupOverlay> m_overlay;
    QPointer<QWidget> m_content;
    QPointer<QWidget> m_origParent;
    Qt::WindowFlags m_origFlags;
    Qt::WindowModality m_origModality = Qt::NonModal;
    bool m_origShowModal = false;
    bool m_isFileDialog = false;
    PlasmaTitleBar *m_titleBar = nullptr;
    QLabel *m_iconLabel = nullptr;
    PlasmaWinButton *m_maxBtn = nullptr;
    PlasmaWinButton *m_closeBtn = nullptr;
    QWidget *m_body = nullptr;
    PlasmaResizeHandle *m_resizeLeft = nullptr;
    PlasmaResizeHandle *m_resizeRight = nullptr;
    PlasmaResizeHandle *m_resizeTop = nullptr;
    PlasmaResizeHandle *m_resizeBottom = nullptr;
    PlasmaResizeHandle *m_resizeTL = nullptr;
    PlasmaResizeHandle *m_resizeBL = nullptr;
    PlasmaResizeHandle *m_resizeBR = nullptr;
    QRect m_restoreRect;
    bool m_dismissed = false;
};

inline void PlasmaPopupOverlay::updateVisibility()
{
    frames.removeAll(nullptr);
    if (frames.isEmpty()) {
        hide();
    } else {
        syncGeometry();
        show();
        raise();
        syncFrameStates();
    }
}

inline void PlasmaPopupOverlay::bringToFront(PlasmaWindowFrame *frame)
{
    if (!frame) {
        return;
    }
    frames.removeAll(nullptr);
    frames.removeAll(frame);
    frames.append(frame);
    syncGeometry();
    show();
    raise();
    frame->raise();
    syncFrameStates();
}

inline void PlasmaPopupOverlay::syncFrameStates()
{
    PlasmaWindowFrame *top = topFrame();
    for (const auto &f : frames) {
        if (f) {
            const bool isActive = (f.data() == top);
            f->setEnabled(isActive);
            f->setActiveFrame(isActive);
        }
    }
}

inline PlasmaWindowFrame *PlasmaPopupOverlay::topFrame() const
{
    for (int i = frames.size() - 1; i >= 0; --i) {
        if (frames[i] && frames[i]->isVisible()) {
            return frames[i].data();
        }
    }
    return nullptr;
}

class PlasmaPopupWM;

inline std::atomic<PlasmaPopupWM *> &g_popupWm()
{
    static std::atomic<PlasmaPopupWM *> inst{nullptr};
    return inst;
}

inline std::atomic<bool> &g_hasModalOrPopup()
{
    static std::atomic<bool> flag{false};
    return flag;
}

inline std::atomic<qint64> &g_lastModalCloseMs()
{
    static std::atomic<qint64> ms{0};
    return ms;
}

inline qint64 monotonicNowMs()
{
    return std::chrono::duration_cast<std::chrono::milliseconds>(
               std::chrono::steady_clock::now().time_since_epoch())
        .count();
}

inline void markModalClosed()
{
    g_lastModalCloseMs().store(monotonicNowMs());
}

class PlasmaPopupWM : public QObject
{
public:
    explicit PlasmaPopupWM(QObject *parent = nullptr)
        : QObject(parent)
        , m_lpTimer(new QTimer(this))
    {
        m_lpTimer->setSingleShot(true);
        connect(m_lpTimer, &QTimer::timeout, this, [this]() { fireLongPressRightClick(); });
        g_popupWm().store(this);
    }

    ~PlasmaPopupWM() override
    {
        if (g_popupWm().load() == this) {
            g_popupWm().store(nullptr);
        }
    }

    void handleAndroidBack()
    {
        if (QWidget *pop = QApplication::activePopupWidget()) {
            markModalClosed();
            pop->close();
            syncModalFlag();
            return;
        }
        if (PlasmaWindowFrame *top = activeTopFrame()) {
            markModalClosed();
            top->closePopup();
            syncModalFlag();
        }
    }

    void syncModalFlag()
    {
        const bool any = (QApplication::activePopupWidget() != nullptr) || hasVisibleFrame();
        g_hasModalOrPopup().store(any);
    }

protected:
    bool eventFilter(QObject *watched, QEvent *event) override
    {
        // Cancel hold-to-right-click on drag-and-drop, multi-touch gestures, or deactivation.
        // Firing QMenu::exec() while QAndroidPlatformDrag holds Qt6's deadlock protector causes SIGABRT.
        if (event->type() == QEvent::ApplicationDeactivate
            || event->type() == QEvent::WindowDeactivate
            || event->type() == QEvent::UngrabMouse) {
            m_inDrag = false;
            cancelLongPress();
            return QObject::eventFilter(watched, event);
        }
        if (event->type() == QEvent::DragEnter || event->type() == QEvent::DragMove) {
            m_inDrag = true;
            cancelLongPress();
            return QObject::eventFilter(watched, event);
        }
        if (event->type() == QEvent::Drop) {
            m_inDrag = false;
            cancelLongPress();
            return QObject::eventFilter(watched, event);
        }
        if (event->type() == QEvent::DragLeave) {
            cancelLongPress();
            return QObject::eventFilter(watched, event);
        }
        if (event->type() == QEvent::TouchBegin || event->type() == QEvent::TouchUpdate) {
            auto *te = static_cast<QTouchEvent *>(event);
            if (te->points().size() > 1) {
                cancelLongPress();
            }
        }
        // Block global QShortcut/QAction events (e.g. 'M' Add Marker) from leaking into MainWindow
        // while a modal dialog frame is open, even when the target is a non-QWidget QShortcut.
        if (event->type() == QEvent::Shortcut) {
            PlasmaWindowFrame *top = activeTopFrame();
            if (top && !QApplication::activePopupWidget()) {
                QWidget *targetWidget = qobject_cast<QWidget *>(watched);
                if (!targetWidget) {
                    QObject *p = watched ? watched->parent() : nullptr;
                    while (p && !targetWidget) {
                        targetWidget = qobject_cast<QWidget *>(p);
                        p = p->parent();
                    }
                }
                if (!targetWidget || (targetWidget != top && !top->isAncestorOf(targetWidget))) {
                    return true;
                }
            }
        }

        QWidget *w = qobject_cast<QWidget *>(watched);
        if (!w) {
            return QObject::eventFilter(watched, event);
        }

        // Hold-to-right-click: fires immediately once hold_ms elapses WITHOUT waiting for finger lift.
        if (event->type() == QEvent::MouseButtonPress) {
            auto *me = static_cast<QMouseEvent *>(event);
            if (me->button() == Qt::LeftButton && !m_inDrag && !QApplication::activePopupWidget()
                && !qobject_cast<QLineEdit *>(w)) {
                m_lpTarget = w;
                m_lpLocalPos = me->position();
                m_lpGlobalPos = me->globalPosition();
                m_lpStartGlobal = me->globalPosition();
                m_lpFired = false;
                m_lpActive = true;
                m_lpTimer->start(getLongPressMs());
            } else {
                cancelLongPress();
            }
        } else if (event->type() == QEvent::MouseMove) {
            auto *me = static_cast<QMouseEvent *>(event);
            if (m_lpFired && (me->buttons() & Qt::LeftButton)) {
                // Swallow drag moves after right-click already opened so the widget never drags underneath.
                return true;
            }
            if (m_lpActive && !m_lpFired) {
                const qreal dist = (me->globalPosition() - m_lpStartGlobal).manhattanLength();
                const qreal slop = qMax(qreal(8.0), qreal(QApplication::startDragDistance()) * 0.9);
                if (dist > slop) {
                    cancelLongPress();
                } else {
                    m_lpLocalPos = me->position();
                    m_lpGlobalPos = me->globalPosition();
                }
            }
        } else if (event->type() == QEvent::MouseButtonRelease) {
            auto *me = static_cast<QMouseEvent *>(event);
            m_inDrag = false;
            if (m_lpFired && me->button() == Qt::LeftButton) {
                m_lpFired = false;
                m_lpActive = false;
                // Swallow the trailing left release so lifting the finger never clicks/dismisses the menu.
                return true;
            }
            if (me->button() == Qt::LeftButton) {
                cancelLongPress();
            }
        } else if (event->type() == QEvent::Resize && qobject_cast<QMainWindow *>(w)) {
            if (PlasmaPopupOverlay *overlay = m_overlays.value(w).data()) {
                overlay->syncGeometry();
                for (const auto &f : overlay->frames) {
                    if (f) {
                        f->clampToOverlay();
                    }
                }
            }
        } else if (event->type() == QEvent::ShortcutOverride) {
            auto *ke = static_cast<QKeyEvent *>(event);
            if ((ke->key() == Qt::Key_Escape || ke->key() == Qt::Key_Back) && !QApplication::activePopupWidget()) {
                if (hasVisibleFrame()) {
                    ke->accept();
                    return true;
                }
            }
            if (!m_remappingKey && !QApplication::activePopupWidget()
                && !isTextInputObject(w) && !isTextInputObject(QApplication::focusObject())) {
                if (ke->key() == Qt::Key_Equal && (ke->modifiers() & Qt::ShiftModifier)) {
                    ke->accept();
                    return true;
                }
                if (ke->key() == Qt::Key_Backspace && ke->modifiers() == Qt::NoModifier && !activeTopFrame()) {
                    ke->accept();
                    return true;
                }
            }
        } else if (event->type() == QEvent::KeyPress) {
            auto *ke = static_cast<QKeyEvent *>(event);
            PlasmaWindowFrame *top = activeTopFrame();
            if ((ke->key() == Qt::Key_Escape || ke->key() == Qt::Key_Back) && !QApplication::activePopupWidget() && top) {
                if (ke->key() == Qt::Key_Back) {
                    m_swallowNextBackRelease = true;
                    markModalClosed();
                }
                top->closePopup();
                return true;
            }
            // Prevent keyboard shortcuts/text from leaking into MainWindow behind a modal frame.
            if (top && !QApplication::activePopupWidget() && w != top && !top->isAncestorOf(w)) {
                return true;
            }
            // Android keyboards map Shift+= to Qt::Key_Equal+Shift and often lack Forward Delete.
            if (!m_remappingKey && !QApplication::activePopupWidget()
                && !isTextInputObject(w) && !isTextInputObject(QApplication::focusObject())) {
                auto triggerMappedKey = [&](int newKey, Qt::KeyboardModifiers newMods, const QString &text) {
                    const QKeySequence seq(newMods | static_cast<Qt::Key>(newKey));
                    if (QWidget *win = w->window()) {
                        for (QAction *act : win->findChildren<QAction *>()) {
                            if (!act || !act->isEnabled() || act->shortcutContext() == Qt::WidgetShortcut) {
                                continue;
                            }
                            if (act->shortcuts().contains(seq)) {
                                act->trigger();
                                return true;
                            }
                        }
                    }
                    m_remappingKey = true;
                    QKeyEvent mappedEv(QEvent::KeyPress, newKey, newMods, text, ke->isAutoRepeat(), ke->count());
                    QApplication::sendEvent(w, &mappedEv);
                    m_remappingKey = false;
                    return true;
                };
                if (ke->key() == Qt::Key_Equal && (ke->modifiers() & Qt::ShiftModifier)) {
                    return triggerMappedKey(Qt::Key_Plus, ke->modifiers() & ~Qt::ShiftModifier, QStringLiteral("+"));
                }
                if (ke->key() == Qt::Key_Backspace && ke->modifiers() == Qt::NoModifier && !top) {
                    return triggerMappedKey(Qt::Key_Delete, Qt::NoModifier, QString());
                }
            }
        } else if (event->type() == QEvent::FocusIn) {
            disableCompletionPopups(w);
        } else if (event->type() == QEvent::KeyRelease) {
            auto *ke = static_cast<QKeyEvent *>(event);
            if (ke->key() == Qt::Key_Back && m_swallowNextBackRelease) {
                m_swallowNextBackRelease = false;
                return true;
            }
        } else if (event->type() == QEvent::WindowTitleChange || event->type() == QEvent::WindowIconChange) {
            if (PlasmaWindowFrame *frame = m_frames.value(w).data()) {
                frame->syncTitle();
            }
        } else if (event->type() == QEvent::Hide || event->type() == QEvent::Close) {
            if (!w->property("_plasma_wm_wrapping").toBool()) {
                if (PlasmaWindowFrame *frame = m_frames.take(w).data()) {
                    markModalClosed();
                    frame->dismissFrame();
                    if (getImmersiveEnabled()) {
                        reapplyImmersiveModeDelayed();
                    }
                }
            }
            syncModalFlag();
        } else if (event->type() == QEvent::Show) {
            disableCompletionPopups(w);
            if (auto *mw = qobject_cast<QMainWindow *>(w)) {
                if (mw->isWindow()) {
                    const bool wantFs = getImmersiveEnabled();
                    const bool isFs = bool(mw->windowState() & Qt::WindowFullScreen);
                    if (wantFs != isFs) {
                        mw->setWindowState(wantFs
                            ? (mw->windowState() | Qt::WindowFullScreen)
                            : ((mw->windowState() & ~Qt::WindowFullScreen) | Qt::WindowMaximized));
                    }
                    qInfo() << "PlasmaPopupWM MainWindow show: immersive=" << wantFs
                            << "size=" << mw->size()
                            << "screen=" << (QApplication::primaryScreen() ? QApplication::primaryScreen()->geometry() : QRect());
                    if (QScreen *scr = QApplication::primaryScreen(); scr && !mw->property("_plasma_scr_hooked").toBool()) {
                        mw->setProperty("_plasma_scr_hooked", true);
                        QPointer<QMainWindow> safeMw(mw);
                        connect(scr, &QScreen::geometryChanged, mw, [this, safeMw](const QRect &) {
                            if (!safeMw) {
                                return;
                            }
                            if (PlasmaPopupOverlay *overlay = m_overlays.value(safeMw.data()).data()) {
                                overlay->syncGeometry();
                                for (const auto &f : overlay->frames) {
                                    if (f) {
                                        f->clampToOverlay();
                                    }
                                }
                            }
                        });
                    }
                    if (wantFs) {
                        reapplyImmersiveModeDelayed();
                    }
                    enforceMainWindowTopBars(mw);
                    attachAndroidToolbarButton(mw);
                }
            }
            maybeManage(w);
            syncModalFlag();
        }

        return QObject::eventFilter(watched, event);
    }

private:
    PlasmaWindowFrame *activeTopFrame() const
    {
        for (auto it = m_overlays.begin(); it != m_overlays.end(); ++it) {
            if (PlasmaPopupOverlay *overlay = it.value().data()) {
                if (PlasmaWindowFrame *top = overlay->topFrame()) {
                    return top;
                }
            }
        }
        return nullptr;
    }

    bool hasVisibleFrame() const
    {
        return activeTopFrame() != nullptr;
    }

    QMainWindow *findVisibleMainWindow() const
    {
        // Prefer the largest visible QMainWindow so helper dock/tool main windows never hijack overlays.
        QMainWindow *best = nullptr;
        qint64 bestArea = -1;
        for (QWidget *tlw : QApplication::topLevelWidgets()) {
            if (auto *mw = qobject_cast<QMainWindow *>(tlw)) {
                if (!mw->isVisible()) {
                    continue;
                }
                const qint64 area = qint64(mw->width()) * qint64(mw->height());
                if (area > bestArea) {
                    best = mw;
                    bestArea = area;
                }
            }
        }
        if (best) {
            return best;
        }
        if (auto *mw = qobject_cast<QMainWindow *>(QApplication::activeWindow())) {
            if (mw->isVisible()) {
                return mw;
            }
        }
        return nullptr;
    }

    PlasmaPopupOverlay *overlayFor(QMainWindow *mw)
    {
        if (PlasmaPopupOverlay *existing = m_overlays.value(mw).data()) {
            return existing;
        }
        auto *overlay = new PlasmaPopupOverlay(mw);
        m_overlays.insert(mw, overlay);
        connect(mw, &QObject::destroyed, this, [this, mw]() { m_overlays.remove(mw); });
        return overlay;
    }

    void maybeManage(QWidget *w)
    {
        if (!w->isWindow() || w->property("_plasma_wm_wrapping").toBool() || w->property("_plasma_wm_wrapped").toBool()) {
            return;
        }
        if (qobject_cast<QMainWindow *>(w) || qobject_cast<QSplashScreen *>(w)) {
            return;
        }
        const Qt::WindowType type = w->windowType();
        if (type == Qt::Popup || type == Qt::ToolTip || type == Qt::SplashScreen || type == Qt::SubWindow) {
            return;
        }
        const bool isManagedType = (qobject_cast<QDialog *>(w) != nullptr) || type == Qt::Dialog || type == Qt::Tool;
        if (!isManagedType) {
            return;
        }
        // On Android, native DocumentsUI returns content:// URIs that Kdenlive's QFile/QSaveFile
        // cannot write to ("Cannot write to file content://..."). With AA_DontUseNativeDialogs set,
        // every QFileDialog uses Qt's in-process QFileSystemModel returning real POSIX paths.
        if (auto *fd = qobject_cast<QFileDialog *>(w)) {
            fd->setOption(QFileDialog::DontUseNativeDialog, true);
            const QString storageRoot = androidDefaultStorageDir();
            QList<QUrl> urls;
            QStringList candidates;
            candidates.append(storageRoot);
            for (const QString &suffix : {QStringLiteral("/Download"),
                                          QStringLiteral("/DCIM"),
                                          QStringLiteral("/Pictures"),
                                          QStringLiteral("/Movies"),
                                          QStringLiteral("/Music"),
                                          QStringLiteral("/Documents")}) {
                QString dir = storageRoot;
                dir += suffix;
                candidates.append(dir);
            }
            for (const QString &cand : candidates) {
                if (QDir(cand).exists()) {
                    urls.append(QUrl::fromLocalFile(cand));
                }
            }
            if (!urls.isEmpty()) {
                const QList<QUrl> existing = fd->sidebarUrls();
                for (const QUrl &u : existing) {
                    if (!urls.contains(u)) {
                        urls.append(u);
                    }
                }
                fd->setSidebarUrls(urls);
            }
            const QString curDir = fd->directory().absolutePath();
            const bool keepCurDir = !curDir.isEmpty()
                && !shouldResetFileDialogDir(curDir)
                && QDir(curDir).exists();
            if (!keepCurDir && QDir(storageRoot).exists()) {
                fd->setDirectory(storageRoot);
            }
            qInfo() << "PlasmaPopupWM file dialog directory:"
                    << fd->directory().absolutePath()
                    << "(was" << curDir << ") sidebar=" << fd->sidebarUrls().size();
        }
        resetKFileWidgetDirectory(w, androidDefaultStorageDir());

        w->setProperty("_plasma_wm_wrapped", true);
        if (QMainWindow *mw = findVisibleMainWindow()) {
            PlasmaPopupOverlay *overlay = overlayFor(mw);
            auto *frame = new PlasmaWindowFrame(overlay, w);
            m_frames.insert(w, frame);
            connect(w, &QObject::destroyed, this, [this, w]() { m_frames.remove(w); });
            if (getImmersiveEnabled()) {
                reapplyImmersiveModeDelayed();
            }
            qInfo() << "PlasmaPopupWM managed:"
                    << "class=" << w->metaObject()->className()
                    << "title=" << w->windowTitle()
                    << "type=" << int(type)
                    << "mw=" << mw->metaObject()->className() << mw->size()
                    << "overlay=" << overlay->rect()
                    << "frame=" << frame->geometry()
                    << "hint=" << w->sizeHint();
        } else {
            // Pre-MainWindow popup (e.g. Welcome / First-run Wizard shown alongside Splash):
            // size it cleanly instead of letting Android stretch it full-screen.
            if (QScreen *screen = QApplication::primaryScreen()) {
                const QRect avail = screen->availableGeometry();
                const QSize hint = w->sizeHint();
                const int wPx = qBound(qMin(420, avail.width() - 32), hint.width() + 24, int(avail.width() * 0.82));
                const int hPx = qBound(qMin(300, avail.height() - 32), hint.height() + 24, int(avail.height() * 0.84));
                w->resize(wPx, hPx);
                w->move(avail.left() + (avail.width() - wPx) / 2, avail.top() + (avail.height() - hPx) / 2);
                qInfo() << "PlasmaPopupWM pre-MainWindow:"
                        << "class=" << w->metaObject()->className()
                        << "title=" << w->windowTitle()
                        << "geom=" << w->geometry()
                        << "avail=" << avail;
            }
        }
    }

    void cancelLongPress()
    {
        if (m_lpTimer && m_lpTimer->isActive()) {
            m_lpTimer->stop();
        }
        m_lpActive = false;
    }

    void fireLongPressRightClick()
    {
        if (!m_lpActive || m_lpFired || m_inDrag) {
            return;
        }
        // Never open a QMenu popup while any QDrag is alive on Android (Qt6 deadlock protector SIGABRT).
        for (QWidget *tlw : QApplication::topLevelWidgets()) {
            if (tlw && tlw->findChild<QDrag *>()) {
                cancelLongPress();
                return;
            }
        }
        if (!(QApplication::mouseButtons() & Qt::LeftButton)) {
            cancelLongPress();
            return;
        }
        m_lpActive = false;
        m_lpFired = true;

        const QPoint globalPt = m_lpGlobalPos.toPoint();
        QWidget *target = QApplication::widgetAt(globalPt);
        if (!target) {
            target = m_lpTarget.data();
        }
        if (!target) {
            m_lpFired = false;
            return;
        }
        const QPointF localPt = target->mapFromGlobal(m_lpGlobalPos);
        const QPointF scenePt = target->window()
            ? QPointF(target->mapTo(target->window(), localPt.toPoint()))
            : localPt;
        qInfo() << "PlasmaPopupWM long-press right-click:"
                << target->metaObject()->className()
                << "global=" << globalPt << "local=" << localPt
                << "holdMs=" << getLongPressMs();

        triggerLongPressHaptic();

        // Dispatch real RightButton press+release, then QContextMenuEvent if no popup opened yet.
        // We never trigger m_lpTimer on RightButton presses, so nested QMenu::exec() loops won't
        // recurse and m_lpFired will still swallow the user's trailing LeftButton move/release.
        QMouseEvent rightPress(QEvent::MouseButtonPress, localPt, scenePt, m_lpGlobalPos,
                               Qt::RightButton, Qt::RightButton, Qt::NoModifier);
        QApplication::sendEvent(target, &rightPress);

        QMouseEvent rightRelease(QEvent::MouseButtonRelease, localPt, scenePt, m_lpGlobalPos,
                                 Qt::RightButton, Qt::NoButton, Qt::NoModifier);
        QApplication::sendEvent(target, &rightRelease);

        if (!QApplication::activePopupWidget()) {
            QContextMenuEvent ctx(QContextMenuEvent::Mouse, localPt.toPoint(), globalPt);
            QApplication::sendEvent(target, &ctx);
        }
    }

    QHash<QWidget *, QPointer<PlasmaPopupOverlay>> m_overlays;
    QHash<QWidget *, QPointer<PlasmaWindowFrame>> m_frames;
    bool m_swallowNextBackRelease = false;
    QTimer *m_lpTimer = nullptr;
    QPointer<QWidget> m_lpTarget;
    QPointF m_lpLocalPos;
    QPointF m_lpGlobalPos;
    QPointF m_lpStartGlobal;
    bool m_lpActive = false;
    bool m_lpFired = false;
    bool m_inDrag = false;
    bool m_remappingKey = false;
};

inline void setupPlasmaAndPopupWM(QApplication &app)
{
#ifdef Q_OS_ANDROID
    // Default every app's working directory (and QFileDialog without explicit dir) to
    // /storage/emulated/0 instead of "/" or /data/app/... / app-private storage.
    const QString storageRoot = androidDefaultStorageDir();
    if (QDir(storageRoot).exists() && QDir::setCurrent(storageRoot)) {
        qInfo() << "PlasmaPopupWM default storage dir:" << storageRoot;
    }
#endif
    // Force in-window QMenuBars regardless of when this is invoked relative to QApplication.
    QCoreApplication::setAttribute(Qt::AA_DontUseNativeMenuBar, true);
    // Force in-process Qt file dialogs on Android so Open/Save/Save As/Export return writable
    // POSIX paths (/storage/emulated/0/...) instead of unwritable content:// URIs.
    app.setAttribute(Qt::AA_DontUseNativeDialogs, true);
    applyPlasmaBreezeDark(app);
    auto *wm = new PlasmaPopupWM(&app);
    app.installEventFilter(wm);
#ifdef Q_OS_ANDROID
    installPlasmaInsets();
#endif
}

} // namespace kdenlive_android

namespace plasma_android = kdenlive_android;

#if defined(Q_OS_ANDROID) && !defined(PLASMA_ANDROID_NO_JNI_BACK)
extern "C" JNIEXPORT jboolean JNICALL
PLASMA_ANDROID_NATIVE_HANDLE_BACK_SYMBOL(JNIEnv *, jclass)
{
    if (!kdenlive_android::g_hasModalOrPopup().load()) {
        // Android 16 may deliver OnBackInvokedCallback right after Qt's Key_Back closed a dialog.
        const qint64 lastClose = kdenlive_android::g_lastModalCloseMs().load();
        const qint64 now = kdenlive_android::monotonicNowMs();
        if (lastClose > 0 && (now - lastClose) >= 0 && (now - lastClose) < 600) {
            return JNI_TRUE;
        }
        return JNI_FALSE;
    }
    auto *wm = kdenlive_android::g_popupWm().load();
    if (!wm) {
        return JNI_FALSE;
    }
    kdenlive_android::markModalClosed();
    QMetaObject::invokeMethod(wm, [wm]() { wm->handleAndroidBack(); }, Qt::QueuedConnection);
    return JNI_TRUE;
}
#endif
