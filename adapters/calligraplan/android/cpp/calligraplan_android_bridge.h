#pragma once

class QApplication;
class QString;
class QMainWindow;

namespace calligraplan_android {

void setupApplication(QApplication &app);
void markReady();
void deliverIntent(const QString &uri);

} // namespace calligraplan_android
