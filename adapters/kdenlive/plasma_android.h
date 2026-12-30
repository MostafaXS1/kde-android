#pragma once

// KDE Plasma 6 (Breeze Dark) styling + lightweight in-app popup window manager for Kdenlive on Android.
//
// On Android, Qt's QAndroidPlatformWindow has no desktop window manager: QDialogs and popups open
// bare and undecorated (often stretched full-screen over the splash/workspace), and without a KDE
// widget style plugin Qt falls back to old-style controls. This header:
//   1. Registers bundled Breeze/Breeze-Dark icon theme search paths.
//   2. Applies the Plasma 6 Breeze Dark QPalette and QSS on top of Qt's Fusion base style.
//   3. Installs PlasmaPopupWM, a lightweight in-app window manager hosting QDialogs/floating tools
//      in draggable, resizable Plasma-styled window frames with titlebar, maximize/restore, close,
//      z-order raising, modal dimming backdrop, and Escape/Back closing.

#include <QApplication>
#include <QColor>
#include <QDebug>
#include <QDialog>
#include <QDir>
#include <QEvent>
#include <QFileDialog>
#include <QFont>
#include <QHash>
#include <QHBoxLayout>
#include <QIcon>
#include <QKeyEvent>
#include <QLabel>
#include <QList>
#include <QMainWindow>
#include <QMouseEvent>
#include <QPalette>
#include <QPointer>
#include <QPushButton>
#include <QRect>
#include <QResizeEvent>
#include <QScreen>
#include <QSizeGrip>
#include <QSplashScreen>
#include <QStandardPaths>
#include <QStyleFactory>
#include <QTimer>
#include <QVBoxLayout>
#include <QWheelEvent>
#include <QWidget>

