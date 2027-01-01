#pragma once

#include "kateprivate_export.h"

#include <QString>
#include <QWidget>

class QMainWindow;
class QProcess;

namespace kate_android {

KATE_PRIVATE_EXPORT void onKateReady();
KATE_PRIVATE_EXPORT void flushPendingIntents();

KATE_PRIVATE_EXPORT bool configureHostProcess(QProcess &proc);
KATE_PRIVATE_EXPORT bool canProvideCommand(const QString &executableName);

KATE_PRIVATE_EXPORT void showLinuxSetupDialog(QWidget *parent, bool firstRun);
KATE_PRIVATE_EXPORT void attachToolbarButtons(QMainWindow *mw);

KATE_PRIVATE_EXPORT QString selectedBackend();
KATE_PRIVATE_EXPORT QString backendStatusJson();
KATE_PRIVATE_EXPORT void handleAction(const QString &action);
KATE_PRIVATE_EXPORT void openTermuxShell();
KATE_PRIVATE_EXPORT QString runTermuxCommandSync(const QString &command, const QString &workdir, int timeoutMs);
KATE_PRIVATE_EXPORT bool isConfigured();
KATE_PRIVATE_EXPORT bool shouldShowFirstRunSetup();

} // namespace kate_android
