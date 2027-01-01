#include "kate_linux_setup_dialog.h"
#include "kate_android_bridge.h"

#include <QCheckBox>
#include <QClipboard>
#include <QComboBox>
#include <QDialogButtonBox>
#include <QDir>
#include <QFontDatabase>
#include <QFormLayout>
#include <QGuiApplication>
#include <QGroupBox>
#include <QHBoxLayout>
#include <QIcon>
#include <QJsonArray>
#include <QJsonDocument>
#include <QJsonObject>
#include <QLabel>
#include <QLineEdit>
#include <QPlainTextEdit>
#include <QProcess>
#include <QProgressBar>
#include <QPushButton>
#include <QRadioButton>
#include <QScrollBar>
#include <QTabWidget>
#include <QTimer>
#include <QVBoxLayout>

KateLinuxSetupDialog::KateLinuxSetupDialog(QWidget *parent, bool firstRun)
    : QDialog(parent)
    , m_firstRun(firstRun)
{
    m_initializing = true;
    setWindowTitle(QStringLiteral("Linux Setup — Termux & PRoot"));
    setMinimumWidth(520);
    buildUi(firstRun);
    m_initializing = false;

    m_pollTimer = new QTimer(this);
    m_pollTimer->setInterval(400);
    connect(m_pollTimer, &QTimer::timeout, this, &KateLinuxSetupDialog::refreshStatus);
    m_pollTimer->start();

    refreshStatus();
}

KateLinuxSetupDialog::~KateLinuxSetupDialog()
{
    if (m_pollTimer) {
        m_pollTimer->stop();
    }
}