namespace kdenlive_android {

inline void setupIconThemePaths()
{
    QStringList paths = QIcon::themeSearchPaths();
    const QString home = QString::fromLocal8Bit(qgetenv("HOME"));
    const QString xdgData = QString::fromLocal8Bit(qgetenv("XDG_DATA_HOME"));
    const QStringList extras = {
        home + QStringLiteral("/icons"),
        xdgData + QStringLiteral("/icons"),
        QStandardPaths::writableLocation(QStandardPaths::AppDataLocation) + QStringLiteral("/icons"),
    };
    for (const QString &p : extras) {
        if (!p.isEmpty() && QDir(p).exists() && !paths.contains(p)) {
            paths.prepend(p);
        }
    }
    QIcon::setThemeSearchPaths(paths);

    bool hasDark = false;
    bool hasBreeze = false;
    for (const QString &p : paths) {
        QDir d(p);
        if (d.exists(QStringLiteral("breeze-dark"))) {
            hasDark = true;
        }
        if (d.exists(QStringLiteral("breeze"))) {
            hasBreeze = true;
        }
    }
    if (hasDark) {
        QIcon::setThemeName(QStringLiteral("breeze-dark"));
        QIcon::setFallbackThemeName(hasBreeze ? QStringLiteral("breeze") : QStringLiteral("breeze-dark"));
    } else if (hasBreeze) {
        QIcon::setThemeName(QStringLiteral("breeze"));
        QIcon::setFallbackThemeName(QStringLiteral("breeze"));
    }
}

inline void applyPlasmaBreezeDark(QApplication &app)
{
    if (QStyle *fusion = QStyleFactory::create(QStringLiteral("Fusion"))) {
        app.setStyle(fusion);
    }

    // Authentic KDE Plasma 6 Breeze Dark palette
    QPalette pal;
    const QColor windowBg(0x20, 0x23, 0x26);
    const QColor baseBg(0x14, 0x16, 0x18);
    const QColor altBaseBg(0x1d, 0x1f, 0x22);
    const QColor buttonBg(0x2a, 0x2e, 0x32);
    const QColor tooltipBg(0x29, 0x2c, 0x30);
    const QColor textFg(0xef, 0xf0, 0xf1);
    const QColor mutedFg(0x73, 0x78, 0x7d);
    const QColor placeholderFg(0x7f, 0x8c, 0x8d);
    const QColor accent(0x3d, 0xae, 0xe9);
    const QColor highlight(0x1d, 0x99, 0xf3);
    const QColor mid(0x3b, 0x40, 0x45);
    const QColor light(0x4e, 0x51, 0x54);
    const QColor dark(0x11, 0x13, 0x15);

    pal.setColor(QPalette::Window, windowBg);
    pal.setColor(QPalette::WindowText, textFg);
    pal.setColor(QPalette::Base, baseBg);
    pal.setColor(QPalette::AlternateBase, altBaseBg);
    pal.setColor(QPalette::ToolTipBase, tooltipBg);
    pal.setColor(QPalette::ToolTipText, textFg);
    pal.setColor(QPalette::Text, textFg);
    pal.setColor(QPalette::PlaceholderText, placeholderFg);
    pal.setColor(QPalette::Button, buttonBg);
    pal.setColor(QPalette::ButtonText, textFg);
    pal.setColor(QPalette::BrightText, Qt::white);
    pal.setColor(QPalette::Link, accent);
    pal.setColor(QPalette::LinkVisited, QColor(0x9b, 0x59, 0xb6));
    pal.setColor(QPalette::Highlight, highlight);
    pal.setColor(QPalette::HighlightedText, Qt::white);
    pal.setColor(QPalette::Light, light);
    pal.setColor(QPalette::Midlight, QColor(0x36, 0x3a, 0x3e));
    pal.setColor(QPalette::Mid, mid);
    pal.setColor(QPalette::Dark, dark);
    pal.setColor(QPalette::Shadow, QColor(0x0c, 0x0e, 0x10));

    pal.setColor(QPalette::Disabled, QPalette::WindowText, mutedFg);
    pal.setColor(QPalette::Disabled, QPalette::Text, mutedFg);
    pal.setColor(QPalette::Disabled, QPalette::ButtonText, mutedFg);
    pal.setColor(QPalette::Disabled, QPalette::Highlight, mid);
    pal.setColor(QPalette::Disabled, QPalette::HighlightedText, mutedFg);

    app.setPalette(pal);

    // Ensure readable Plasma sizing on high-DPI Android displays
    QFont font = app.font();
    if (font.pointSizeF() > 0.0 && font.pointSizeF() < 10.0) {
        font.setPointSizeF(10.0);
        app.setFont(font);
    }

    static const char *kPlasmaQss = R"QSS(
QWidget {
    color: #eff0f1;
    selection-background-color: #1d99f3;
    selection-color: #ffffff;
}
QMainWindow, QDialog {
    background-color: #202326;
}
QDialog {
    border: 1px solid #3f444a;
}
QLabel {
    background: transparent;
}
QPushButton {
    background-color: #2e3338;
    color: #eff0f1;
    border: 1px solid #484d52;
    border-radius: 6px;
    padding: 6px 14px;
    min-height: 22px;
}
QPushButton:hover {
    background-color: #363c42;
    border-color: #3daee9;
}
QPushButton:pressed {
    background-color: #1e5f87;
    border-color: #3daee9;
}
QPushButton:default {
    background-color: #1d7db8;
    border-color: #3daee9;
    color: #ffffff;
}
QPushButton:default:hover {
    background-color: #2392d6;
}
QPushButton:disabled {
    background-color: #232629;
    color: #73787d;
    border-color: #34383d;
}
QToolButton {
    background-color: transparent;
    color: #eff0f1;
    border: 1px solid transparent;
    border-radius: 5px;
    padding: 4px 6px;
}
QToolButton:hover {
    background-color: rgba(61, 174, 233, 45);
    border-color: rgba(61, 174, 233, 140);
}
QToolButton:pressed, QToolButton:checked {
    background-color: rgba(61, 174, 233, 85);
    border-color: #3daee9;
}
QLineEdit, QTextEdit, QPlainTextEdit, QAbstractSpinBox, QComboBox {
    background-color: #141618;
    color: #eff0f1;
    border: 1px solid #41464b;
    border-radius: 5px;
    padding: 5px 8px;
}
QLineEdit:focus, QTextEdit:focus, QPlainTextEdit:focus, QAbstractSpinBox:focus, QComboBox:focus {
    border-color: #3daee9;
}
QComboBox::drop-down {
    border: none;
    width: 24px;
}
QComboBox QAbstractItemView {
    background-color: #232629;
    border: 1px solid #484d52;
    border-radius: 6px;
    selection-background-color: #1d99f3;
    padding: 4px;
}
QCheckBox, QRadioButton {
    spacing: 8px;
    padding: 3px 2px;
}
QCheckBox::indicator, QRadioButton::indicator {
    width: 18px;
    height: 18px;
}
QGroupBox {
    border: 1px solid #3c4045;
    border-radius: 7px;
    margin-top: 12px;
    padding: 10px 8px 8px 8px;
    background-color: #232629;
}
QGroupBox::title {
    subcontrol-origin: margin;
    subcontrol-position: top left;
    left: 10px;
    padding: 0 5px;
    color: #bdc3c7;
    font-weight: 600;
}
QTabWidget::pane {
    border: 1px solid #3c4045;
    border-radius: 6px;
    background-color: #202326;
    top: -1px;
}
QTabBar::tab {
    background-color: #26292d;
    color: #bdc3c7;
    border: none;
    border-bottom: 2px solid transparent;
    padding: 7px 14px;
    margin-right: 2px;
}
QTabBar::tab:hover {
    color: #eff0f1;
    background-color: #2d3136;
}
QTabBar::tab:selected {
    color: #eff0f1;
    background-color: #202326;
    border-bottom: 2px solid #3daee9;
}
QScrollBar:vertical {
    background: transparent;
    width: 10px;
    margin: 2px;
}
QScrollBar::handle:vertical {
    background: rgba(189, 195, 199, 85);
    border-radius: 4px;
    min-height: 28px;
}
QScrollBar::handle:vertical:hover {
    background: #3daee9;
}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical,
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {
    background: none;
    height: 0px;
}
QScrollBar:horizontal {
    background: transparent;
    height: 10px;
    margin: 2px;
}
QScrollBar::handle:horizontal {
    background: rgba(189, 195, 199, 85);
    border-radius: 4px;
    min-width: 28px;
}
QScrollBar::handle:horizontal:hover {
    background: #3daee9;
}
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal,
QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal {
    background: none;
    width: 0px;
}
QProgressBar {
    background-color: #141618;
    border: 1px solid #3c4045;
    border-radius: 5px;
    text-align: center;
    min-height: 16px;
}
QProgressBar::chunk {
    background-color: #3daee9;
    border-radius: 4px;
}
QSlider::groove:horizontal {
    height: 4px;
    background: #3c4045;
    border-radius: 2px;
}
QSlider::sub-page:horizontal {
    background: #3daee9;
    border-radius: 2px;
}
QSlider::handle:horizontal {
    width: 16px;
    height: 16px;
    margin: -6px 0;
    border-radius: 8px;
    background: #eff0f1;
    border: 2px solid #3daee9;
}
QMenuBar {
    background-color: #1b1e20;
    color: #eff0f1;
    border-bottom: 1px solid #31363b;
}
QMenuBar::item {
    padding: 6px 10px;
    border-radius: 4px;
}
QMenuBar::item:selected {
    background-color: rgba(61, 174, 233, 60);
}
QMenu {
    background-color: #232629;
    border: 1px solid #454a50;
    border-radius: 8px;
    padding: 5px;
}
QMenu::item {
    padding: 7px 22px 7px 14px;
    border-radius: 5px;
}
QMenu::item:selected {
    background-color: #1d99f3;
    color: #ffffff;
}
QMenu::separator {
    height: 1px;
    background: #3c4045;
    margin: 4px 8px;
}
QHeaderView::section {
    background-color: #262a2e;
    color: #bdc3c7;
    border: none;
    border-right: 1px solid #363a3f;
    border-bottom: 1px solid #363a3f;
    padding: 5px 8px;
}
QTreeView, QListView, QTableView {
    background-color: #141618;
    alternate-background-color: #191c1f;
    border: 1px solid #383c41;
    border-radius: 5px;
}
QTreeView::item:selected, QListView::item:selected, QTableView::item:selected {
    background-color: #1d99f3;
    color: #ffffff;
}
QStatusBar {
    background-color: #1b1e20;
    color: #bdc3c7;
    border-top: 1px solid #31363b;
}
QToolTip {
    background-color: #292c30;
    color: #eff0f1;
    border: 1px solid #4d5258;
    border-radius: 5px;
    padding: 5px 8px;
}
QSplitter::handle {
    background-color: #31363b;
}
QSplitter::handle:hover {
    background-color: #3daee9;
}

/* Lightweight Plasma floating window frame for dialogs/popups */
#plasmaPopupOverlay {
    background-color: rgba(12, 14, 18, 155);
}
#plasmaPopupFrame {
    background-color: #202326;
    border: 2px solid #585f67;
    border-radius: 10px;
}
#plasmaTitleBar {
    background-color: #292d32;
    border-top-left-radius: 8px;
    border-top-right-radius: 8px;
    border-bottom: 1px solid #3c4045;
}
#plasmaTitleLabel {
    color: #eff0f1;
    font-weight: 600;
    font-size: 14px;
    background: transparent;
}
#plasmaWinBtn {
    background-color: transparent;
    border: none;
    border-radius: 16px;
    color: #cfd4d8;
    font-size: 15px;
    padding: 0px;
    min-width: 32px;
    max-width: 32px;
    min-height: 32px;
    max-height: 32px;
}
#plasmaWinBtn:hover {
    background-color: rgba(255, 255, 255, 32);
    color: #ffffff;
}
#plasmaCloseBtn {
    background-color: transparent;
    border: none;
    border-radius: 16px;
    color: #cfd4d8;
    font-size: 16px;
    padding: 0px;
    min-width: 32px;
    max-width: 32px;
    min-height: 32px;
    max-height: 32px;
}
#plasmaCloseBtn:hover {
    background-color: #da4453;
    color: #ffffff;
}
#plasmaCloseBtn:pressed {
    background-color: #b0303d;
    color: #ffffff;
}
#plasmaResizeGrip {
    background-color: transparent;
}
)QSS";

    app.setStyleSheet(app.styleSheet() + QString::fromUtf8(kPlasmaQss));
}

