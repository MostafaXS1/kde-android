#include "kate_android_bridge.h"
#include "kate_linux_setup_dialog.h"

#include "kateapp.h"
#include "katemainwindow.h"

#include <QAction>
#include <QCoreApplication>
#include <QDebug>
#include <QDir>
#include <QFileInfo>
#include <QIcon>
#include <QJsonArray>
#include <QJsonDocument>
#include <QJsonObject>
#include <QMainWindow>
#include <QMenu>
#include <QMetaObject>
#include <QPointer>
#include <QProcess>
#include <QProcessEnvironment>
#include <QStandardPaths>
#include <QStringList>
#include <QTimer>
#include <QToolBar>
#include <QToolButton>
#include <QUrl>
#include <QVariant>

#ifdef Q_OS_ANDROID
#include <QJniObject>
#include <QJniEnvironment>
#include <jni.h>
#endif

namespace kate_android {

static QStringList g_pendingIntents;
static bool g_kateReady = false;

#ifdef Q_OS_ANDROID
static constexpr const char *kBridgeClass = "com/anything/kate/KateLinuxBridge";

static QJniObject androidContext()
{
    return QJniObject::callStaticObjectMethod(
        "org/qtproject/qt/android/QtNative",
        "activity",
        "()Landroid/app/Activity;");
}

static QString callBridgeString(const char *method, const char *sig,
                                const QJniObject *a1 = nullptr)
{
    QJniObject res = a1
        ? QJniObject::callStaticObjectMethod(kBridgeClass, method, sig, a1->object())
        : QJniObject::callStaticObjectMethod(kBridgeClass, method, sig);
    return res.isValid() ? res.toString() : QString();
}

static bool callBridgeBool(const char *method, const char *sig, const QJniObject *a1 = nullptr)
{
    if (a1) {
        return QJniObject::callStaticMethod<jboolean>(kBridgeClass, method, sig, a1->object());
    }
    return QJniObject::callStaticMethod<jboolean>(kBridgeClass, method, sig);
}

static void callBridgeVoidString(const char *method, const char *sig, const QString &arg)
{
    QJniObject jarg = QJniObject::fromString(arg);
    QJniObject::callStaticMethod<void>(kBridgeClass, method, sig, jarg.object());
}

static void applyLaunchConfig(QProcess &proc, const QJsonObject &cfg)
{
    const QString mode = cfg.value(QStringLiteral("mode")).toString();
    if (mode == QLatin1String("local")) {
        return;
    }
    const QString program = cfg.value(QStringLiteral("program")).toString();
    if (program.isEmpty()) {
        return;
    }
    QJsonArray argsArr = cfg.value(QStringLiteral("args")).toArray();
    QStringList args;
    args.reserve(argsArr.size() + 1);
    args.append(program);
    for (const QJsonValue &v : argsArr) {
        args.append(v.toString());
    }

    proc.setProgram(program);
    proc.setArguments(args);

    QProcessEnvironment env = proc.processEnvironment();
    if (env.isEmpty()) {
        env = QProcessEnvironment::systemEnvironment();
    }
    const QJsonObject envObj = cfg.value(QStringLiteral("env")).toObject();
    for (auto it = envObj.begin(); it != envObj.end(); ++it) {
        env.insert(it.key(), it.value().toString());
    }
    proc.setProcessEnvironment(env);
    proc.setProperty("_kate_wrapped", true);
    proc.setProperty("_kate_backend_mode", mode);
}
#endif

bool isConfigured()
{
#ifdef Q_OS_ANDROID
    QJniObject ctx = androidContext();
    if (!ctx.isValid()) return true;
    return callBridgeBool("isConfigured", "(Landroid/content/Context;)Z", &ctx);
#else
    return true;
#endif
}

bool shouldShowFirstRunSetup()
{
#ifdef Q_OS_ANDROID
    QJniObject ctx = androidContext();
    if (!ctx.isValid()) return false;
    return callBridgeBool("shouldShowFirstRunSetup", "(Landroid/content/Context;)Z", &ctx);
#else
    return false;
#endif
}

QString selectedBackend()
{
#ifdef Q_OS_ANDROID
    QJniObject ctx = androidContext();
    if (!ctx.isValid()) return QStringLiteral("none");
    const QString s = callBridgeString("getSelectedBackend", "(Landroid/content/Context;)Ljava/lang/String;", &ctx);
    return s.isEmpty() ? QStringLiteral("none") : s;
#else
    return QStringLiteral("none");
#endif
}

QString backendStatusJson()
{
#ifdef Q_OS_ANDROID
    return callBridgeString("statusJson", "()Ljava/lang/String;");
#else
    return QStringLiteral("{}");
#endif
}

void handleAction(const QString &action)
{
#ifdef Q_OS_ANDROID
    callBridgeVoidString("handleAction", "(Ljava/lang/String;)V", action);
#else
    Q_UNUSED(action);
#endif
}

void openTermuxShell()
{
#ifdef Q_OS_ANDROID
    QJniObject::callStaticMethod<void>(kBridgeClass, "openTermuxShell", "()V");
#endif
}

QString runTermuxCommandSync(const QString &command, const QString &workdir, int timeoutMs)
{
#ifdef Q_OS_ANDROID
    QJniObject jcmd = QJniObject::fromString(command);
    QJniObject jwd = QJniObject::fromString(workdir);
    QJniObject res = QJniObject::callStaticObjectMethod(
        kBridgeClass,
        "runTermuxCommandSync",
        "(Ljava/lang/String;Ljava/lang/String;I)Ljava/lang/String;",
        jcmd.object(),
        jwd.object(),
        jint(timeoutMs));
    return res.isValid() ? res.toString() : QStringLiteral("{}");
#else
    Q_UNUSED(command);
    Q_UNUSED(workdir);
    Q_UNUSED(timeoutMs);
    return QStringLiteral("{}");
#endif
}

bool canProvideCommand(const QString &executableName)
{
#ifdef Q_OS_ANDROID
    Q_UNUSED(executableName);
    QJniObject ctx = androidContext();
    if (!ctx.isValid()) return false;
    return callBridgeBool("canProvideCommands", "(Landroid/content/Context;)Z", &ctx);
#else
    Q_UNUSED(executableName);
    return false;
#endif
}

bool configureHostProcess(QProcess &proc)
{
#ifdef Q_OS_ANDROID
    if (proc.property("_kate_wrapped").toBool()) {
        return false;
    }
    QString program = proc.program().trimmed();
    QStringList args = proc.arguments();
    if (program.isEmpty()) {
        return false;
    }

    // Never re-wrap our own bundled runtime binaries.
    if (program.endsWith(QLatin1String("libproot.so"))
        || program.endsWith(QLatin1String("libkate_termux_exec.so"))) {
        return false;
    }

    // Route shell commands (e.g. KProcess::setShellCommand("/bin/sh -c ...")) and desktop tools
    // through the active Termux/PRoot backend; keep Android host system binaries local unless sh.
    if (program == QLatin1String("/bin/sh") || program == QLatin1String("sh")) {
        program = QStringLiteral("bash");
    } else if (program.startsWith(QLatin1String("/bin/"))
               || program.startsWith(QLatin1String("/usr/bin/"))
               || program.startsWith(QLatin1String("/system/bin/"))) {
        const QString base = QFileInfo(program).fileName();
        if (base == QLatin1String("sh")) {
            program = QStringLiteral("bash");
        } else if (!base.startsWith(QLatin1String("git"))
                   && !base.startsWith(QLatin1String("clang"))
                   && !base.startsWith(QLatin1String("python"))
                   && !base.startsWith(QLatin1String("cmake"))
                   && !base.startsWith(QLatin1String("make"))
                   && !base.startsWith(QLatin1String("ctags"))
                   && !base.startsWith(QLatin1String("rg"))
                   && !base.startsWith(QLatin1String("npx"))) {
            return false;
        }
    }

    QJniObject ctx = androidContext();
    if (!ctx.isValid()) {
        return false;
    }

    QString workdir = proc.workingDirectory();
    if (workdir.isEmpty()) {
        workdir = QDir::currentPath();
    }

    QJsonArray jCmdArr;
    jCmdArr.append(program);
    for (const QString &a : args) {
        jCmdArr.append(a);
    }
    QJniObject jCmdJson = QJniObject::fromString(QString::fromUtf8(QJsonDocument(jCmdArr).toJson(QJsonDocument::Compact)));
    QJniObject jWorkdir = QJniObject::fromString(workdir);
    QJniObject res = QJniObject::callStaticObjectMethod(
        kBridgeClass,
        "getCommandLaunchConfig",
        "(Ljava/lang/String;Ljava/lang/String;)Ljava/lang/String;",
        jCmdJson.object(),
        jWorkdir.object());
    if (!res.isValid()) {
        return false;
    }
    const QString jsonStr = res.toString();
    const QJsonDocument doc = QJsonDocument::fromJson(jsonStr.toUtf8());
    if (!doc.isObject()) {
        return false;
    }
    const QJsonObject cfg = doc.object();
    const QString mode = cfg.value(QStringLiteral("mode")).toString();
    if (mode != QLatin1String("proot") && mode != QLatin1String("termux")) {
        return false;
    }
    applyLaunchConfig(proc, cfg);
    qInfo() << "KateAndroidBridge wrapped process via" << mode << ":" << program << args.mid(0, 3);
    return true;
#else
    Q_UNUSED(proc);
    return false;
#endif
}

void flushPendingIntents()
{
    if (!g_kateReady || g_pendingIntents.isEmpty()) {
        return;
    }
    KateApp *app = KateApp::self();
    if (!app) {
        return;
    }
    const QStringList pending = g_pendingIntents;
    g_pendingIntents.clear();
    for (const QString &uri : pending) {
        const QUrl url = QUrl::fromEncoded(uri.toUtf8());
        if (url.isValid()) {
            qInfo() << "KateAndroidBridge opening intent URI:" << url.toString();
            app->openUrl(url);
        }
    }
}

void deliverIntent(const QString &uri)
{
    if (uri.isEmpty()) return;
    if (!g_kateReady || !KateApp::self()) {
        g_pendingIntents.append(uri);
        return;
    }
    const QUrl url = QUrl::fromEncoded(uri.toUtf8());
    if (url.isValid()) {
        qInfo() << "KateActivity.openIntent JNI ->" << url.toString();
        KateApp::self()->openUrl(url);
    }
}

void onKateReady()
{
    g_kateReady = true;
    flushPendingIntents();

#ifdef Q_OS_ANDROID
    if (shouldShowFirstRunSetup()) {
        QTimer::singleShot(700, qApp, []() {
            if (!KateApp::self()) return;
            auto *mw = KateApp::self()->activeKateMainWindow();
            if (mw) {
                attachToolbarButtons(mw);
            }
            showLinuxSetupDialog(mw, true);
        });
    } else {
        QTimer::singleShot(650, qApp, []() {
            if (!KateApp::self()) return;
            if (auto *mw = KateApp::self()->activeKateMainWindow()) {
                attachToolbarButtons(mw);
            }
        });
    }
#endif
}

void attachToolbarButtons(QMainWindow *mw)
{
    if (!mw || mw->property("_kate_linux_btn_added").toBool()) {
        return;
    }
    QToolBar *target = nullptr;
    for (QToolBar *tb : mw->findChildren<QToolBar *>()) {
        if (!tb || tb->orientation() != Qt::Horizontal) continue;
        if (tb->objectName() == QLatin1String("extraToolBar")) {
            target = tb;
            break;
        }
        if (!target && tb->objectName() == QLatin1String("mainToolBar")) {
            target = tb;
        }
        if (!target && tb->isVisible() && !tb->actions().isEmpty()) {
            target = tb;
        }
    }
    if (!target) {
        QPointer<QMainWindow> safeMw(mw);
        QTimer::singleShot(600, mw, [safeMw]() {
            if (safeMw) attachToolbarButtons(safeMw.data());
        });
        return;
    }
    mw->setProperty("_kate_linux_btn_added", true);
    target->addSeparator();
    auto *btn = new QToolButton(target);
    btn->setObjectName(QStringLiteral("kateLinuxSetupButton"));
    btn->setText(QStringLiteral("Linux Setup"));
    btn->setIcon(QIcon::fromTheme(QStringLiteral("utilities-terminal"),
                                  QIcon::fromTheme(QStringLiteral("system-run"))));
    btn->setToolButtonStyle(Qt::ToolButtonTextBesideIcon);
    btn->setToolTip(QStringLiteral("Linux Backend Setup (Termux & PRoot for git, build tools, LSP)"));
    btn->setFocusPolicy(Qt::NoFocus);
    QPointer<QMainWindow> safeMw(mw);
    QObject::connect(btn, &QToolButton::clicked, mw, [safeMw]() {
        if (safeMw) {
            showLinuxSetupDialog(safeMw.data(), false);
        }
    });
    target->addWidget(btn);
    qInfo() << "KateAndroidBridge attached Linux Setup button to toolbar" << target->objectName();

    if (!mw->findChild<QAction *>(QStringLiteral("settings_linux_backend_setup"))) {
        auto *act = new QAction(QIcon::fromTheme(QStringLiteral("utilities-terminal")),
                                QStringLiteral("Linux Backend Setup (Termux / PRoot)..."), mw);
        act->setObjectName(QStringLiteral("settings_linux_backend_setup"));
        QObject::connect(act, &QAction::triggered, mw, [safeMw]() {
            if (safeMw) showLinuxSetupDialog(safeMw.data(), false);
        });
        mw->addAction(act);
        for (QMenu *menu : mw->findChildren<QMenu *>()) {
            if (menu && menu->title().remove(QLatin1Char('&')).compare(QLatin1String("Settings"), Qt::CaseInsensitive) == 0) {
                menu->addSeparator();
                menu->addAction(act);
                break;
            }
        }
    }
}

void showLinuxSetupDialog(QWidget *parent, bool firstRun)
{
#ifdef Q_OS_ANDROID
    auto *dlg = new KateLinuxSetupDialog(parent, firstRun);
    dlg->setAttribute(Qt::WA_DeleteOnClose, true);
    dlg->open();
#else
    Q_UNUSED(parent);
    Q_UNUSED(firstRun);
#endif
}

} // namespace kate_android

#ifdef Q_OS_ANDROID
extern "C" JNIEXPORT void JNICALL
Java_com_anything_kate_KateActivity_openIntent(JNIEnv *env, jclass, jstring jUri)
{
    if (!jUri) return;
    const char *utf = env->GetStringUTFChars(jUri, nullptr);
    if (!utf) return;
    const QString uri = QString::fromUtf8(utf);
    env->ReleaseStringUTFChars(jUri, utf);
    if (uri.isEmpty()) return;
    QMetaObject::invokeMethod(QCoreApplication::instance(), [uri]() {
        kate_android::deliverIntent(uri);
    }, Qt::QueuedConnection);
}
#endif
