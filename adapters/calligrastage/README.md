# Calligra Stage on Android

Qt6/KF6 Android port of Calligra Stage (`com.anything.calligrastage`) built on the
shared `qt-common/` Calligra core cache.

- Full desktop Calligra Widgets/KXmlGui presentation editor: slide canvas, master
  pages, page layouts/placeholders, notes, custom slide shows, presentation mode,
  shape animations, page effects, HTML/PDF export (Qt PrintSupport), charts
  (KChart6), tables, text, images, formulas, vectors.
- Core libs from shared Calligra 4.x (27.03.70) per-ABI cache: `komain`,
  `kopageapp`, `calligrastageprivate`, `flake`, `kotext`, `kotextlayout`,
  `koodf`, `koformula`, `kovectorimage`, etc.
- Filters: ODF `.odp`/`.otp`, OOXML `.pptx` import, legacy `.ppt` import (internal
  ppttoodp), KPresenter `.kpr` import; optional Keynote import disabled cleanly.
- Bundled templates (`Screen/Empty`, `odf/Boardroom..kde_events`, `exportHTML`),
  styles, animations.xml, icons, KXMLGUI `.rc` resources, Breeze Dark `.rcc`,
  Breeze 6 `QStyle`, `PlasmaPopupWM`, `PlasmaInsetsHelper`, Android Settings
  toolbar button, writable POSIX dialogs defaulting to `/storage/emulated/0`
  with Stage filters first and `All files (*)` last.
- `ACTION_VIEW`/`ACTION_EDIT` intents scoped to Stage types (`.odp`, `.otp`,
  `.pptx`, `.ppt`) with strict runtime extension/MIME guards and content:// URI
  import.
- Disabled cleanly: Phonon sound event actions and videoshape plugin (no
  Phonon4Qt6), KCrash, Qt6Keychain, KF6DocTools/translations, QCA2, Poppler PDF
  import, external librevenge/libetonyek filters, desktop launcher/Gemini/
  Braindump, DBus.
