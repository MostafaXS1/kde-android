# LabPlot on Android (`com.anything.labplot`)

Unofficial Android port of **KDE LabPlot** (`https://invent.kde.org/education/labplot`, upstream `3.0.80`) built on the shared `qt-common/` Qt 6 / KDE Frameworks 6 builder with separate per-ABI APKs (`labplot-arm64-v8a.apk`, `labplot-x86_64.apk`; never universal).

## Package & Build

- Package ID: `com.anything.labplot`
- Version convention: `3.0.80-android-unofficial`, `minSdk = 28`, `targetSdk = 36`
- Targets: `labplot` (`qt_add_executable` on Android, static `labplotbackendlib` + `labplotlib` + `labplotnsllib` + X11-free bundled `Qt-Advanced-Docking-System` + `liborigin-static` + `dbc` + `Vector_BLF` + `QXlsx` where `Qt6::GuiPrivate` is available)
- Features: `breeze_icons breeze_style kf6_extra eigen3 gsl discount poppler labplot`, `BUNDLE_KDE_QML=0`
- CI: `[ci: labplot, both]`

```bash
./build.sh labplot --abi arm64-v8a
./build.sh labplot --abi x86_64
```

## Enabled Desktop Features

- Full desktop KDE Widgets `KXmlGuiWindow` + `Qt-Advanced-Docking-System` UI (X11/XCB and `Qt6::GuiPrivate` cleanly disabled on Android).
- Worksheets (cartesian/polar/parametric/histogram/bar/boxplot/heatmap/etc. plots, axes, legends, text/image labels, data extractor), spreadsheets, matrices, notes, curves, regression/fitting & numerical analysis powered by **GSL 2.7.0** (`ampl/gsl` CMake static build) and **Eigen 3.4.0**.
- Data import/export: ASCII/CSV/JSON/binary/image/PDF/SVG (`Qt6::Svg`), Origin projects (**liborigin** internal static lib), MCAP (bundled header-only), Vector BLF + DBC (`dbc_parser_cpp` + `Vector_BLF` bundled static libs), XLSX (bundled `QXlsx` when `Qt6::GuiPrivate` is available), SQLite (`QSQLITE` driver bundled).
- Markdown rendering in notes/labels via **Discount 3.0.2.0** (`libmarkdown.so`), PDF rendering via **Poppler 26.12.0 Qt6**.
- Bundled LabPlot data extracted on first launch/upgrade into app-private `filesDir` (`QStandardPaths::AppDataLocation`): `functions.json`, `colormaps/`, `themes/`, `examples/`, `datasets/`, `pics/`, `whats-new/`, `latex/preview.sty`, `splash.png`, plus `share/color-schemes/`, `share/icons/hicolor/`, and `icons/breeze/breeze-icons-dark.rcc`.
- Native KDE **Breeze 6 `QStyle`** plugin + shared `PlasmaPopupWM` in-window top bar (`QMenuBar` + `QToolBar`) with **Android Settings** button (immersive toggle, hold-to-right-click `135–4000 ms`, **All Files Access** status/grant).
- Sticky edge-to-edge immersive mode (`QtWindowInsetsController` bar-flash guard) plus shared `PlasmaInsetsHelper` (proper system-bar/cutout/IME inset borders when immersive mode is off), `StoragePermissionHelper` (`MANAGE_EXTERNAL_STORAGE` + `READ_MEDIA_*`), writable POSIX file dialogs defaulting to `/storage/emulated/0`.
- Manifest declares `MAIN`/`LAUNCHER` only (zero `*/*` MIME filters, zero `pathPattern` entries); LabPlot projects (`.lml`/`.lml.gz`/`.lml.bz2`/`.lml.xz`/`.opj`) open via the in-app Open/Import dialogs whose default filter lists LabPlot project formats first.

## Disabled / Omitted Desktop-Only Backends

- **Cantor notebooks** (`ENABLE_CANTOR=OFF`) and **Python scripting/SDK** (`ENABLE_PYTHON_SCRIPTING=OFF`, `ENABLE_PYTHON_SDK=OFF`, `ENABLE_SDK=OFF`) — actions pruned from `labplotui.rc` and `KTextEditor` links omitted.
- **Desktop scientific/IO libs not available in Craft Android**: FFTW3 (`ENABLE_FFTW=OFF`; GSL provides FFT), HDF5, NetCDF, CFITSIO (`ENABLE_FITS=OFF`, `edit_fits` pruned from `labplotui.rc`), libcerf, ROOT, ReadStat, Matio, MQTT, QtSerialPort, Orcus/Ixion, Apache Arrow/Parquet, LZ4/ZSTD compression for MCAP.
- **KF6 Crash / UserFeedback / DocTools / po translations** omitted on Android (English UI strings only).
- **Host `/dev/shm` and `execinfo.h` backtraces** skipped/stubbed on Android; `exp10()` uses `pow(10., x)`.
