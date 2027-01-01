#pragma once

class QApplication;
class QString;
class QMainWindow;

namespace calligrawords_android {

void setupApplication(QApplication &app);
void markReady();
void deliverIntent(const QString &uri);

} // namespace calligrawords_android