void KateLinuxSetupDialog::buildUi(bool firstRun)
{
    auto *root = new QVBoxLayout(this);
    root->setContentsMargins(14, 14, 14, 12);
    root->setSpacing(10);

    if (firstRun) {
        m_firstRunBanner = new QLabel(
            QStringLiteral("<b>Welcome to Kate on Android!</b><br>"
                           "Use the editor immediately with local files, or set up a Linux backend for "
                           "<tt>git</tt>, compilers, build tools, formatters, and LSP servers:<br>"
                           "• <b>Termux</b> (uses <tt>com.termux</tt> and <tt>RUN_COMMAND</tt>) &nbsp;• "
                           "<b>PRoot</b> (self-contained Debian/Ubuntu/Alpine/Fedora/Arch container inside Kate, "
                           "no Termux required)."),
            this);
        m_firstRunBanner->setWordWrap(true);
        m_firstRunBanner->setStyleSheet(QStringLiteral(
            "QLabel { background-color: #232c38; border: 1px solid #3daee9; border-radius: 6px; "
            "padding: 10px; color: #eff0f1; }"));
        root->addWidget(m_firstRunBanner);
    }

    m_tabs = new QTabWidget(this);
    root->addWidget(m_tabs, 1);

    // ------------------------------------------------------------------
    // Tab 1: Backend & Termux
    // ------------------------------------------------------------------
    auto *termuxPage = new QWidget(m_tabs);
    auto *t1 = new QVBoxLayout(termuxPage);
    t1->setContentsMargins(10, 10, 10, 10);
    t1->setSpacing(8);

    auto *backendGroup = new QGroupBox(QStringLiteral("Active Linux Backend"), termuxPage);
    auto *bgLayout = new QVBoxLayout(backendGroup);
    bgLayout->setSpacing(6);
    m_backendNone = new QRadioButton(QStringLiteral("Local Android only (no Linux backend; editor & file tree work locally)"), backendGroup);
    m_backendTermux = new QRadioButton(QStringLiteral("Termux (com.termux + RUN_COMMAND)"), backendGroup);
    m_backendProot = new QRadioButton(QStringLiteral("PRoot Container (built-in rootfs, no Termux needed)"), backendGroup);
    bgLayout->addWidget(m_backendNone);
    bgLayout->addWidget(m_backendTermux);
    bgLayout->addWidget(m_backendProot);

    connect(m_backendNone, &QRadioButton::clicked, this, [this]() {
        if (!m_initializing) {
            kate_android::handleAction(QStringLiteral("backend:none"));
            refreshStatus();
        }
    });
    connect(m_backendTermux, &QRadioButton::clicked, this, [this]() {
        if (!m_initializing) {
            kate_android::handleAction(QStringLiteral("backend:termux"));
            refreshStatus();
        }
    });
    connect(m_backendProot, &QRadioButton::clicked, this, [this]() {
        if (!m_initializing) {
            const QString id = m_distroCombo->currentData().toString();
            if (!id.isEmpty()) {
                kate_android::handleAction(QStringLiteral("backend:proot:") + id);
                refreshStatus();
            }
        }
    });
    t1->addWidget(backendGroup);

    auto *termuxGroup = new QGroupBox(QStringLiteral("Termux Setup (pinned v0.118.3 with SHA-256 verification)"), termuxPage);
    auto *tx = new QVBoxLayout(termuxGroup);
    tx->setSpacing(6);
    m_termuxSummary = new QLabel(QStringLiteral("Checking Termux status…"), termuxGroup);
    m_termuxSummary->setWordWrap(true);
    m_termuxDetail = new QLabel(QString(), termuxGroup);
    m_termuxDetail->setWordWrap(true);
    m_termuxDetail->setStyleSheet(QStringLiteral("color: #9ba3aa; font-size: 12px;"));
    tx->addWidget(m_termuxSummary);
    tx->addWidget(m_termuxDetail);

    auto *cmdRow = new QHBoxLayout();
    auto *cmdLabel = new QLabel(QStringLiteral("One-line Termux setup command:"), termuxGroup);
    cmdRow->addWidget(cmdLabel);
    tx->addLayout(cmdRow);

    auto *cmdEditRow = new QHBoxLayout();
    m_setupCommandEdit = new QLineEdit(termuxGroup);
    m_setupCommandEdit->setReadOnly(true);
    m_setupCommandEdit->setPlaceholderText(QStringLiteral("termux-setup-storage; ... allow-external-apps=true ...; termux-reload-settings"));
    m_btnCopyCommand = new QPushButton(QStringLiteral("Copy"), termuxGroup);
    m_btnCopyCommand->setFocusPolicy(Qt::NoFocus);
    connect(m_btnCopyCommand, &QPushButton::clicked, this, [this]() {
        const QString cmd = m_setupCommandEdit->text().trimmed();
        if (!cmd.isEmpty()) {
            QGuiApplication::clipboard()->setText(cmd);
        }
    });
    cmdEditRow->addWidget(m_setupCommandEdit, 1);
    cmdEditRow->addWidget(m_btnCopyCommand);
    tx->addLayout(cmdEditRow);

    auto *btnRow1 = new QHBoxLayout();
    m_btnInstallTermux = new QPushButton(QStringLiteral("Install Termux v0.118.3"), termuxGroup);
    m_btnInstallTermux->setIcon(QIcon::fromTheme(QStringLiteral("system-software-install")));
    m_btnGrantRunCmd = new QPushButton(QStringLiteral("Grant RUN_COMMAND"), termuxGroup);
    m_btnPasteTermux = new QPushButton(QStringLiteral("Copy & Open Termux"), termuxGroup);
    btnRow1->addWidget(m_btnInstallTermux);
    btnRow1->addWidget(m_btnGrantRunCmd);
    btnRow1->addWidget(m_btnPasteTermux);
    tx->addLayout(btnRow1);

    auto *btnRow2 = new QHBoxLayout();
    m_btnAllowFiles = new QPushButton(QStringLiteral("Allow All Files Access"), termuxGroup);
    m_btnRecheck = new QPushButton(QStringLiteral("Re-check Termux"), termuxGroup);
    m_btnRecheck->setIcon(QIcon::fromTheme(QStringLiteral("view-refresh")));
    btnRow2->addWidget(m_btnAllowFiles);
    btnRow2->addWidget(m_btnRecheck);
    tx->addLayout(btnRow2);

    connect(m_btnInstallTermux, &QPushButton::clicked, this, [this]() {
        kate_android::handleAction(QStringLiteral("termux:install"));
        refreshStatus();
    });
    connect(m_btnGrantRunCmd, &QPushButton::clicked, this, [this]() {
        kate_android::handleAction(QStringLiteral("termux:allow"));
        refreshStatus();
    });
    connect(m_btnPasteTermux, &QPushButton::clicked, this, [this]() {
        QGuiApplication::clipboard()->setText(m_setupCommandEdit->text());
        kate_android::handleAction(QStringLiteral("termux:paste"));
    });
    connect(m_btnAllowFiles, &QPushButton::clicked, this, []() {
        kate_android::handleAction(QStringLiteral("termux:files"));
    });
    connect(m_btnRecheck, &QPushButton::clicked, this, [this]() {
        kate_android::handleAction(QStringLiteral("termux:recheck"));
        refreshStatus();
    });

    t1->addWidget(termuxGroup);
    t1->addStretch(1);
    m_tabs->addTab(termuxPage, QStringLiteral("Backend & Termux"));

    // ------------------------------------------------------------------
    // Tab 2: PRoot Container
    // ------------------------------------------------------------------
    auto *prootPage = new QWidget(m_tabs);
    auto *t2 = new QVBoxLayout(prootPage);
    t2->setContentsMargins(10, 10, 10, 10);
    t2->setSpacing(8);

    m_prootAbiLabel = new QLabel(QStringLiteral("In-app proot Linux container (SHA-256 verified rootfs)."), prootPage);
    m_prootAbiLabel->setWordWrap(true);
    t2->addWidget(m_prootAbiLabel);

    auto *distroRow = new QHBoxLayout();
    auto *distroLbl = new QLabel(QStringLiteral("Distribution:"), prootPage);
    m_distroCombo = new QComboBox(prootPage);
    connect(m_distroCombo, QOverload<int>::of(&QComboBox::currentIndexChanged), this, [this](int) {
        updateDistroPreview();
    });
    distroRow->addWidget(distroLbl);
    distroRow->addWidget(m_distroCombo, 1);
    t2->addLayout(distroRow);

    m_distroDescLabel = new QLabel(QString(), prootPage);
    m_distroDescLabel->setWordWrap(true);
    m_distroDescLabel->setStyleSheet(QStringLiteral("color: #b8c0c8; font-size: 12px;"));
    t2->addWidget(m_distroDescLabel);

    auto *prootBtns = new QHBoxLayout();
    m_btnUseDistro = new QPushButton(QStringLiteral("Use Backend"), prootPage);
    m_btnInstallDistro = new QPushButton(QStringLiteral("Install / Reinstall"), prootPage);
    m_btnInstallDistro->setIcon(QIcon::fromTheme(QStringLiteral("system-software-install")));
    m_btnVerifyDistro = new QPushButton(QStringLiteral("Verify"), prootPage);
    m_btnDeleteDistro = new QPushButton(QStringLiteral("Delete"), prootPage);
    prootBtns->addWidget(m_btnUseDistro);
    prootBtns->addWidget(m_btnInstallDistro);
    prootBtns->addWidget(m_btnVerifyDistro);
    prootBtns->addWidget(m_btnDeleteDistro);
    t2->addLayout(prootBtns);

    connect(m_btnUseDistro, &QPushButton::clicked, this, [this]() {
        const QString id = m_distroCombo->currentData().toString();
        if (!id.isEmpty()) {
            kate_android::handleAction(QStringLiteral("backend:proot:") + id);
            refreshStatus();
        }
    });
    connect(m_btnInstallDistro, &QPushButton::clicked, this, [this]() {
        const QString id = m_distroCombo->currentData().toString();
        if (!id.isEmpty()) {
            kate_android::handleAction(QStringLiteral("proot:reinstall:") + id);
            refreshStatus();
        }
    });
    connect(m_btnVerifyDistro, &QPushButton::clicked, this, [this]() {
        const QString id = m_distroCombo->currentData().toString();
        if (!id.isEmpty()) {
            kate_android::handleAction(QStringLiteral("proot:verify:") + id);
            refreshStatus();
        }
    });
    connect(m_btnDeleteDistro, &QPushButton::clicked, this, [this]() {
        const QString id = m_distroCombo->currentData().toString();
        if (!id.isEmpty()) {
            kate_android::handleAction(QStringLiteral("proot:delete:") + id);
            refreshStatus();
        }
    });

    m_prootProgress = new QProgressBar(prootPage);
    m_prootProgress->setRange(0, 100);
    m_prootProgress->setValue(0);
    t2->addWidget(m_prootProgress);

    m_prootPhase = new QLabel(QStringLiteral("Idle"), prootPage);
    t2->addWidget(m_prootPhase);

    m_prootLog = new QPlainTextEdit(prootPage);
    m_prootLog->setReadOnly(true);
    m_prootLog->setFont(QFontDatabase::systemFont(QFontDatabase::FixedFont));
    m_prootLog->setPlaceholderText(QStringLiteral("PRoot installer log output will appear here..."));
    m_prootLog->setMaximumBlockCount(800);
    t2->addWidget(m_prootLog, 1);

    m_tabs->addTab(prootPage, QStringLiteral("PRoot Container"));

    // ------------------------------------------------------------------
    // Tab 3: Tools & Shell
    // ------------------------------------------------------------------
    auto *toolsPage = new QWidget(m_tabs);
    auto *t3 = new QVBoxLayout(toolsPage);
    t3->setContentsMargins(10, 10, 10, 10);
    t3->setSpacing(8);

    m_toolsBackendLabel = new QLabel(QStringLiteral("Active backend: none"), toolsPage);
    m_toolsBackendLabel->setWordWrap(true);
    t3->addWidget(m_toolsBackendLabel);

    auto *shellRow = new QHBoxLayout();
    m_btnOpenShell = new QPushButton(QStringLiteral("Open Termux Shell"), toolsPage);
    m_btnOpenShell->setIcon(QIcon::fromTheme(QStringLiteral("utilities-terminal")));
    connect(m_btnOpenShell, &QPushButton::clicked, this, []() {
        kate_android::openTermuxShell();
    });
    shellRow->addWidget(m_btnOpenShell);
    shellRow->addStretch(1);
    t3->addLayout(shellRow);

    auto *cmdRunLabel = new QLabel(
        QStringLiteral("Test / run a command through the active backend (routed via TermuxBroker or PRoot):"),
        toolsPage);
    cmdRunLabel->setWordWrap(true);
    t3->addWidget(cmdRunLabel);

    auto *runRow = new QHBoxLayout();
    m_cmdInput = new QLineEdit(QStringLiteral("git --version"), toolsPage);
    m_btnRunCmd = new QPushButton(QStringLiteral("Run"), toolsPage);
    m_btnRunCmd->setIcon(QIcon::fromTheme(QStringLiteral("media-playback-start")));
    runRow->addWidget(m_cmdInput, 1);
    runRow->addWidget(m_btnRunCmd);
    t3->addLayout(runRow);

    connect(m_cmdInput, &QLineEdit::returnPressed, this, &KateLinuxSetupDialog::runQuickCommand);
    connect(m_btnRunCmd, &QPushButton::clicked, this, &KateLinuxSetupDialog::runQuickCommand);

    m_cmdOutput = new QPlainTextEdit(toolsPage);
    m_cmdOutput->setReadOnly(true);
    m_cmdOutput->setFont(QFontDatabase::systemFont(QFontDatabase::FixedFont));
    m_cmdOutput->setPlaceholderText(QStringLiteral("Command stdout / stderr will appear here..."));
    m_cmdOutput->setMaximumBlockCount(500);
    t3->addWidget(m_cmdOutput, 1);

    m_tabs->addTab(toolsPage, QStringLiteral("Tools & Shell"));

    // ------------------------------------------------------------------
    // Footer row
    // ------------------------------------------------------------------
    auto *footer = new QHBoxLayout();
    m_neverAskBox = new QCheckBox(QStringLiteral("Don't show Linux Setup on launch"), this);
    footer->addWidget(m_neverAskBox);
    footer->addStretch(1);
    m_btnClose = new QPushButton(QStringLiteral("Close"), this);
    m_btnClose->setDefault(true);
    connect(m_btnClose, &QPushButton::clicked, this, [this]() {
        m_closedMarked = true;
        if (m_neverAskBox && m_neverAskBox->isChecked()) {
            kate_android::handleAction(QStringLiteral("never_ask"));
        } else {
            kate_android::handleAction(QStringLiteral("mark_first_run_shown"));
        }
        accept();
    });
    footer->addWidget(m_btnClose);
    root->addLayout(footer);

    resize(620, 580);
}

