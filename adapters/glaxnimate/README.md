# Glaxnimate Adapter (`kde-android` / `android-anything`)

Port of [KDE Glaxnimate](https://invent.kde.org/graphics/glaxnimate) (`0.6.70`) full **desktop Widgets UI** to Android (`arm64-v8a` and `x86_64`, separate per-ABI APKs) built on top of the shared [`qt-common/`](../../qt-common/) Qt6/KF6 Android builder.

- Package ID: `com.anything.glaxnimate` (signed with the shared persistent release keystore for in-place updates)
- Artifacts: `glaxnimate-arm64-v8a.apk`, `glaxnimate-x86_64.apk` (never universal)
- Native target: `glaxnimate` (`MOBILE_UI=OFF`, `-DMOBILE_UI=OFF`, no `glaxnimate_mobile` shell)

## Enabled Features & Formats

- **Full Desktop UI (`MOBILE_UI=OFF`)**: Standard KDE Glaxnimate `QMainWindow`/`KXmlGuiWindow` desktop shell with in-window `QMenuBar` (File, Edit, Tools, View, Document, Playback, Layers, Object, Path, Text, Plugins, Settings, Help), Breeze 6 desktop toolbars (Main toolbar + left Tools toolbar) and docks (Layers, Timeline, Properties, Colors, Stroke, Tool Options/Align, Swatches/Gradients), framed/checkered canvas, and a desktop Medium layout preset instead of the experimental mobile shell.
- **Native KDE Breeze 6 Styling & Android UX**:
  - Native KDE **Breeze 6 `QStyle`** (`libplugins_styles_breeze6_*.so`) + Plasma 6 Breeze Dark palette.
  - Full bundled **Breeze Dark `.rcc` icon theme** registered at `:/icons/breeze-dark` and `:/icons/breeze` (`QIcon` theme `breeze-dark`, fallback `breeze`; no `breeze-internal`).
  - In-process Breeze/KWin 6-styled `PlasmaPopupWM` dialog framing, sticky immersive mode, configurable hold-to-right-click (`135–4000 ms`), and an in-window **Android** toolbar button opening Android Settings (All Files Access status/grant, immersive mode toggle, hold delay).
  - Shared `StoragePermissionHelper` first-launch All Files Access request (`MANAGE_EXTERNAL_STORAGE`) and granted/not-granted status.
  - App-private storage for settings, logs, autosave backups, extracted data assets, and temporary files (never writes to `/sdcard` automatically).
- **Rendering & Vector Core**: Bundled **ThorVG** software renderer, Qt6 Widgets/Svg/Concurrent/Network/Xml, KF6 I18n/CoreAddons/WidgetsAddons/ConfigWidgets/XmlGui/Archive/Completion/IconThemes/Config.
- **Formats**: Lottie JSON, TGS (gzip-compressed Lottie), SVG / SVGZ, RAWR (`.rawr`), AVD, After Effects XML (`.aep`), Rive, raster images, and spritesheets.
- **Video / Animated Export**: Bundled **FFmpeg 7.1.1** (`GLAXNIMATE_VIDEO_ENABLED=ON`) with MediaCodec HW + full software codecs from `qt-common/build_codecs.sh` (GIF, WebP, MP4, WebM, etc.).
- **Tracing**: Bundled **Potrace 1.16** (`GLAXNIMATE_SYSTEM_POTRACE=OFF`) for bitmap-to-vector tracing.
- **Cairo Formats**: Static **Cairo 1.18.2 + pixman 0.44.2** from `qt-common/build_extra_media.sh` (`GLAXNIMATE_CAIRO_ENABLED=ON`) for PDF/PostScript import/export.
- **Assets**: Upstream `data/palettes`, `data/images`, `data/templates`, `data/plugins`, `data/emoji/sets.json`, plus Noto Emoji SVGs/PNGs fetched during build and packaged into APK `assets/share/glaxnimate/glaxnimate/`. Core data (`images`, `palettes`, `templates`, `plugins`, `emoji/sets.json`) is extracted to app-private storage on first launch so Qt directory/palette/template/intent APIs use POSIX paths.
- **Intents**: Handles `ACTION_VIEW` for `.rawr`, `.svg`, `.json`, `.tgs` via `GlaxnimateActivity` → JNI `openIntent` (local files opened directly; `content://` URIs copied to app cache).
- **In-Process File Dialogs**: `QFileDialog` runs with `DontUseNativeDialog` inside `PlasmaPopupWM` so Open/Save/Save As/Export return writable POSIX paths, defaulting to `/storage/emulated/0` instead of `/`, `/data/app/...`, or app-private storage.
- **Adaptive Icon**: Adaptive launcher icon derived from upstream Glaxnimate `logo.svg` / `icon.png` (`mipmap-anydpi-v26/ic_launcher.xml` + vector foreground/background + legacy PNG densities + splash logo).

## Disabled on Android (with reasons)

- **Python scripting (`GLAXNIMATE_PYTHON_ENABLED=OFF`)**: Requires cross-compiled CPython 3 + embedded interpreter, pybind11, and `Qt6::UiTools` (`qttools`, which is absent from the `android-qt611-ci` Qt prefix). All C++ native features are enabled; the Script Console dock is compiled with a no-op `PluginUiDialog` stub.
- **OpenGL renderer (`OPENGL_ENABLED=OFF`)**: Uses portable ThorVG CPU rendering on Android (no GL context/driver dependency).

## Files

- `app.conf` — Declarative manifest consumed by `qt-common/build-qt-app.sh` (`glaxnimate` target, `-DMOBILE_UI=OFF`, APK asset assertions).
- `prepare.sh` — Initializes required submodules (`cmake`, `external/Qt-Color-Widgets`, `external/thorvg/thorvg`), copies `qt-common/plasma_android.h`, runs `patch_glaxnimate.py`, and stages `android/`.
- `patch_glaxnimate.py` — Idempotent CMake/C++/JNI patches (desktop Android target packaging, FFmpeg/Cairo/Potrace wiring, Breeze Dark + `PlasmaPopupWM` + Android toolbar settings, internal data roots/backups, in-process Qt file dialogs, desktop layout, VIEW intent JNI).
- `android/` — `AndroidManifest.xml`, `build.gradle`, `GlaxnimateActivity.java`, adaptive/splash icons, and styles.
- `ci_build.sh` — Thin wrapper calling `qt-common/build-qt-app.sh glaxnimate`.