class PlasmaWindowFrame;

class PlasmaPopupOverlay : public QWidget
{
public:
    explicit PlasmaPopupOverlay(QWidget *host)
        : QWidget(host)
    {
        setObjectName(QStringLiteral("plasmaPopupOverlay"));
        setAttribute(Qt::WA_StyledBackground, true);
        setAttribute(Qt::WA_NoMousePropagation, true);
        setAutoFillBackground(false);
        setGeometry(host->rect());
        hide();
    }

    void syncGeometry()
    {
        if (QWidget *p = parentWidget()) {
            const QRect r = p->rect();
            if (r.width() > 0 && r.height() > 0 && geometry() != r) {
                setGeometry(r);
            }
        }
    }

    void updateVisibility();
    void bringToFront(PlasmaWindowFrame *frame);
    void syncFrameStates();
    PlasmaWindowFrame *topFrame() const;

    QList<QPointer<PlasmaWindowFrame>> frames;

protected:
    void mousePressEvent(QMouseEvent *event) override
    {
        // Consume clicks on the dimmed backdrop so modal popups don't click through to the canvas.
        event->accept();
    }

    void mouseReleaseEvent(QMouseEvent *event) override
    {
        event->accept();
    }

    void mouseDoubleClickEvent(QMouseEvent *event) override
    {
        event->accept();
    }

