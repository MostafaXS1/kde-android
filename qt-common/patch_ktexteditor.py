#!/usr/bin/env python3
"""Idempotent Android integration patches for KDE KTextEditor (v6.33.0).

1. CMakeLists.txt:
   - Force ENABLE_PCH=OFF and HAVE_KAUTH=FALSE on Android.
   - Skip ki18n_install(po) (no gettext/msgfmt build-time requirement on Android; KI18n works with Qt resources/embedded data).
2. src/CMakeLists.txt:
   - Skip desktop-only ktexteditor_script_tester executable on Android.
   - Skip ECM installed-library-check scripts on Android (expect non-ABI-suffixed .so names).
3. src/printing/kateprinter.cpp:
   - Avoid QPrintDialog / QPrintPreviewDialog on Android (no system print service); return false cleanly.
4. src/document/katedocument.cpp:
   - Handle local-file documentSaveCopyAs() with direct QFile::copy instead of KIO::stat/KIO::file_copy
     (avoids invoking desktop kioslave/klauncher on Android).
"""

from pathlib import Path
import sys


def patch_root_cmake(root: Path) -> None:
    path = root / "CMakeLists.txt"
    text = path.read_text(encoding="utf-8")
    if "KTEXTEDITOR_ANDROID_CMAKE" in text:
        print("ktexteditor CMakeLists.txt: already patched")
        return

    anchor = "option(ENABLE_PCH \"Enable Precompiled Headers support\" ON)"
    if anchor not in text:
        raise SystemExit("ERROR: ktexteditor CMakeLists.txt ENABLE_PCH anchor not found")
    text = text.replace(
        anchor,
        anchor
        + """
# KTEXTEDITOR_ANDROID_CMAKE
if(ANDROID)
    set(ENABLE_PCH OFF CACHE BOOL "Disable PCH on Android" FORCE)
endif()""",
        1,
    )

    kauth_anchor = "option(ENABLE_KAUTH \"Enable KAuth integration\" ${ENABLE_KAUTH_DEFAULT})"
    if kauth_anchor not in text:
        raise SystemExit("ERROR: ktexteditor CMakeLists.txt ENABLE_KAUTH anchor not found")
    text = text.replace(
        kauth_anchor,
        kauth_anchor
        + """
# KTEXTEDITOR_ANDROID_CMAKE: KAuth/polkit helper is desktop-only
if(ANDROID)
    set(ENABLE_KAUTH OFF CACHE BOOL "Disable KAuth on Android" FORCE)
endif()""",
        1,
    )

    i18n_anchor = "ki18n_install(po)"
    if i18n_anchor in text:
        text = text.replace(
            i18n_anchor,
            """# KTEXTEDITOR_ANDROID_CMAKE: skip build-time .mo compilation on Android
if(NOT ANDROID)
    ki18n_install(po)
endif()""",
            1,
        )

    path.write_text(text, encoding="utf-8")
    print("ktexteditor CMakeLists.txt: patched")


def patch_src_cmake(root: Path) -> None:
    path = root / "src/CMakeLists.txt"
    text = path.read_text(encoding="utf-8")
    if "KTEXTEDITOR_ANDROID_SRC_CMAKE" in text:
        print("ktexteditor src/CMakeLists.txt: already patched")
        return

    tester_anchor = """add_executable(ktexteditor_script_tester
    scripttester/ktexteditorscripttester.cpp
    scripttester/scripttester.cpp
    scripttester/ktexteditorscripttester.qrc
)
target_link_libraries(ktexteditor_script_tester
    Qt6::Qml
    KF6TextEditor
)
set_property(TARGET ktexteditor_script_tester PROPERTY OUTPUT_NAME ktexteditor-script-tester6)
install(TARGETS ktexteditor_script_tester ${KDE_INSTALL_TARGETS_DEFAULT_ARGS})"""
    if tester_anchor in text:
        text = text.replace(
            tester_anchor,
            "# KTEXTEDITOR_ANDROID_SRC_CMAKE: skip standalone script tester executable on Android\n"
            "if(NOT ANDROID)\n"
            + tester_anchor
            + "\nendif()",
            1,
        )

    check_anchor = """ecm_add_installed_library_check(KF6TextEditor
    PACKAGE_NAME "KF6TextEditor"
    PACKAGE_TARGET_NAMESPACE "KF6::"
    QT_STRICT_MODE_LEVEL 6.12
)

ecm_installed_library_check_include_strings(KF6TextEditor
    HEADERS ${KTextEditor_CamelCase_HEADERS}
    PREFIX KTextEditor
)

ecm_installed_library_check_version_preprocessor_macros(KF6TextEditor
    PREFIX KTEXTEDITOR
)"""
    if check_anchor in text:
        text = text.replace(
            check_anchor,
            "# KTEXTEDITOR_ANDROID_SRC_CMAKE: skip installed library checks on Android\n"
            "if(NOT ANDROID)\n"
            + check_anchor
            + "\nendif()",
            1,
        )

    path.write_text(text, encoding="utf-8")
    print("ktexteditor src/CMakeLists.txt: patched")