void KateLinuxSetupDialog::reject()
{
    if (!m_closedMarked) {
        m_closedMarked = true;
        kate_android::handleAction(QStringLiteral("mark_first_run_shown"));
    }
    QDialog::reject();
}

void KateLinuxSetupDialog::updateDistroPreview()
{
    const QString id = m_distroCombo->currentData().toString();
    if (id.isEmpty()) {
        m_distroDescLabel->clear();
        return;
    }
    const QJsonDocument doc = QJsonDocument::fromJson(kate_android::backendStatusJson().toUtf8());
    const QJsonArray distros = doc.object().value(QStringLiteral("distros")).toArray();
    for (const QJsonValue &v : distros) {
        const QJsonObject d = v.toObject();
        if (d.value(QStringLiteral("id")).toString() == id) {
            const bool installed = d.value(QStringLiteral("installed")).toBool();
            m_distroDescLabel->setText(
                QStringLiteral("%1 — %2 (%3)%4")
                    .arg(d.value(QStringLiteral("tagline")).toString(),
                         d.value(QStringLiteral("description")).toString(),
                         d.value(QStringLiteral("sizeLabel")).toString(),
                         installed ? QStringLiteral("  [Installed]") : QString()));
            return;
        }
    }
}

void KateLinuxSetupDialog::updateBackendSelectionUi()
{
    const QString backend = kate_android::selectedBackend();
    m_initializing = true;
    if (backend == QLatin1String("termux")) {
        m_backendTermux->setChecked(true);
    } else if (backend.startsWith(QLatin1String("proot:"))) {
        m_backendProot->setChecked(true);
        const QString id = backend.mid(6);
        const int idx = m_distroCombo->findData(id);
        if (idx >= 0 && m_distroCombo->currentIndex() != idx) {
            m_distroCombo->setCurrentIndex(idx);
        }
    } else {
        m_backendNone->setChecked(true);
    }
    m_initializing = false;
}

