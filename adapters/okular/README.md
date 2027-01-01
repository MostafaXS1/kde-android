# Okular on Android (`com.anything.okular`)

Unofficial Android port of KDE **[Okular](https://invent.kde.org/graphics/okular)** (27.03.70), built on the shared `qt-common/` Qt 6 / KF6 infrastructure for **`arm64-v8a`** and **`x86_64`** (separate per-ABI APKs, never universal).

## Features

- **Full desktop Okular UI**: `OKULAR_UI=desktop` (`okular` executable + `okularpart` KParts plugin, `libOkular6Core.so`), with forced in-window `QMenuBar` (`setNativeMenuBar(false)` + `Qt::AA_DontUseNativeMenuBar`), KXMLGUI menus/toolbars on Welcome and open-document screens, sidebar (thumbnails, TOC, reviews, bookmarks, annotations, forms), text selection/search, presentation mode, properties/configuration dialogs, and Breeze Dark icons.
- **Native KDE Breeze 6 `QStyle` + `PlasmaPopupWM`**: `libplugins_styles_breeze6_<abi>.so` (1:1 desktop menu/widget metrics) and in-process Breeze/KWin 6-styled dialog chrome via `qt-common/plasma_android.h`.
- **Android integration (`OkularActivity`)**:
  - Sticky immersive fullscreen mode (with `QtWindowInsetsController` bar-flash fix)
  - `OnBackInvokedCallback` -> JNI `nativeHandleBack`
  - Android Settings toolbar button (Fullscreen toggle + hold-to-right-click delay `135–4000 ms`, persisted in shared prefs + `long_press_ms.txt`) and shared **All Files Access** status/grant row
  - First-launch All Files Access request via shared `StoragePermissionHelper.java` (guarded in SharedPreferences) + all Okular data (`drawingtools.xml`, `tools.xml`, `toolsQuick.xml`, annotation pics/stamps, bookmarks/docdata) stored internally under `AppDataLocation` (`files/okular`) so Qt's Android `GenericDataLocation` external-storage mapping is not required for bundled data
  - `ACTION_VIEW` / `ACTION_EDIT` intents for PDF, EPUB, FB2, CBZ/CBT/CBR, DjVu, TIFF, Markdown, TXT, XPS, SVG and common images (content:// URIs copied into app-private `files/imports`)
  - Writable POSIX file dialogs (`AA_DontUseNativeDialogs`, `PLASMA_ANDROID_PREFER_WRITABLE_FILEDIALOG_DIR`, `HOME`/`XDG_*` under app-private files)
- **Bundled document generators** (`libplugins_okular_generators_*.so`):
  - **PDF**: `okularGenerator_poppler` — Poppler 26.12.0 Qt6 (built per ABI in `qt-common/build_poppler.sh`), URW base-14 OTF fonts packaged for Android base-14 fallback.
  - **Image/SVG/TIFF/WebP**: `okularGenerator_kimgio` + Qt imageformat plugins (`qjpeg`, `qgif`, `qsvg`, `qtiff`, `qwebp`, `qico`, `qicns`, `qtga`, `qwbmp`); standalone `okularGenerator_tiff` when Craft libtiff is detected.
  - **ComicBook**: `okularGenerator_comicbook` (CBZ/CBT via KArchive; CBR requires an external `unrar`/`unar` executable and is not bundled).
  - **Markdown**: `okularGenerator_md` — Discount 3.0.2.0.
  - **EPUB**: `okularGenerator_epub` — ebook-tools 0.2.2 + libzip 1.11.3.
  - **DjVu**: `okularGenerator_djvu` — DjVuLibre 3.5.30.
  - **Mobipocket**: `okularGenerator_mobi` — QMobipocket6 (kdegraphics-mobipocket 3.x).
  - **Built-in**: `okularGenerator_fb` (FictionBook/FB2), `okularGenerator_txt`, `okularGenerator_dvi`, `okularGenerator_fax`, `okularGenerator_xps`.
- **Omitted / desktop-only**:
  - PostScript (`spectre`/Ghostscript) — requires Ghostscript/libspectre, not available/cross-compilable cleanly here.
  - PDF signature verification/signing backends (NSS3/GPGME) — disabled in Poppler build; QCA/PKCS7 is not used by Okular 27.03.
  - CHM — no CHM generator target exists in upstream Okular 27.03.
  - DBus, KWallet, KCrash, KF6DocTools/Handbook, Qt6GUI private/X11.
  - Printing / Print Preview on Android shows an informational message (no Android print service integration).
  - Poppler `poppler-data` CJK CMaps and `openjpeg`/`lcms2`/`brotli`/`libcurl` optional decoders are not bundled (Flate/JPEG/PNG and embedded fonts work).

## Build

```bash
./build.sh okular --abi arm64-v8a
./build.sh okular --abi x86_64
```

Outputs: `output/okular-arm64-v8a.apk` and `output/okular-x86_64.apk` (signed with the shared persistent release key), using `breeze_icons breeze_style kf6_extra poppler doc_deps` shared stages cached per ABI.

## Key files

- `app.conf` — declarative manifest (`com.anything.okular`, `okular-arm64-v8a.apk`, `okular-x86_64.apk`)
- `prepare.sh` — stages `qt-common/plasma_android.h`, the C++ bridge and `android/` package source, then runs `patch_okular.py`
- `patch_okular.py` — idempotent CMake/bridge UI patches for Android
- `android/cpp/okular_android_bridge.{h,cpp}` — Breeze Dark/Plasma setup, Android Settings toolbar button, ACTION_VIEW intent delivery
- `android/src/com/anything/okular/OkularActivity.java` — QtActivity subclass (immersive mode, back callback, settings, content URI import)
- `android/AndroidManifest.xml`, `android/build.gradle`, `android/res/` — Android package, adaptive/legacy launcher icons, intent filters