def patch_kateprinter(root: Path) -> None:
    path = root / "src/printing/kateprinter.cpp"
    text = path.read_text(encoding="utf-8")
    if "KTEXTEDITOR_ANDROID_PRINTER" in text:
        print("ktexteditor src/printing/kateprinter.cpp: already patched")
        return

    text = text.replace(
        "#include <QPrintDialog>\n#include <QPrintPreviewDialog>\n#include <QPrinter>",
        "// KTEXTEDITOR_ANDROID_PRINTER\n#include <QPrinter>\n#ifndef Q_OS_ANDROID\n#include <QPrintDialog>\n#include <QPrintPreviewDialog>\n#endif",
        1,
    )

    start_marker = "using namespace KatePrinter;\n"
    if start_marker not in text:
        raise SystemExit("ERROR: kateprinter.cpp using namespace anchor not found")

    # Wrap the entire desktop printing implementation in #ifndef Q_OS_ANDROID
    text = text.replace(
        start_marker,
        start_marker
        + "\n#ifndef Q_OS_ANDROID\n",
        1,
    )
    text = text.rstrip() + """

#else // Q_OS_ANDROID

using namespace KatePrinter;

bool KatePrinter::print(KTextEditor::DocumentPrivate *, KTextEditor::ViewPrivate *)
{
    return false;
}

bool KatePrinter::printPreview(KTextEditor::DocumentPrivate *, KTextEditor::ViewPrivate *)
{
    return false;
}

#endif // Q_OS_ANDROID
"""
    path.write_text(text, encoding="utf-8")
    print("ktexteditor src/printing/kateprinter.cpp: patched for Android")


def patch_katedocument(root: Path) -> None:
    path = root / "src/document/katedocument.cpp"
    text = path.read_text(encoding="utf-8")
    if "KTEXTEDITOR_ANDROID_SAVECOPY" in text:
        print("ktexteditor src/document/katedocument.cpp: already patched")
        return

    old_block = """    // get the right permissions, start with safe default
    KIO::StatJob *statJob = KIO::stat(url(), KIO::StatJob::SourceSide, KIO::StatBasic);
    KJobWidgets::setWindow(statJob, QApplication::activeWindow());
    const auto url = this->url();
    connect(statJob, &KIO::StatJob::result, this, [url, file, saveUrl](KJob *j) {
        if (auto sj = qobject_cast<KIO::StatJob *>(j)) {
            const int permissions = KFileItem(sj->statResult(), url).permissions();
            KIO::FileCopyJob *job = KIO::file_copy(QUrl::fromLocalFile(file->fileName()), saveUrl, permissions, KIO::Overwrite);
            KJobWidgets::setWindow(job, QApplication::activeWindow());
            connect(job, &KIO::FileCopyJob::finished, file, &QTemporaryFile::deleteLater);
            job->start();
        }
    });
    statJob->start();"""
    if old_block not in text:
        raise SystemExit("ERROR: katedocument.cpp documentSaveCopyAs KIO block anchor not found")

    new_block = """    // KTEXTEDITOR_ANDROID_SAVECOPY: bypass desktop KIO worker for local save-copy on Android
#ifdef Q_OS_ANDROID
    if (saveUrl.isLocalFile()) {
        const QString destPath = saveUrl.toLocalFile();
        if (QFile::exists(destPath)) {
            QFile::remove(destPath);
        }
        if (QFile::copy(file->fileName(), destPath)) {
            KMessageBox::information(dialogParent(),
                                     i18n("Copied file to %1.", destPath));
        } else {
            KMessageBox::error(dialogParent(),
                               i18n("Could not copy file to %1.", destPath));
        }
        delete file;
        return;
    }
#endif
    // get the right permissions, start with safe default
    KIO::StatJob *statJob = KIO::stat(url(), KIO::StatJob::SourceSide, KIO::StatBasic);
    KJobWidgets::setWindow(statJob, QApplication::activeWindow());
    const auto url = this->url();
    connect(statJob, &KIO::StatJob::result, this, [url, file, saveUrl](KJob *j) {
        if (auto sj = qobject_cast<KIO::StatJob *>(j)) {
            const int permissions = KFileItem(sj->statResult(), url).permissions();
            KIO::FileCopyJob *job = KIO::file_copy(QUrl::fromLocalFile(file->fileName()), saveUrl, permissions, KIO::Overwrite);
            KJobWidgets::setWindow(job, QApplication::activeWindow());
            connect(job, &KIO::FileCopyJob::finished, file, &QTemporaryFile::deleteLater);
            job->start();
        }
    });
    statJob->start();"""
    text = text.replace(old_block, new_block, 1)
    path.write_text(text, encoding="utf-8")
    print("ktexteditor src/document/katedocument.cpp: patched local save-copy for Android")


def main() -> None:
    if len(sys.argv) != 2:
        raise SystemExit(f"Usage: {sys.argv[0]} <ktexteditor-source-dir>")
    root = Path(sys.argv[1]).resolve()
    if not (root / "CMakeLists.txt").is_file():
        raise SystemExit(f"ERROR: {root} does not look like KTextEditor source")
    patch_root_cmake(root)
    patch_src_cmake(root)
    patch_kateprinter(root)
    patch_katedocument(root)


if __name__ == "__main__":
    main()