    void wheelEvent(QWheelEvent *event) override
    {
        event->accept();
    }
};

class PlasmaTitleBar : public QWidget
{
public:
    PlasmaTitleBar(QWidget *frame, QLabel *titleLabel)
        : QWidget(frame)
        , m_frame(frame)
        , m_titleLabel(titleLabel)
    {
        setObjectName(QStringLiteral("plasmaTitleBar"));
        setAttribute(Qt::WA_StyledBackground, true);
        setFixedHeight(44);
    }

    void setMaximized(bool max) { m_maximized = max; }
    bool isMaximized() const { return m_maximized; }

    QLabel *titleLabel() const { return m_titleLabel; }

protected:
    void mousePressEvent(QMouseEvent *event) override
    {
        if (event->button() == Qt::LeftButton && m_frame) {
            if (QWidget *overlay = m_frame->parentWidget()) {
                m_frame->raise();
                overlay->update();
            }
            if (!m_maximized) {
                m_dragging = true;
                m_dragOffset = event->globalPosition().toPoint() - m_frame->pos();
            }
            event->accept();
            return;
        }
        QWidget::mousePressEvent(event);
    }

    void mouseMoveEvent(QMouseEvent *event) override
    {
        if (m_dragging && m_frame && m_frame->parentWidget()) {
            QPoint next = event->globalPosition().toPoint() - m_dragOffset;
            const QRect bounds = m_frame->parentWidget()->rect();
            const int maxX = qMax(0, bounds.width() - m_frame->width());
            const int maxY = qMax(0, bounds.height() - m_frame->height());
            next.setX(qBound(0, next.x(), maxX));
            next.setY(qBound(0, next.y(), maxY));
            m_frame->move(next);
            event->accept();
            return;
        }
        QWidget::mouseMoveEvent(event);
    }

    void mouseReleaseEvent(QMouseEvent *event) override
    {
        if (m_dragging) {
            m_dragging = false;
            event->accept();
            return;
        }
        QWidget::mouseReleaseEvent(event);
    }

private:
    QPointer<QWidget> m_frame;
    QLabel *m_titleLabel = nullptr;
    bool m_dragging = false;
    bool m_maximized = false;
    QPoint m_dragOffset;
};

