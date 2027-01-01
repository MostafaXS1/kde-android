# Karbon on Android

Qt6/KF6 Android port of Karbon (`com.anything.calligrakarbon`) built on the shared
`qt-common/` Calligra core cache.

- Full desktop Calligra Widgets/KXmlGui vector graphics editor: canvas,
  path/artistic text/picture/vector/music/filter-effect shapes, dockers, path
  plugins (flatten/refine/round corners/whirl-pinch), palettes, gradients, charts
  (KChart6), formula/3D/template shapes.
- Core libs from shared Calligra 4.x (27.03.70) per-ABI cache: `komain`,
  `karboncommon`, `karbonui`, `kopageapp`, `kovectorimage` (WMF/EMF/SVM),
  `flake`, `kotext`, `koodf`, etc.
- Filters: `.svg`/`.svgz`/`.odg`/`.otg`/`.karbon` import/export, Karbon image
  export (PNG/JPEG/etc), Karbon WMF export, WMF→SVG, XFig→ODG, Karbon 1.x→Karbon,
  XAML import/export; EPS import uses external pstoedit (disabled cleanly), PDF
  import depends on optional Poppler XPDF headers (disabled cleanly).
- Bundled templates (`Basic/empty.odg`), gradients, palettes, icons, KXMLGUI `.rc`
  resources, Breeze Dark `.rcc`, Breeze 6 `QStyle`, `PlasmaPopupWM`,
  `PlasmaInsetsHelper`, Android Settings toolbar button, writable POSIX dialogs
  defaulting to `/storage/emulated/0` with Karbon filters first and `All files (*)`
  last.
- `ACTION_VIEW`/`ACTION_EDIT` intents scoped to Karbon/graphics types (`.svg`,
  `.svgz`, `.odg`, `.otg`, `.karbon`) with strict runtime extension/MIME guards
  and content:// URI import.
- Disabled cleanly: KCrash, Qt6Keychain, KF6DocTools/translations, QCA2, Phonon
  video/sound actions, Poppler XPDF PDF import, external librevenge/libwpg/libwpd
  filters, desktop launcher/Gemini/Braindump, DBus.
