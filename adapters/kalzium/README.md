# Kalzium on Android (`com.anything.kalzium`)

Unofficial Android port of **KDE Kalzium** (`https://invent.kde.org/education/kalzium`) built on the shared `qt-common/` Qt 6 / KDE Frameworks 6 builder with separate per-ABI APKs (`kalzium-arm64-v8a.apk`, `kalzium-x86_64.apk`; never universal).

## Package & Build

- Package ID: `com.anything.kalzium`
- Version convention: `27.03.70-android-unofficial` (upstream `27.03.70`), `minSdk = 28`, `targetSdk = 36`
- Targets: `kalzium` (`qt_add_executable` on Android, `Q_DECL_EXPORT main`, `libscience` shared support library)
- Features: `breeze_icons breeze_style kf6_extra` (KIO + knewstuff + KPlotting + KUnitConversion built per ABI in the shared `kf6-extra` cache)
- CI: `[ci: kalzium, both]`

```bash
./build.sh kalzium --abi arm64-v8a
./build.sh kalzium --abi x86_64
```

## Enabled Desktop Features

- Full desktop KDE Widgets UI: periodic table (all table layouts with animated layout switching), element details/overview, isotope table, element data plotting (`KPlotting`), glossary, R/S phrases, tables, calculators (nuclear, gas, concentration, molecular mass, titration), export dialog & periodic table image/SVG export.
- Bundled data: `libkdeedu/data` (`elements.xml`, `isotopes.xml`, `spectra.xml`, `symbols.csv`, `symbols2.csv`) and Kalzium data (`knowledge.xml`, `tools.xml`, `bg.jpg`, `htmlview`, `hazardsymbols`, `iconsets/school`, `maps`, `latticeicons`, `molecules`, `toolpics`) extracted into app-private storage at first launch/upgrade and resolved via `QStandardPaths::AppDataLocation`.
- Breeze Dark icons (`.rcc`) + Kalzium hicolor icons + native KDE **Breeze 6 `QStyle`** plugin + shared `PlasmaPopupWM` in-window top bar (`QMenuBar` + `QToolBar`) with **Android Settings** button (immersive toggle, hold-to-right-click `135–4000 ms`, **All Files Access** status/grant).
- Sticky edge-to-edge immersive mode (`QtWindowInsetsController` bar-flash guard), `StoragePermissionHelper` (`MANAGE_EXTERNAL_STORAGE` + `READ_MEDIA_*`), writable POSIX file dialogs defaulting to `/storage/emulated/0`.
- `File → Save As` image export filter defaults to own image types (`*.png *.xpm *.jpg *.svg`); export dialog uses writable POSIX paths.

## Disabled / Omitted Desktop-Only Components (cleanly hidden, no broken actions)

- **Avogadro 3D molecular editor/viewer** (`compoundviewer` / `tools/moleculeview`): requires legacy `Avogadro::QtOpenGL` desktop OpenGL widget API and `AvogadroLibs` (no Craft Android package), and Angstrom weights depend on Eigen. The `Molecular Editor...` action is disabled and hidden on Android.
- **OpenBabel converter & OpenBabel color scheme** (`tools/obconverter`, `KalziumColorSchemeType`): OpenBabel 2/3 is not in the Android Craft cache, and the upstream converter shells out to an external `obabel` executable via `QProcess`. The `Convert chemical files...` action is disabled and hidden on Android.
- **Equation Balancer** (`EQChemDialog`, OCaml + Facile): `ocamlc`/`libfacile` are not available for Android cross-compilation; the Facile-backed tree item is already guarded by `#ifdef HAVE_FACILE` upstream and is omitted cleanly.
- **KF6 DocTools documentation & KCrash**: documentation is omitted on Android (`DocTools` optional, docs subdir skipped) and `KCrash::initialize()` is skipped on Android.
- **No external `ACTION_VIEW` intents**: since molecule editing/viewing is disabled, the manifest declares only `MAIN/LAUNCHER` (zero `*/*` wildcard MIME filters and no unsatisfiable file filters).

## Portable Patches (`patch_kalzium.py`)

- `CMakeLists.txt`: skips optional OpenBabel/Avogadro/Eigen/OCaml/Facile probes on Android, makes `DocTools`/`Crash` optional, drops the unused Qt6 SCXML `StateMachine` component, keeps required KF6 frameworks (`KIO`, `Plotting`, `UnitConversion`, `XmlGui`, etc.).
- `src/CMakeLists.txt`: uses `qt_add_executable(kalzium main.cpp)` with `QT_ANDROID_PACKAGE_SOURCE_DIR=android-kalzium`, `PREFIX lib`, `OUTPUT_NAME kalzium`, min/target SDK 28/36; keyword `PRIVATE` link signatures; conditional `KF6::Crash`; removes state-machine sources; adds `android/kalzium_android_bridge.cpp`; guards desktop install/icons rules.
- `libscience/CMakeLists.txt`: skips unit tests and SOVERSION symlinks on Android (`libscience.so` copied into the APK).
- `src/psetable/periodictablestates.{h,cpp}`: replaces the `QStateMachine` dependency with a dependency-free `QParallelAnimationGroup` position animator (no `qtscxml` needed).
- `src/main.cpp`: `Q_DECL_EXPORT main` on Android, guards `KCrash`/QCommandLineParser, calls `kalzium_android::setupApplication(app)` and attaches the Android toolbar button.
- `src/kalzium.cpp` + `src/*`: hides disabled OpenBabel/molecule actions on Android and maps `AppLocalDataLocation`/`GenericDataLocation` lookups to `AppDataLocation` so bundled assets resolve from internal app storage.
