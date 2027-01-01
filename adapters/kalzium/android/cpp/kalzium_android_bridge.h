#pragma once

class QApplication;
class QMainWindow;

namespace kalzium_android {

void setupApplication(QApplication &app);
void attachToolbarButton(QMainWindow *mw);

} // namespace kalzium_android
