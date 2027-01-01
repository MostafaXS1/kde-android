#pragma once

class QApplication;
class QMainWindow;

namespace calligrakarbon_android {

void setupApplication(QApplication &app);
void markReady();
void deliverIntent(const QString &uri);

} // namespace calligrakarbon_android