void KateLinuxSetupDialog::applyStatus(const QJsonObject &root)
{
    const QString abi = root.value(QStringLiteral("abi")).toString(QStringLiteral("arm64-v8a"));
    const QString backend = root.value(QStringLiteral("backend")).toString(QStringLiteral("none"));
    const bool ready = root.value(QStringLiteral("ready")).toBool();
    const bool canProvide = root.value(QStringLiteral("canProvideCommands")).toBool();

    m_toolsBackendLabel->setText(
        QStringLiteral("Active backend: <b>%1</b> &nbsp;|&nbsp; ready: <b>%2</b> &nbsp;|&nbsp; ABI: %3 &nbsp;|&nbsp; workspace: %4")
            .arg(backend, ready ? QStringLiteral("yes") : QStringLiteral("no"), abi,
                 root.value(QStringLiteral("defaultWorkspace")).toString()));

    // Populate distros combo once (preserving selection).
    const QJsonArray distros = root.value(QStringLiteral("distros")).toArray();
    if (m_distroCombo->count() == 0 && !distros.isEmpty()) {
        for (const QJsonValue &v : distros) {
            const QJsonObject d = v.toObject();
            const QString id = d.value(QStringLiteral("id")).toString();
            const QString name = d.value(QStringLiteral("name")).toString();
            const QString size = d.value(QStringLiteral("sizeLabel")).toString();
            m_distroCombo->addItem(QStringLiteral("%1 (%2)").arg(name, size), id);
        }
    }
    if (m_distroCombo->count() > 0) {
        for (int i = 0; i < distros.size(); ++i) {
            const QJsonObject d = distros.at(i).toObject();
            const QString id = d.value(QStringLiteral("id")).toString();
            const QString name = d.value(QStringLiteral("name")).toString();
            const QString size = d.value(QStringLiteral("sizeLabel")).toString();
            const bool installed = d.value(QStringLiteral("installed")).toBool();
            const QString label = installed
                ? QStringLiteral("%1 (%2) [Installed]").arg(name, size)
                : QStringLiteral("%1 (%2)").arg(name, size);
            const int idx = m_distroCombo->findData(id);
            if (idx >= 0 && m_distroCombo->itemText(idx) != label) {
                m_distroCombo->setItemText(idx, label);
            }
        }
        updateDistroPreview();
    }

    // Termux checklist
    const QJsonObject termux = root.value(QStringLiteral("termux")).toObject();
    const QJsonObject tb = root.value(QStringLiteral("termuxBroker")).toObject();
    const bool tInstalled = termux.value(QStringLiteral("installed")).toBool();
    const QString tVer = termux.value(QStringLiteral("version")).toString();
    const bool tPerm = termux.value(QStringLiteral("permission")).toBool();
    const bool tStorage = termux.value(QStringLiteral("termuxStorage")).toBool();
    const bool tExternal = termux.value(QStringLiteral("external")).toBool();
    const bool tAllFiles = termux.value(QStringLiteral("allFiles")).toBool();
    const bool tComplete = termux.value(QStringLiteral("complete")).toBool();
    const QString tCommand = termux.value(QStringLiteral("setupCommand")).toString();
    if (!tCommand.isEmpty() && m_setupCommandEdit->text() != tCommand) {
        m_setupCommandEdit->setText(tCommand);
    }
    auto mark = [](bool ok) -> QString {
        return ok ? QStringLiteral("yes") : QStringLiteral("no");
    };
    m_termuxSummary->setText(
        QStringLiteral("Installed: <b>%1%2</b> &nbsp; • &nbsp; RUN_COMMAND: <b>%3</b> &nbsp; • &nbsp; "
                       "Termux storage: <b>%4</b> &nbsp; • &nbsp; allow-external-apps: <b>%5</b> &nbsp; • &nbsp; "
                       "All files access: <b>%6</b> &nbsp; → &nbsp; <b>%7</b>")
            .arg(mark(tInstalled),
                 tVer.isEmpty() ? QString() : QStringLiteral(" (%1)").arg(tVer),
                 mark(tPerm), mark(tStorage), mark(tExternal), mark(tAllFiles),
                 tComplete ? QStringLiteral("Ready") : QStringLiteral("Incomplete")));
    m_termuxDetail->setText(
        QStringLiteral("Broker status: %1  |  Shared folder: %2  |  %3")
            .arg(tb.value(QStringLiteral("status")).toString(),
                 tb.value(QStringLiteral("publicRoot")).toString(),
                 termux.value(QStringLiteral("detail")).toString()));

    m_btnGrantRunCmd->setEnabled(tInstalled && !tPerm);
    m_btnPasteTermux->setEnabled(tInstalled && tPerm);
    m_btnAllowFiles->setEnabled(!tAllFiles);
    m_btnInstallTermux->setEnabled(!tInstalled);
    m_btnOpenShell->setEnabled(tInstalled);

    const QString distroId = m_distroCombo->currentData().toString();
    const QJsonObject installedMap = root.value(QStringLiteral("proot")).toObject()
                                         .value(QStringLiteral("installed")).toObject();
    const bool distroInstalled = installedMap.value(distroId).toBool();
    m_btnVerifyDistro->setEnabled(distroInstalled);
    m_btnDeleteDistro->setEnabled(distroInstalled);
    m_btnUseDistro->setEnabled(distroInstalled);

    // PRoot progress & log
    const QJsonObject proot = root.value(QStringLiteral("proot")).toObject();
    const bool running = proot.value(QStringLiteral("running")).toBool();
    const bool indeterminate = proot.value(QStringLiteral("indeterminate")).toBool();
    const int progress = proot.value(QStringLiteral("progress")).toInt();
    const QString phase = proot.value(QStringLiteral("phase")).toString();
    const QString err = proot.value(QStringLiteral("error")).toString();
    m_prootProgress->setRange(0, indeterminate ? 0 : 100);
    if (!indeterminate) {
        m_prootProgress->setValue(qBound(0, progress, 100));
    }
    m_prootAbiLabel->setText(
        QStringLiteral("In-app proot Linux container for <b>%1</b> (SHA-256 verified rootfs; "
                       "git, curl, sudo, ripgrep installed automatically).").arg(abi));
    if (running) {
        m_prootPhase->setText(phase.isEmpty() ? QStringLiteral("Working...") : phase);
    } else if (!err.isEmpty()) {
        m_prootPhase->setText(QStringLiteral("Error: %1").arg(err));
    } else if (distroInstalled) {
        m_prootPhase->setText(QStringLiteral("Installed and ready (%1).").arg(distroId));
    } else {
        m_prootPhase->setText(QStringLiteral("Not installed. Choose a distro and click Install."));
    }
    const QString log = proot.value(QStringLiteral("log")).toString();
    if (log != m_lastProotLog) {
        m_lastProotLog = log;
        m_prootLog->setPlainText(log);
        m_prootLog->verticalScrollBar()->setValue(m_prootLog->verticalScrollBar()->maximum());
    }

    updateBackendSelectionUi();
    Q_UNUSED(backend);
    Q_UNUSED(ready);
    Q_UNUSED(canProvide);
}