class PlasmaWindowFrame : public QWidget
{
public:
    PlasmaWindowFrame(PlasmaPopupOverlay *overlay, QWidget *content)
        : QWidget(overlay)
        , m_overlay(overlay)
        , m_content(content)
    {
        setObjectName(QStringLiteral("plasmaPopupFrame"));
        setAttribute(Qt::WA_StyledBackground, true);

        // No QGraphicsDropShadowEffect: on Android OpenGL ES over QQuickWidget surfaces it
        // allocates a large offscreen software pixmap and can clip the frame to a tiny rect.

        auto *root = new QVBoxLayout(this);
        root->setContentsMargins(2, 2, 2, 2);
        root->setSpacing(0);
        root->setSizeConstraint(QLayout::SetNoConstraint);

        m_isFileDialog = isFilePickerWidget(content);
        auto *titleLabel = new QLabel(resolvedTitle(content, m_isFileDialog));
        titleLabel->setObjectName(QStringLiteral("plasmaTitleLabel"));
        m_titleBar = new PlasmaTitleBar(this, titleLabel);

        auto *barLayout = new QHBoxLayout(m_titleBar);
        barLayout->setContentsMargins(12, 0, 8, 0);
        barLayout->setSpacing(8);

        m_iconLabel = new QLabel(m_titleBar);
        m_iconLabel->setFixedSize(20, 20);
        updateIcon();
        barLayout->addWidget(m_iconLabel);
        barLayout->addWidget(titleLabel, 1);

        m_maxBtn = new QPushButton(QStringLiteral("□"), m_titleBar);
        m_maxBtn->setObjectName(QStringLiteral("plasmaWinBtn"));
        m_maxBtn->setFocusPolicy(Qt::NoFocus);
        connect(m_maxBtn, &QPushButton::clicked, this, [this]() { toggleMaximize(); });
        barLayout->addWidget(m_maxBtn);

        auto *closeBtn = new QPushButton(QStringLiteral("×"), m_titleBar);
        closeBtn->setObjectName(QStringLiteral("plasmaCloseBtn"));
        closeBtn->setFocusPolicy(Qt::NoFocus);
        connect(closeBtn, &QPushButton::clicked, this, [this]() { closePopup(); });
        barLayout->addWidget(closeBtn);

        root->addWidget(m_titleBar);

        m_body = new QWidget(this);
        auto *bodyLayout = new QVBoxLayout(m_body);
        bodyLayout->setContentsMargins(8, 8, 8, 8);
        bodyLayout->setSpacing(0);
        bodyLayout->setSizeConstraint(QLayout::SetNoConstraint);
        root->addWidget(m_body, 1);

        m_grip = new QSizeGrip(this);
        m_grip->setObjectName(QStringLiteral("plasmaResizeGrip"));
        m_grip->setFixedSize(22, 22);

        // Remember original owner/flags/modality so dismissing restores reusable dialogs cleanly
        // and never double-frees stack-allocated dialogs.
        m_origParent = content->parentWidget();
        m_origFlags = content->windowFlags();
        m_origModality = content->windowModality();
        m_origShowModal = content->testAttribute(Qt::WA_ShowModal);

        // Embed the dialog inside the frame body. Clear Qt modality flags on the embedded child
        // so Qt's activeModalWidget() check never blocks sibling titlebar buttons/drag/resize;
        // PlasmaPopupOverlay blocks all clicks outside the active frame (and disables lower frames).
        content->setProperty("_plasma_wm_wrapping", true);
        content->setAttribute(Qt::WA_ShowModal, false);
        content->setWindowModality(Qt::NonModal);
        content->setParent(m_body, Qt::Widget);
        bodyLayout->addWidget(content);
        content->show();
        content->setProperty("_plasma_wm_wrapping", false);

        if (auto *dlg = qobject_cast<QDialog *>(content)) {
            connect(dlg, &QDialog::finished, this, [this](int) {
                QTimer::singleShot(0, this, [this]() { dismissFrame(); });
            });
        }
        connect(content, &QObject::destroyed, this, [this]() { dismissFrame(); });

        placeInitial(overlay->frames.size());
        show();
        overlay->bringToFront(this);
        bodyLayout->activate();
        root->activate();
        positionGrip();

        // Post-layout safety pass: ensures KFileWidget / complex dialogs settle into full geometry
        // with an activated titlebar and body after QEvent::Show returns.
        QTimer::singleShot(0, this, [this]() {
            if (m_dismissed || !m_overlay) {
                return;
            }
            clampToOverlay();
            if (m_body && m_body->layout()) {
                m_body->layout()->activate();
            }
            if (layout()) {
                layout()->activate();
            }
            if (m_titleBar) {
                m_titleBar->updateGeometry();
                m_titleBar->update();
            }
            syncTitle();
            positionGrip();
            if (m_content) {
                QWidget *fw = m_content->focusWidget();
                if (!fw) {
                    fw = m_content.data();
                }
                if (fw && (!QApplication::focusWidget() || !isAncestorOf(QApplication::focusWidget()))) {
                    fw->setFocus(Qt::ActiveWindowFocusReason);
                }
            }
            update();
            qInfo() << "PlasmaPopupWM post-layout:"
                    << "class=" << (m_content ? m_content->metaObject()->className() : "<null>")
                    << "title=" << (m_content ? m_content->windowTitle() : QString())
                    << "fileDlg=" << m_isFileDialog
                    << "overlay=" << m_overlay->rect()
                    << "frame=" << geometry()
                    << "titleBar=" << (m_titleBar ? m_titleBar->geometry() : QRect())
                    << "body=" << (m_body ? m_body->geometry() : QRect())
                    << "content=" << (m_content ? m_content->geometry() : QRect())
                    << "hint=" << (m_content ? m_content->sizeHint() : QSize());
        });
    }

    QWidget *content() const { return m_content.data(); }

    void syncTitle()
    {
        if (!m_content) {
            return;
        }
        if (!m_isFileDialog) {
            m_isFileDialog = isFilePickerWidget(m_content.data());
        }
        m_titleBar->titleLabel()->setText(resolvedTitle(m_content.data(), m_isFileDialog));
        updateIcon();
    }

    void closePopup()
    {
        qInfo() << "PlasmaPopupWM closePopup:"
                << (m_content ? m_content->metaObject()->className() : "<null>");
        if (!m_content) {
            dismissFrame();
            return;
        }
        if (auto *dlg = qobject_cast<QDialog *>(m_content.data())) {
            dlg->reject();
        } else {
            m_content->close();
        }
    }

    void toggleMaximize()
    {
        if (!m_overlay) {
            return;
        }
        m_overlay->syncGeometry();
        const QRect bounds = m_overlay->rect().adjusted(8, 8, -8, -8);
        if (!m_titleBar->isMaximized()) {
            m_restoreRect = geometry();
            m_titleBar->setMaximized(true);
            m_maxBtn->setText(QStringLiteral("❐"));
            setGeometry(bounds);
            if (m_grip) {
                m_grip->hide();
            }
        } else {
            m_titleBar->setMaximized(false);
            m_maxBtn->setText(QStringLiteral("□"));
            if (m_restoreRect.isValid()) {
                setGeometry(m_restoreRect);
                clampToOverlay();
            } else {
                placeInitial(0);
            }
            if (m_grip) {
                m_grip->show();
            }
        }
        if (layout()) {
            layout()->activate();
        }
        positionGrip();
        update();
        qInfo() << "PlasmaPopupWM toggleMaximize: max=" << m_titleBar->isMaximized()
                << "frame=" << geometry() << "bounds=" << bounds;
    }

