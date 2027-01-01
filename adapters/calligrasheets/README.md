# Calligra Sheets on Android

Qt6/KF6 Android port of Calligra Sheets (`com.anything.calligrasheets`) built on
the shared `qt-common/` Calligra core cache.

- Full desktop Calligra Widgets/KXmlGui spreadsheet: formula bar, cell grid,
  named areas, charts (KChart6), conditional formatting, pivot tables, CSV
  import/export dialogs, function modules (BitOps, Conversion, Database, DateTime,
  Engineering, Financial, Information, Logic, Math, Reference, Statistical, Text,
  Trigonometry), solver plugin (GSL 2.7.0), Eigen3, sheet styles and templates.
- Core libs from shared Calligra 4.x (27.03.70) per-ABI cache: `komain`,
  `calligrasheetsengine`, `calligrasheetscore`, `calligrasheetsui`,
  `calligrasheetspartlib`, `flake`, `kotext`, `koodf`, etc.
- Filters: ODF `.ods`/`.ots`, OOXML `.xlsx` import/export, legacy `.xls` import/
  export (sidewinder), `.csv` import/export, GNUmeric, OpenCalc, Quattro Pro,
  HTML, dBASE, Applix Spread.
- Bundled templates (`General/Blank..TravelChecklist`), sheetstyles, function XML
  metadata, icons, KXMLGUI `.rc` resources, Breeze Dark `.rcc`, Breeze 6 `QStyle`,
  `PlasmaPopupWM`, `PlasmaInsetsHelper`, Android Settings toolbar button, writable
  POSIX dialogs defaulting to `/storage/emulated/0` with Sheets filters first and
  `All files (*)` last; Qt SQLite driver bundled for database functions.
- `ACTION_VIEW`/`ACTION_EDIT` intents scoped to Sheets types (`.ods`, `.ots`,
  `.xlsx`, `.xls`, `.csv`) with strict runtime extension/MIME guards and
  content:// URI import.
- Disabled cleanly: KCrash, Qt6Keychain, KF6DocTools/translations, QCA2 encrypted
  OOXML/.xls, Phonon, Poppler PDF import, external librevenge/libwpd/etc filters,
  desktop launcher/Gemini/Braindump, script feature, DBus.