void KateLinuxSetupDialog::refreshStatus()
{
    const QString json = kate_android::backendStatusJson();
    const QJsonDocument doc = QJsonDocument::fromJson(json.toUtf8());
    if (doc.isObject()) {
        applyStatus(doc.object());
    }
}

void KateLinuxSetupDialog::runQuickCommand()
{
    const QString cmd = m_cmdInput->text().trimmed();
    if (cmd.isEmpty()) return;

    m_cmdOutput->appendPlainText(QStringLiteral("$ %1").arg(cmd));

    QProcess proc;
    proc.setProcessChannelMode(QProcess::MergedChannels);

    QJsonDocument doc = QJsonDocument::fromJson(kate_android::backendStatusJson().toUtf8());
    QString workdir = doc.object().value(QStringLiteral("defaultWorkspace")).toString();
    if (!workdir.isEmpty()) {
        proc.setWorkingDirectory(workdir);
    }

    // Parse command into program + args respecting simple double/single quotes.
    QStringList parts;
    QString cur;
    QChar quote;
    for (int i = 0; i < cmd.size(); ++i) {
        const QChar c = cmd[i];
        if (!quote.isNull()) {
            if (c == quote) {
                quote = QChar();
            } else {
                cur.append(c);
            }
        } else if (c == QLatin1Char('\'') || c == QLatin1Char('"')) {
            quote = c;
        } else if (c.isSpace()) {
            if (!cur.isEmpty()) {
                parts.append(cur);
                cur.clear();
            }
        } else {
            cur.append(c);
        }
    }
    if (!cur.isEmpty()) parts.append(cur);
    if (parts.isEmpty()) return;

    const QString program = parts.takeFirst();
    proc.setProgram(program);
    proc.setArguments(parts);
    kate_android::configureHostProcess(proc);

    proc.start();
    if (!proc.waitForStarted(15000)) {
        m_cmdOutput->appendPlainText(
            QStringLiteral("[failed to start: %1]\n").arg(proc.errorString()));
        return;
    }
    proc.waitForFinished(45000);
    const QString out = QString::fromUtf8(proc.readAll());
    if (!out.isEmpty()) {
        m_cmdOutput->appendPlainText(out.trimmed());
    }
    m_cmdOutput->appendPlainText(
        QStringLiteral("[exit code: %1]\n").arg(proc.exitCode()));
}