    void clampToOverlay()
    {
        if (!m_overlay) {
            return;
        }
        const QRect bounds = m_overlay->rect().adjusted(6, 6, -6, -6);
        if (bounds.width() < 240 || bounds.height() < 180) {
            return;
        }
        const int minW = qMin(360, bounds.width());
        const int minH = qMin(240, bounds.height());
        setMinimumSize(minW, minH);
        if (m_titleBar->isMaximized()) {
            setGeometry(bounds);
            positionGrip();
            return;
        }
        int w = qBound(minW, width(), bounds.width());
        int h = qBound(minH, height(), bounds.height());
        int x = qBound(bounds.left(), this->x(), qMax(bounds.left(), bounds.right() - w + 1));
        int y = qBound(bounds.top(), this->y(), qMax(bounds.top(), bounds.bottom() - h + 1));
        setGeometry(x, y, w, h);
        positionGrip();
    }

    void dismissFrame()
    {
        if (m_dismissed) {
            return;
        }
        m_dismissed = true;
        qInfo() << "PlasmaPopupWM dismissFrame:"
                << (m_content ? m_content->metaObject()->className() : "<null>");
        hide();
        if (m_content) {
            // Detach before the frame deletes m_body so caller-owned dialogs are never double-freed
            // and reusable dialog instances can be framed again on their next show().
            m_content->setProperty("_plasma_wm_wrapping", true);
            m_content->hide();
            m_content->setParent(m_origParent.data(), m_origFlags);
            m_content->setWindowModality(m_origModality);
            m_content->setAttribute(Qt::WA_ShowModal, m_origShowModal);
            m_content->setProperty("_plasma_wm_wrapped", false);
            m_content->setProperty("_plasma_wm_wrapping", false);
        }
        if (m_overlay) {
            m_overlay->frames.removeAll(this);
            m_overlay->updateVisibility();
        }
        deleteLater();
    }

protected:
    void resizeEvent(QResizeEvent *event) override
    {
        QWidget::resizeEvent(event);
        positionGrip();
    }

    void mousePressEvent(QMouseEvent *event) override
    {
        if (m_overlay) {
            m_overlay->bringToFront(this);
        }
        QWidget::mousePressEvent(event);
    }

private:
    static bool isFilePickerWidget(QWidget *w)
    {
        if (!w) {
            return false;
        }
        if (w->inherits("QFileDialog") || w->inherits("KFileWidget")) {
            return true;
        }
        const auto children = w->findChildren<QWidget *>();
        for (QWidget *c : children) {
            if (c && c->inherits("KFileWidget")) {
                return true;
            }
        }
        return false;
    }

    static QString resolvedTitle(QWidget *w, bool isFileDlg)
    {
        const QString t = w ? w->windowTitle() : QString();
        if (!t.isEmpty()) {
            return t;
        }
        return isFileDlg ? QStringLiteral("Add Clip") : QStringLiteral("Kdenlive");
    }

    void positionGrip()
    {
        if (!m_grip) {
            return;
        }
        m_grip->move(width() - m_grip->width() - 3, height() - m_grip->height() - 3);
        m_grip->raise();
    }

    void updateIcon()
    {
        if (!m_iconLabel) {
            return;
        }
        QIcon icon = m_content ? m_content->windowIcon() : QIcon();
        if (icon.isNull()) {
            icon = qApp->windowIcon();
        }
        if (!icon.isNull()) {
            m_iconLabel->setPixmap(icon.pixmap(18, 18));
            m_iconLabel->show();
        } else {
            m_iconLabel->hide();
        }
    }

    void placeInitial(int cascadeIndex)
    {
        if (!m_overlay) {
            return;
        }
        m_overlay->syncGeometry();
        const QRect bounds = m_overlay->rect().adjusted(12, 12, -12, -12);
        const int maxW = qMax(360, int(bounds.width() * 0.92));
        const int maxH = qMax(240, int(bounds.height() * 0.90));
        const int minW = qMin(360, maxW);
        const int minH = qMin(240, maxH);
        setMinimumSize(minW, minH);

        int w = minW;
        int h = minH;
        if (m_isFileDialog) {
            // Spacious tablet layout for KFileWidget / QFileDialog browsing.
            w = qBound(minW, int(bounds.width() * 0.88), maxW);
            h = qBound(minH, int(bounds.height() * 0.86), maxH);
        } else {
            QSize hint = m_content ? m_content->sizeHint() : QSize(640, 420);
            if (hint.width() < 120 || hint.height() < 80) {
                hint = QSize(640, 420);
            }
            if (m_content && m_content->width() > hint.width() && m_content->width() < bounds.width()) {
                hint.setWidth(m_content->width());
            }
            if (m_content && m_content->height() > hint.height() && m_content->height() < bounds.height()) {
                hint.setHeight(m_content->height());
            }
            // Account for titlebar + body margins
            const QSize desired(hint.width() + 24, hint.height() + 68);
            w = qBound(minW, desired.width(), maxW);
            h = qBound(minH, desired.height(), maxH);
        }
        const int offset = (cascadeIndex % 5) * 24;
        const int x = qBound(bounds.left(), bounds.left() + (bounds.width() - w) / 2 + offset, qMax(bounds.left(), bounds.right() - w + 1));
        const int y = qBound(bounds.top(), bounds.top() + (bounds.height() - h) / 2 + offset, qMax(bounds.top(), bounds.bottom() - h + 1));
        setGeometry(x, y, w, h);
    }

