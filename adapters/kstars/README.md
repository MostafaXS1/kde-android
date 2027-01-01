# KStars on Android (`com.anything.kstars`)

Unofficial Android port of **KDE KStars** (`https://invent.kde.org/education/kstars`, upstream 3.8.7) built on the shared `qt-common/` Qt 6 / KDE Frameworks 6 builder with separate per-ABI APKs (`kstars-arm64-v8a.apk`, `kstars-x86_64.apk`; never universal).

## Package & Build

- Package ID: `com.anything.kstars`
- Version convention: `27.03.70-android-unofficial`, `minSdk = 28`, `targetSdk = 36`
- Targets: `kstars` (`qt_add_executable` on Android, `Q_DECL_EXPORT main`, static `KStarsLib` + `htmesh` + `LibKSDataHandlers`, generated `citydb.sqlite`)
- Features: `breeze_icons breeze_style kf6_extra eigen3 kstars`, `BUNDLE_KDE_QML=1`
- CI: `[ci: kstars, both]`

```bash
./build.sh kstars --abi arm64-v8a
./build.sh kstars --abi x86_64
```

## Enabled Desktop Features

- Full desktop KDE Widgets `KXmlGuiWindow` planetarium UI with QPainter sky-map rendering (`skymapqdraw.cpp` / `skyqpainter.cpp`, CPU raster; no desktop OpenGL widget required).
- Sky map: stars and deep-sky catalogs (`stars.dat`, `starnames.dat`, `namedstars.dat`, `unnamedstars.dat`, `Henry-Draper.idx`, `OpenNGC.kscat`, `catalog.min.json`, `tns_public_objects.csv`, `asteroids.dat`, `comets.dat`, `satellites.dat`, `milkyway.dat`, `lmc.dat`, `smc.dat`), solar system planets/moon (`vsop87`, `*.orbit`), constellation lines/names/boundaries and constellation art (`skycultures.sqlite` + western/inuit PNGs), equatorial/horizontal grids, local horizon/artificial horizon, terrain, flags, coordinate/time simulation, sky guides/labels, projections, FOV symbols & editor, Find Object, Details/Links/Log dialogs, What's Up Tonight, Altitude vs. Time, Sky Calendar, Observation Planner, Solar System viewer, Jupiter's Moons, Calculators, Flags/Observer/Equipment/Horizon managers, Settings/Options pages, image export, HiPS overlay, printing wizard.
- **What's Interesting** QML panel (`qrc:/qml/whatisinteresting/wiview.qml`) embedded with `QQuickWidget` + deployed `QtQuick`/`QtQml` QML modules (Qt 6 compatible `ScrollBar.qml` import) and `KLocalizedContext`.
- Bundled data extracted on first launch/upgrade into app-private internal storage:
  - `share/kstars` -> `filesDir/kstars` (resolved by `KSPaths::locate`/`locateAll` Android roots)
  - `share/icons` + Breeze `icons` -> `filesDir/icons`
  - `share/sounds` + `share/knotifications6` -> `filesDir/share/...`
  - `qml` -> `filesDir/qml` (`QML_IMPORT_PATH` / `QML2_IMPORT_PATH`)
  - Writable user data (`userdb.sqlite`, copied `image_url.dat`/`info_url.dat`, `mycitydb.sqlite`, Image Overlays) stays in app-private `AppDataLocation` (`filesDir`), with `Generic*Location` mapped on Android.
- Breeze Dark icons (`.rcc`) + KStars hicolor icons + native KDE **Breeze 6 `QStyle`** plugin + shared `PlasmaPopupWM` in-window top bar (`QMenuBar` + `QToolBar`) with **Android Settings** button (immersive toggle, hold-to-right-click `135–4000 ms`, **All Files Access** status/grant).
- Sticky edge-to-edge immersive mode (`QtWindowInsetsController` bar-flash guard) plus shared `PlasmaInsetsHelper` so content is properly bordered inside system bars/cutout/IME whenever immersive mode is off (including Android 15+ enforced edge-to-edge), `StoragePermissionHelper` (`MANAGE_EXTERNAL_STORAGE` + `READ_MEDIA_*`), writable POSIX file dialogs defaulting to `/storage/emulated/0`, image-only export filters (`image/png`, `image/jpeg`, `image/svg+xml`, `image/bmp`, optional `image/gif`).

## Disabled / Omitted Desktop-Only Components (hidden cleanly, no broken actions)

