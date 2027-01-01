#pragma once

class QApplication;
class QMainWindow;

namespace kstars_android {

void setupApplication(QApplication &app);
void attachToolbarButton(QMainWindow *mw);

} // namespace kstars_android
