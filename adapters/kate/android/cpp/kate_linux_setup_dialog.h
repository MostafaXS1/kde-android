#pragma once

#include <QDialog>
#include <QJsonObject>
#include <QString>

class QCheckBox;
class QComboBox;
class QLabel;
class QLineEdit;
class QPlainTextEdit;
class QProgressBar;
class QPushButton;
class QRadioButton;
class QTabWidget;
class QTimer;

/**
 * Kate Linux Backend Setup dialog (Termux + PRoot integration).
 * Accessible on first run and from the "Linux Setup" toolbar button / Settings menu.
 */
class KateLinuxSetupDialog : public QDialog
{
    Q_OBJECT

public:
    explicit KateLinuxSetupDialog(QWidget *parent = nullptr, bool firstRun = false);
    ~KateLinuxSetupDialog() override;
    void reject() override;

private Q_SLOTS:
    void refreshStatus();

private:
    void buildUi(bool firstRun);
    void applyStatus(const QJsonObject &root);
    void updateDistroPreview();
    void updateBackendSelectionUi();
    void runQuickCommand();

    bool m_firstRun = false;
    bool m_closedMarked = false;
    bool m_initializing = true;
    QString m_lastProotLog;

    QLabel *m_firstRunBanner = nullptr;
    QTabWidget *m_tabs = nullptr;

    // Backend & Termux tab
    QRadioButton *m_backendNone = nullptr;
    QRadioButton *m_backendTermux = nullptr;
    QRadioButton *m_backendProot = nullptr;
    QLabel *m_termuxSummary = nullptr;
    QLabel *m_termuxDetail = nullptr;
    QLineEdit *m_setupCommandEdit = nullptr;
    QPushButton *m_btnCopyCommand = nullptr;
    QPushButton *m_btnInstallTermux = nullptr;
    QPushButton *m_btnGrantRunCmd = nullptr;
    QPushButton *m_btnPasteTermux = nullptr;
    QPushButton *m_btnAllowFiles = nullptr;
    QPushButton *m_btnRecheck = nullptr;

    // PRoot tab
    QLabel *m_prootAbiLabel = nullptr;
    QComboBox *m_distroCombo = nullptr;
    QLabel *m_distroDescLabel = nullptr;
    QPushButton *m_btnUseDistro = nullptr;
    QPushButton *m_btnInstallDistro = nullptr;
    QPushButton *m_btnVerifyDistro = nullptr;
    QPushButton *m_btnDeleteDistro = nullptr;
    QProgressBar *m_prootProgress = nullptr;
    QLabel *m_prootPhase = nullptr;
    QPlainTextEdit *m_prootLog = nullptr;

    // Tools & Shell tab
    QLabel *m_toolsBackendLabel = nullptr;
    QPushButton *m_btnOpenShell = nullptr;
    QLineEdit *m_cmdInput = nullptr;
    QPushButton *m_btnRunCmd = nullptr;
    QPlainTextEdit *m_cmdOutput = nullptr;

    QCheckBox *m_neverAskBox = nullptr;
    QPushButton *m_btnClose = nullptr;
    QTimer *m_pollTimer = nullptr;
};