- **INDI / Ekos** (server, device drivers, INDI Control Panel, Ekos Manager, Alignment/Scheduler/Mount/Focus/Guide/Capture modules, Imaging Planner, Push-To Assistant, Mosaic Panel): requires external INDI server/drivers and DBus; CMake sets `INDI_FOUND FALSE` and all INDI/Ekos actions and toolbars are pruned/hidden.
- **FITS Viewer / CFITSIO / FITS image overlays & debayering**: desktop FITS viewer (`fitsviewer/*`), CFITSIO, OpenCV debayer backends, GSL robust statistics, WCSLIB, LibRaw, libnova, LibXISF, StellarSolver plate-solving are disabled; FITS actions (`Open Image(s)`, `Open Recent`, `Blink Directory`, `Live Stacker`), image-overlay Solve/Profile controls, and the Developer debayer engine combos are hidden/disabled. No external `ACTION_VIEW`/`ACTION_EDIT` intent filters are declared (manifest has only `MAIN`/`LAUNCHER`, zero `*/*` MIME filters and zero `pathPattern` entries).
- **DBus scripting** (`Script Builder`, `Run Script`): desktop `dbus-send` scripting tools are hidden on Android; no Qt6 DBus / KF6 DBusAddons dependency is built.
- **XPlanet viewer**: depends on an external `xplanet` executable; action hidden on Android.
- **KF6 KCrash / DocTools / translation catalogs**: `Crash` omitted from KF6 required components, `ki18n_install(po)` skipped on Android (English UI strings), KStars Lite QML/res assets skipped.
- **Startup wizard & automatic online orbital-element updates** are not shown automatically on Android (manual menu actions remain available).

## Portable Patches (`patch_kstars.py`)

- Root `CMakeLists.txt`: disables legacy Qt5/armeabi Android packaging and ECM include; uses Qt6 `QuickWidgets` on Android and removes `WebSockets`/`DBus`; removes `Crash`/`DBusAddons`; disables CFITSIO/INDI/WCSLIB/Xplanet/Qt6Graphs/LibXISF/Qt6Keychain/OpenCV/OpenGL/Nova/LibRaw probes on Android (keeping desktop paths untouched).
- `datahandlers/CMakeLists.txt` + `kstars/htmesh/CMakeLists.txt`: KF6 link for `LibKSDataHandlers` and PIC static libs on Android.
- `kstars/CMakeLists.txt`: skips toolchain re-include, KStarsLite QML/res install and GSL helpers; builds `KStarsLib` (PIC) on Android with `QuickWidgets` + `z`, links KF6 extra libs without DBus; `qt_add_executable(kstars ...)` with `QT_ANDROID_PACKAGE_SOURCE_DIR=android-kstars`, `add_dependencies(kstars generate_citydb)`, bridge source `${CMAKE_SOURCE_DIR}/src/android/kstars_android_bridge.cpp`, guarded desktop install/icons.
- `kstars/main.cpp`: `Q_DECL_EXPORT main`, `setupApplication()` before UI, guards `QCommandLineParser`/FITS include, `attachToolbarButton(KStars::Instance())`.
- DBus guards: `kstars.h`, `kstars.cpp`, `kstarsdbus.cpp`, `simclock.{h,cpp}`, `fov.{h,cpp}`, `fovdialog.cpp` (hides `DetectFromEkos`), `skypoint.{h,cpp}`, `ekos/ekos.h`.
- `kstars/auxiliary/kspaths.cpp`: disables old `/data/data/org.kde.kstars.lite` path, searches extracted `$HOME/kstars`, `$HOME/share`, `$HOME`, and `AppDataLocation` roots; maps generic writable locations to app-private dirs on Android.
- `kstars/auxiliary/thememanager.cpp`: preserves Plasma Breeze Dark palette/Breeze 6 style/breeze-dark icons on Android (skips theme database/KDE palette/style resets).
- `kstars/skycomponents/imageoverlaycomponent.{h,cpp}` + `kstars/options/opsimageoverlay.cpp` + `kstars/options/opsdeveloper.cpp`: compile cleanly without FITS/OpenCV/GSL/StellarSolver and hide/disable unavailable solve/debayer controls.
- `kstars/kstarsinit.cpp`: hides disabled desktop actions on Android (`XPlanet`, `Script Builder`, `Run Script`, INDI/Ekos/FITS actions) and skips startup wizard/auto-update on Android.
- `kstars/tools/whatsinteresting/wiview.{h,cpp}` + `kstars/kstarsactions.cpp`: uses `QQuickWidget` embedded directly in the dock on Android instead of `QQuickView` + `createWindowContainer`; `kstars/data/qml/whatisinteresting/ScrollBar.qml` updated from `QtQuick 1.0` to `QtQuick 2.15`; `kstars/data/kstarsui.rc` pruned of desktop-only INDI/Ekos/FITS/scripting actions and toolbars.