    QPointer<PlasmaPopupOverlay> m_overlay;
    QPointer<QWidget> m_content;
    QPointer<QWidget> m_origParent;
    Qt::WindowFlags m_origFlags;
    Qt::WindowModality m_origModality = Qt::NonModal;
    bool m_origShowModal = false;
    bool m_isFileDialog = false;
    PlasmaTitleBar *m_titleBar = nullptr;
    QLabel *m_iconLabel = nullptr;
    QPushButton *m_maxBtn = nullptr;
    QWidget *m_body = nullptr;
    QSizeGrip *m_grip = nullptr;
    QRect m_restoreRect;
    bool m_dismissed = false;
};

inline void PlasmaPopupOverlay::updateVisibility()
{
    frames.removeAll(nullptr);
    if (frames.isEmpty()) {
        hide();
    } else {
        syncGeometry();
        show();
        raise();
        syncFrameStates();
    }
}

inline void PlasmaPopupOverlay::bringToFront(PlasmaWindowFrame *frame)
{
    if (!frame) {
        return;
    }
    frames.removeAll(nullptr);
    frames.removeAll(frame);
    frames.append(frame);
    syncGeometry();
    show();
    raise();
    frame->raise();
    syncFrameStates();
}

inline void PlasmaPopupOverlay::syncFrameStates()
{
    PlasmaWindowFrame *top = topFrame();
    for (const auto &f : frames) {
        if (f) {
            f->setEnabled(f.data() == top);
        }
    }
}

inline PlasmaWindowFrame *PlasmaPopupOverlay::topFrame() const
{
    for (int i = frames.size() - 1; i >= 0; --i) {
        if (frames[i] && frames[i]->isVisible()) {
            return frames[i].data();
        }
    }
    return nullptr;
}

class PlasmaPopupWM : public QObject
{
public:
    explicit PlasmaPopupWM(QObject *parent = nullptr)
        : QObject(parent)
    {
    }

protected:
    bool eventFilter(QObject *watched, QEvent *event) override
    {
        QWidget *w = qobject_cast<QWidget *>(watched);
        if (!w) {
            return QObject::eventFilter(watched, event);
        }

        if (event->type() == QEvent::Resize && qobject_cast<QMainWindow *>(w)) {
            if (PlasmaPopupOverlay *overlay = m_overlays.value(w).data()) {
                overlay->syncGeometry();
                for (const auto &f : overlay->frames) {
                    if (f) {
                        f->clampToOverlay();
                    }
                }
            }
        } else if (event->type() == QEvent::Shortcut) {
            PlasmaWindowFrame *top = activeTopFrame();
            if (top && !QApplication::activePopupWidget() && w != top && !top->isAncestorOf(w)) {
                return true;
            }
        } else if (event->type() == QEvent::ShortcutOverride) {
            auto *ke = static_cast<QKeyEvent *>(event);
            if ((ke->key() == Qt::Key_Escape || ke->key() == Qt::Key_Back) && !QApplication::activePopupWidget()) {
                if (hasVisibleFrame()) {
                    ke->accept();
                    return true;
                }
            }
        } else if (event->type() == QEvent::KeyPress) {
            auto *ke = static_cast<QKeyEvent *>(event);
            PlasmaWindowFrame *top = activeTopFrame();
            if ((ke->key() == Qt::Key_Escape || ke->key() == Qt::Key_Back) && !QApplication::activePopupWidget() && top) {
                if (ke->key() == Qt::Key_Back) {
                    m_swallowNextBackRelease = true;
                }
                top->closePopup();
                return true;
            }
            // Prevent keyboard shortcuts/text from leaking into MainWindow behind a modal frame.
            if (top && !QApplication::activePopupWidget() && w != top && !top->isAncestorOf(w)) {
                return true;
            }
        } else if (event->type() == QEvent::KeyRelease) {
            auto *ke = static_cast<QKeyEvent *>(event);
            if (ke->key() == Qt::Key_Back && m_swallowNextBackRelease) {
                m_swallowNextBackRelease = false;
                return true;
            }
        } else if (event->type() == QEvent::WindowTitleChange || event->type() == QEvent::WindowIconChange) {
            if (PlasmaWindowFrame *frame = m_frames.value(w).data()) {
                frame->syncTitle();
            }
        } else if (event->type() == QEvent::Hide || event->type() == QEvent::Close) {
            if (!w->property("_plasma_wm_wrapping").toBool()) {
                if (PlasmaWindowFrame *frame = m_frames.take(w).data()) {
                    frame->dismissFrame();
                }
            }
        } else if (event->type() == QEvent::Show) {
            if (auto *mw = qobject_cast<QMainWindow *>(w)) {
                if (mw->isWindow() && !(mw->windowState() & Qt::WindowFullScreen)) {
                    mw->setWindowState(mw->windowState() | Qt::WindowFullScreen);
                    qInfo() << "PlasmaPopupWM setWindowFullScreen on" << mw->metaObject()->className()
                            << "size=" << mw->size()
                            << "screen=" << (QApplication::primaryScreen() ? QApplication::primaryScreen()->geometry() : QRect());
                }
            }
            maybeManage(w);
        }

        return QObject::eventFilter(watched, event);
    }

private:
    PlasmaWindowFrame *activeTopFrame() const
    {
        for (auto it = m_overlays.begin(); it != m_overlays.end(); ++it) {
            if (PlasmaPopupOverlay *overlay = it.value().data()) {
                if (PlasmaWindowFrame *top = overlay->topFrame()) {
                    return top;
                }
            }
        }
        return nullptr;
    }

