# Calligra Words on Android

Qt6/KF6 Android port of Calligra Words (`com.anything.calligrawords`) built on the
shared `qt-common/` Calligra core cache.

- Full desktop Calligra Widgets/KXmlGui word processor: menus, toolbars, dockers,
  page canvas, text frames, styles, tables, images, formulas, charts (KChart6),
  vectors, comments, music, 3D/template shapes, autocorrect and text variables.
- Core libs/plugins from shared Calligra 4.x (27.03.70) per-ABI cache: `komain`,
  `flake`, `kotext`, `kotextlayout`, `wordsprivate`, `kowidgets`, `koformula`,
  `koodf`/`koodf2`/`koodfreader`, `komsooxml`/`mso`, `kovectorimage`, etc.
- Filters: ODF `.odt`/`.ott`, OOXML `.docx` import/export, RTF import
  (QRtfReader), plain text import/export, HTML/EPUB/MOBI/Wiki export, ASCII,
  Applixword (legacy `.doc` wv2 and optional external WordPerfect/Works
  filters are disabled cleanly on Android; Bionic iconv lacks modern
  UNICODELITTLE/UNICODEBIG conversions).
- Bundled templates (`Normal/A4..Resume`), styles, palettes, cursors, icons,
  KXMLGUI `.rc` resources (Qt resource), Breeze Dark `.rcc`, Breeze 6 `QStyle`,
  `PlasmaPopupWM` in-window topbar/dialog manager, `PlasmaInsetsHelper`, Android
  Settings toolbar button (immersive toggle + hold-to-right-click + All Files
  Access), writable POSIX dialogs defaulting to `/storage/emulated/0` with Words
  filters first and `All files (*)` last.
- `ACTION_VIEW`/`ACTION_EDIT` intents scoped to Words types (`.odt`, `.ott`,
  `.docx`, `.doc`, `.rtf`, `.txt`) with strict runtime extension/MIME guards and
  content:// URI import.
- Disabled cleanly: KCrash, Qt6Keychain, KF6DocTools/translations, QCA2 (encrypted
  OOXML/legacy .xls), Phonon video/sound event actions, Poppler PDF import,
  librevenge/libwpd/libwps/libvisio/libetonyek/libwpg external filters, desktop
  launcher/Gemini/Braindump, Python scripting feature, DBus/WITH_QTDBUS.
