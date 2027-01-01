#pragma once

#include <QString>

class QApplication;
class QMainWindow;

namespace subtitlecomposer_android {

void setupApplication(QApplication &app);
void attachToolbarButton(QMainWindow *mw);
void markReady();
void flushPendingIntents();
void deliverIntent(const QString &uri);

} // namespace subtitlecomposer_android
