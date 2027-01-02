#pragma once

class QApplication;
class QString;
class QMainWindow;

namespace calligrasheets_android {

void preInitApplication();
void setupApplication(QApplication &app);
void markReady();
void deliverIntent(const QString &uri);

} // namespace calligrasheets_android
