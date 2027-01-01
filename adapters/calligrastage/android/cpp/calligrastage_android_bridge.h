#pragma once

class QApplication;
class QString;
class QMainWindow;

namespace calligrastage_android {

void setupApplication(QApplication &app);
void markReady();
void deliverIntent(const QString &uri);

} // namespace calligrastage_android