    bool hasVisibleFrame() const
    {
        return activeTopFrame() != nullptr;
    }

    QMainWindow *findVisibleMainWindow() const
    {
        // Prefer the largest visible QMainWindow so helper dock/tool main windows never hijack overlays.
        QMainWindow *best = nullptr;
        qint64 bestArea = -1;
        for (QWidget *tlw : QApplication::topLevelWidgets()) {
            if (auto *mw = qobject_cast<QMainWindow *>(tlw)) {
                if (!mw->isVisible()) {
                    continue;
                }
                const qint64 area = qint64(mw->width()) * qint64(mw->height());
                if (area > bestArea) {
                    best = mw;
                    bestArea = area;
                }
            }
        }
        if (best) {
            return best;
        }
        if (auto *mw = qobject_cast<QMainWindow *>(QApplication::activeWindow())) {
            if (mw->isVisible()) {
                return mw;
            }
        }
        return nullptr;
    }

    PlasmaPopupOverlay *overlayFor(QMainWindow *mw)
    {
        if (PlasmaPopupOverlay *existing = m_overlays.value(mw).data()) {
            return existing;
        }
        auto *overlay = new PlasmaPopupOverlay(mw);
        m_overlays.insert(mw, overlay);
        connect(mw, &QObject::destroyed, this, [this, mw]() { m_overlays.remove(mw); });
        return overlay;
    }

    void maybeManage(QWidget *w)
    {
        if (!w->isWindow() || w->property("_plasma_wm_wrapping").toBool() || w->property("_plasma_wm_wrapped").toBool()) {
            return;
        }
        if (qobject_cast<QMainWindow *>(w) || qobject_cast<QSplashScreen *>(w)) {
            return;
        }
        const Qt::WindowType type = w->windowType();
        if (type == Qt::Popup || type == Qt::ToolTip || type == Qt::SplashScreen || type == Qt::SubWindow) {
            return;
        }
        const bool isManagedType = (qobject_cast<QDialog *>(w) != nullptr) || type == Qt::Dialog || type == Qt::Tool;
        if (!isManagedType) {
            return;
        }
        // Let Android's native DocumentsUI picker handle native QFileDialogs without wrapping an empty Qt shell behind it.
        if (auto *fd = qobject_cast<QFileDialog *>(w)) {
            if (!fd->testOption(QFileDialog::DontUseNativeDialog)) {
                qInfo() << "PlasmaPopupWM skipping native QFileDialog";
                return;
            }
        }

        w->setProperty("_plasma_wm_wrapped", true);
        if (QMainWindow *mw = findVisibleMainWindow()) {
            PlasmaPopupOverlay *overlay = overlayFor(mw);
            auto *frame = new PlasmaWindowFrame(overlay, w);
            m_frames.insert(w, frame);
            connect(w, &QObject::destroyed, this, [this, w]() { m_frames.remove(w); });
            qInfo() << "PlasmaPopupWM managed:"
                    << "class=" << w->metaObject()->className()
                    << "title=" << w->windowTitle()
                    << "type=" << int(type)
                    << "mw=" << mw->metaObject()->className() << mw->size()
                    << "overlay=" << overlay->rect()
                    << "frame=" << frame->geometry()
                    << "hint=" << w->sizeHint();
        } else {
            // Pre-MainWindow popup (e.g. Welcome / First-run Wizard shown alongside Splash):
            // size it cleanly instead of letting Android stretch it full-screen.
            if (QScreen *screen = QApplication::primaryScreen()) {
                const QRect avail = screen->availableGeometry();
                const QSize hint = w->sizeHint();
                const int wPx = qBound(qMin(420, avail.width() - 32), hint.width() + 24, int(avail.width() * 0.82));
                const int hPx = qBound(qMin(300, avail.height() - 32), hint.height() + 24, int(avail.height() * 0.84));
                w->resize(wPx, hPx);
                w->move(avail.left() + (avail.width() - wPx) / 2, avail.top() + (avail.height() - hPx) / 2);
                qInfo() << "PlasmaPopupWM pre-MainWindow:"
                        << "class=" << w->metaObject()->className()
                        << "title=" << w->windowTitle()
                        << "geom=" << w->geometry()
                        << "avail=" << avail;
            }
        }
    }

    QHash<QWidget *, QPointer<PlasmaPopupOverlay>> m_overlays;
    QHash<QWidget *, QPointer<PlasmaWindowFrame>> m_frames;
    bool m_swallowNextBackRelease = false;
};

inline void setupPlasmaAndPopupWM(QApplication &app)
{
    applyPlasmaBreezeDark(app);
    auto *wm = new PlasmaPopupWM(&app);
    app.installEventFilter(wm);
}

} // namespace kdenlive_android
