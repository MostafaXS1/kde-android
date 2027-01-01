#pragma once

class QApplication;
class QMainWindow;

namespace labplot_android {

void setupApplication(QApplication &app);
void attachToolbarButton(QMainWindow *mw);

} // namespace labplot_android
