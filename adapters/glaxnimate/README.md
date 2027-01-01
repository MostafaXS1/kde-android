# Glaxnimate Adapter (`kdenlive-android` / `android-anything`)

Port of [KDE Glaxnimate](https://invent.kde.org/graphics/glaxnimate) (`0.6.70`) mobile UI to Android (`arm64-v8a` and `x86_64`, separate per-ABI APKs) built on top of the shared [`qt-common/`](../../qt-common/) Qt6/KF6 Android builder.

- Package ID: `com.anything.glaxnimate` (signed with the shared persistent release keystore for in-place updates)
- Artifacts: `glaxnimate-arm64-v8a.apk`, `glaxnimate-x86_64.apk` (never universal)

## Enabled Features & Formats

- **UI & Styling**: Native KDE **Breeze 6 `QStyle`** (`libplugins_styles_breeze6_*.so`), Plasma 6 Breeze Dark palette, full Breeze Dark `.rcc` icon theme, in-process Breeze/KWin 6-styled `PlasmaPopupWM` dialog framing, sticky immersive mode, configurable hold-to-right-click (`135–4000 ms`), and an in-app **Android Settings** button (Immersive Mode toggle + right-click hold delay; no IME redraw option).
- **Rendering & Vector Core**: Bundled **ThorVG** software renderer, Qt6 Widgets/Svg/Concurrent/Network/Xml, KF6 I18n/CoreAddons/WidgetsAddons/XmlGui/Archive/Completion/IconThemes/Config.
- **Formats**: Lottie JSON, TGS (gzip-compressed Lottie), SVG / SVGZ, RAWR (`.rawr`), AVD, After Effects XML (`.aep`), Rive, raster images, and spritesheets.
- **Video / Animated Export**: Bundled **FFmpeg 7.1.1** (`GLAXNIMATE_VIDEO_ENABLED=ON`) with MediaCodec HW + full software codecs from `qt-common/build_codecs.sh` (GIF, WebP, MP4, WebM, etc.).
- **Tracing**: Bundled **Potrace 1.16** (`GLAXNIMATE_SYSTEM_POTRACE=OFF`) for bitmap-to-vector tracing.
- **Cairo Formats**: Static **Cairo 1.18.2 + pixman 0.44.2** from `qt-common/build_extra_media.sh` (`GLAXNIMATE_CAIRO_ENABLED=ON`) for PDF/PostScript import/export.
- **Assets**: Upstream `data/palettes`, `data/images`, `data/templates`, `data/plugins`, `data/logo`, plus Noto Emoji SVGs/PNGs fetched during build and packaged into APK `assets/share/glaxnimate/glaxnimate/`.
- **Intents**: Handles `ACTION_VIEW` for `.rawr`, `.svg`, `.json`, `.tgs` via `GlaxnimateActivity` → JNI `openIntent`.
- **Adaptive Icon**: Adaptive launcher icon derived from upstream Glaxnimate `logo.svg` / `icon.png` (`mipmap-anydpi-v26/ic_launcher.xml` + vector foreground/background + legacy PNG densities + splash logo).

## Disabled on Android (with reasons)

- **Python scripting (`GLAXNIMATE_PYTHON_ENABLED=OFF`)**: Requires cross-compiled CPython 3 + embedded interpreter, pybind11, and `Qt6::UiTools` (`qttools`, which is absent from the `android-qt611-ci` Qt prefix). All C++ native features are enabled. `plugin_ui_dialog.cpp` (the only `QUiLoader` user) is guarded out on Android.
- **OpenGL renderer (`OPENGL_ENABLED=OFF`)**: Uses portable ThorVG CPU rendering on Android (no GL context/driver dependency).

## Files

- `app.conf` — Declarative manifest consumed by `qt-common/build-qt-app.sh`.
- `prepare.sh` — Initializes required submodules (`cmake`, `external/Qt-Color-Widgets`, `external/thorvg/thorvg`), copies `qt-common/plasma_android.h`, runs `patch_glaxnimate.py`, and stages `android/`.
- `patch_glaxnimate.py` — Idempotent CMake/C++/JNI patches (Qt6 APK packaging, FFmpeg/Cairo/Potrace wiring, Android Breeze Dark + `PlasmaPopupWM` + Android Settings button, VIEW intent JNI).
- `android/` — `AndroidManifest.xml`, `build.gradle`, `GlaxnimateActivity.java`, `JniMessenger.java`, adaptive/splash icons, and styles.
- `ci_build.sh` — Thin wrapper calling `qt-common/build-qt-app.sh glaxnimate`.
