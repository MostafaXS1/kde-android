#pragma once

class QApplication;
class QString;
class QMainWindow;

namespace calligrakarbon_android {

void preInitApplication();
void setupApplication(QApplication &app);
void markReady();
void deliverIntent(const QString &uri);

} // namespace calligrakarbon_android
