# kde-android

Reusable **Qt 6 / KDE Frameworks 6 Android builder** (`arm64-v8a` and `x86_64`, separate per-ABI APKs, never universal) shipping **[KDE Kdenlive](https://invent.kde.org/multimedia/kdenlive)**, **[KDE Glaxnimate](https://invent.kde.org/graphics/glaxnimate)**, **[KDE Kate](https://invent.kde.org/utilities/kate)** (with Termux / PRoot setup integration), **[KDE Subtitle Composer](https://invent.kde.org/multimedia/subtitlecomposer)**, **[KDE Okular](https://invent.kde.org/graphics/okular)**, **[KDE Kalzium](https://invent.kde.org/education/kalzium)**, **[KDE KStars](https://invent.kde.org/education/kstars)**, and **[KDE LabPlot](https://invent.kde.org/education/labplot)**, and the **Calligra office suite** (**[Calligra Words](https://invent.kde.org/office/calligra)**, **Sheets**, **Stage**, **Karbon**, and **[Calligra Plan](https://invent.kde.org/office/calligraplan)**), native KDE Breeze 6 styling, shared All Files Access handling, and an extensible `adapters/<app>/` layout so additional Qt/KF6 desktop apps can be added cleanly.

Repository: https://github.com/MostafaXS1/kde-android

## Repository Layout

```text
kde-android/
├── build.sh                        # Entry point: ./build.sh <app> [--abi arm64-v8a|x86_64]
├── qt-common/                      # Shared Qt6/KF6 Android runtime, codecs & builder
│   ├── abi.sh                      # Shared ABI normalization (arm64-v8a / x86_64)
│   ├── build-qt-app.sh             # Generic multi-stage container build driver
│   ├── craft.ini                   # Shared KDE Craft Qt6 Android config
│   ├── build_breeze_icons.sh       # Deduplicated Breeze Dark icon bundle (.rcc)
│   ├── build_breeze_style.sh       # Native KDE Breeze 6 QStyle plugin (1:1 menus)
│   ├── build_codecs.sh             # FFmpeg 7.1.1 + MediaCodec HW + software codecs + libass + tools
│   ├── build_extra_media.sh        # fftw3, vid.stab, rubberband, pixman/cairo
│   ├── build_frei0r.sh             # Frei0r v3.10.0 video effects/transitions
│   ├── build_kddockwidgets.sh      # KDDockWidgets 2.4.1 (Android X11 guard)
│   ├── build_kf6_extra.sh          # KF6 v6.33.0 frameworks skipped by Craft
│   ├── build_ktexteditor.sh        # KTextEditor v6.33.0 (Tier-4 KF6 framework) for Android
│   ├── patch_ktexteditor.py        # Idempotent KTextEditor Android patches
│   ├── build_mlt.sh                # MLT v7.42.0 (MediaCodec, SDL2, Frei0r, Glaxnimate, vid.stab, rubberband)
│   ├── build_sdl2_audio.sh         # SDL2 2.32.2 (AAudio / OpenSL ES)
│   ├── build_openal.sh             # OpenAL Soft 1.25.2 (OpenSL ES audio)
│   ├── build_poppler.sh            # Poppler 26.12.0 Qt6 (PDF backend, per-ABI)
│   ├── build_doc_deps.sh           # Discount, libzip/ebook-tools, DjVuLibre, QMobipocket6, URW base-14 fonts
│   ├── build_gsl.sh                # GSL 2.7.0 static numerical analysis library (ampl/gsl CMake fork)
│   ├── build_discount.sh           # Discount 3.0.2.0 Markdown library (libmarkdown.so)
│   ├── build_eigen3.sh             # Eigen 3.4.0 header-only linear algebra library
│   ├── build_calligra_core.sh      # Shared per-ABI Calligra 27.03.70 core + KDiagram + QRtfReader + Boost headers cache
│   ├── patch_calligra_core.py      # Idempotent Calligra Android core patches (CMake, KXMLGUI QRC, MIME/AppData/FileDialog)
│   ├── build_calligraplan_core.sh  # Shared per-ABI Calligra Plan 4.0.1 core + KDiagram cache
│   ├── patch_calligraplan_core.py  # Idempotent Calligra Plan Android core patches
│   ├── patches/
│   │   └── djvulibre-3.5.30-cmake.patch  # DjVuLibre Android CMake build + modern compiler fixes
│   ├── patch_mlt.py                # Idempotent MLT Android patches
│   ├── plasma_android.h            # Breeze 6 QStyle loader + Breeze/KWin-styled popup WM + in-window top bar + Android input/settings
│   ├── android/
│   │   ├── overrides/
│   │   │   └── QtWindowInsetsController.java  # Stops Qt showNormal() flashing bars in immersive mode
│   │   └── java/com/anything/common/
│   │       └── StoragePermissionHelper.java   # Shared All Files Access request + Android Settings status helper
├── adapters/
│   ├── kdenlive/                   # Kdenlive adapter (first app on qt-common)
│   │   ├── app.conf                # Declarative app manifest
│   │   ├── prepare.sh              # Stages common header + Kdenlive patches + Android skeleton
│   │   ├── patch_kdenlive.py       # GL ES 3.0, MediaCodec, Transcode/Proxy, Splash, UX patches
│   │   ├── android_render.h        # In-process MLT export bridge
│   │   ├── ci_build.sh             # Thin wrapper calling qt-common/build-qt-app.sh kdenlive
│   │   └── android/                # AndroidManifest.xml, build.gradle, KdenliveActivity.java, icons
│   └── glaxnimate/                 # Glaxnimate adapter
│       ├── app.conf                # Declarative app manifest (com.anything.glaxnimate)
│       ├── prepare.sh              # Submodules + common header + Glaxnimate patches + Android skeleton
│       ├── patch_glaxnimate.py     # Desktop UI target, Qt6 APK, FFmpeg/Cairo/Potrace, Breeze Dark, PlasmaPopupWM patches
│       ├── ci_build.sh             # Thin wrapper calling qt-common/build-qt-app.sh glaxnimate
│       └── android/                # AndroidManifest.xml, build.gradle, GlaxnimateActivity.java, icons
│   └── kate/                       # Kate adapter (com.anything.kate)
│       ├── app.conf                # Lean manifest (breeze_icons, breeze_style, kf6_extra, ktexteditor)
│       ├── prepare.sh              # Stages bridge + Android source, fetches PRoot runtime, compiles Termux shim
│       ├── patch_kate.py           # CMake, Qt6 APK, PlasmaPopupWM, hostprocess bridge, addon selection patches
│       ├── ci_build.sh             # Thin wrapper calling qt-common/build-qt-app.sh kate
│       └── android/                # Manifest, build.gradle, Java (KateActivity, TermuxSetup, TermuxBroker, KateProotInstaller), C++ bridge & shim
│   └── subtitlecomposer/           # Subtitle Composer adapter (com.anything.subtitlecomposer)
│       ├── app.conf                # Manifest (breeze_icons, breeze_style, kf6_extra, codecs, openal)
│       ├── prepare.sh              # Stages Plasma/Breeze bridge + Android package source, runs patches
│       ├── patch_subtitlecomposer.py # Qt6 APK, GLES 3.0, file dialogs, DBus/private-header/OpenSSL guards
│       ├── ci_build.sh             # Thin wrapper calling qt-common/build-qt-app.sh subtitlecomposer
│       └── android/                # Manifest, build.gradle, SubtitleComposerActivity.java, C++ bridge, adaptive icons
│   └── okular/                     # Okular adapter (com.anything.okular)
│       ├── app.conf                # Manifest (breeze_icons, breeze_style, kf6_extra, poppler, doc_deps)
│       ├── prepare.sh              # Stages Plasma/Breeze bridge + Android package source, runs patches
│       ├── patch_okular.py         # Desktop shell + okularpart/generator plugin patches, intents, menus
│       ├── ci_build.sh             # Thin wrapper calling qt-common/build-qt-app.sh okular
│       └── android/                # Manifest, build.gradle, OkularActivity.java, C++ bridge, adaptive icons
│   ├── kalzium/                    # Kalzium adapter (com.anything.kalzium)
│   │   ├── app.conf                # Manifest (breeze_icons, breeze_style, kf6_extra incl. Plotting/UnitConversion)
│   │   ├── prepare.sh              # Stages Plasma/Breeze bridge + Android package source, runs patches
│   │   ├── patch_kalzium.py        # Qt6 APK, KF6 optional deps, state-machine replacement, data paths, hidden actions
│   │   ├── ci_build.sh             # Thin wrapper calling qt-common/build-qt-app.sh kalzium
│   │   └── android/                # Manifest, build.gradle, KalziumActivity.java, C++ bridge, adaptive icons
│   ├── kstars/                     # KStars adapter (com.anything.kstars)
│   │   ├── app.conf                # Manifest (breeze_icons, breeze_style, kf6_extra, eigen3, kstars)
│   │   ├── prepare.sh              # Stages Plasma/Breeze bridge + Android package source, runs patches
│   │   ├── patch_kstars.py         # Qt6 desktop KStars, CMake guards, KSPaths data, QQuickWidget, hidden actions
│   │   ├── ci_build.sh             # Thin wrapper calling qt-common/build-qt-app.sh kstars
│   │   └── android/                # Manifest, build.gradle, KStarsActivity.java, C++ bridge, adaptive icons
│   └── labplot/                    # LabPlot adapter (com.anything.labplot)
│       ├── app.conf                # Manifest (breeze_icons, breeze_style, kf6_extra, eigen3, gsl, discount, poppler, labplot)
│       ├── prepare.sh              # Stages Plasma/Breeze bridge + Android package source, runs patches
│       ├── patch_labplot.py        # Qt6 desktop LabPlot, X11-free QADS, CMake guards, Android bridge, hidden actions
│       ├── ci_build.sh             # Thin wrapper calling qt-common/build-qt-app.sh labplot
│       └── android/                # Manifest, build.gradle, LabPlotActivity.java, C++ bridge, adaptive icons
│   ├── calligrawords/              # Calligra Words adapter (com.anything.calligrawords)
│   │   ├── app.conf                # Manifest (breeze_icons, breeze_style, kf6_extra, eigen3, gsl, calligra)
│   │   ├── prepare.sh              # Stages shared Plasma/Breeze bridge + thin Calligra wrapper + Android package
│   │   ├── patch_calligrawords.py  # Idempotent app-specific wrapper patches
│   │   ├── ci_build.sh             # Thin wrapper calling qt-common/build-qt-app.sh calligrawords
│   │   └── android/                # Manifest, build.gradle, CalligraWordsActivity.java, C++ bridge, adaptive icons
│   ├── calligrasheets/             # Calligra Sheets adapter (com.anything.calligrasheets)
│   ├── calligrastage/              # Calligra Stage adapter (com.anything.calligrastage)
│   ├── calligrakarbon/             # Karbon adapter (com.anything.calligrakarbon)
│   └── calligraplan/               # Calligra Plan 4.0.1 adapter (com.anything.calligraplan)
└── .github/workflows/
    └── build.yml                   # GitHub Actions CI matrix (arm64-v8a + x86_64) & releases
```

## Capabilities

- **Rendering & Acceleration**: OpenGL ES 3.0 with persistent YUV `glTexSubImage2D` textures, BT.601/709/2020 shaders, and Android `MediaCodec` hardware decode/encode (`h264`, `hevc`, `vp8`, `vp9`, `av1`).
- **Full Codec Stack**: Built-in `ffmpeg`, `ffprobe`, and `ffplay` (`SDL2`) plus `libx264`, `libx265`, `libvpx` (VP8/VP9), `libsvtav1`, `libmp3lame`, `libvorbis`, `libopus`, `libtheora`, `libass`/`libfribidi`, and all built-in FFmpeg codecs (`dnxhd`, `prores_ks`, `ffv1`, `mpeg2video`, `aac`, `ac3`, `alac`, `flac`, etc.).
- **Effects & Transitions**: MLT v7.42.0 with `avformat`, `avfilter`, `glaxnimate-qt6`, `frei0r` v3.10.0 (including Cairo plugins where enabled), `vid.stab`, `rubberband`, `fftw3` (`audiospectrum`, `dance`, `lightshow`), `sdl2_audio`, `plus`/`plusgpl`, `normalize`, `oldfilm`, and `xml`.
- **Native KDE Styling & Popup Window Management**: Loads cross-compiled KDE Breeze 6 `QStyle` (`breeze6`) for 1:1 desktop Kdenlive menus, context menus, margins, and widgets (with exact `breezemetrics.h` Fusion fallback). Popups and dialogs are hosted in an in-process Breeze/KWin-styled window manager (`PlasmaPopupWM`) with painted vector buttons, 4-edge/corner resize, double-click/top-edge maximize, modal dimming, and Escape/Back stack handling.
  - *Note on KWin*: Real KDE KWin 6 cannot run as an in-process Android popup manager because upstream KWin hard-requires `Qt6WaylandClientPrivate`, `XCB`, `KDecoration3`, `KGlobalAccelD`, `Canberra`, `Vulkan glslc`, `Wayland`, and `libinput`, and operates as a standalone compositor process.
- **Android UX**: Sticky edge-to-edge immersive mode (overrides `QtWindowInsetsController.showNormal()` / `showExpanded()` to eliminate click/key system bar flashes), configurable hold-to-right-click (`135–4000 ms`, fires without lifting), keyboard shortcut normalization (`Shift+=` → `+`, bare `Backspace` → `Delete` outside text inputs, aggregate `META_*_ON` flags), and writable POSIX file dialogs.

## Building

Inside `invent-registry.kde.org/sysadmin/ci-images/android-qt611-ci:latest`:

```bash
./build.sh kdenlive --abi arm64-v8a
./build.sh kdenlive --abi x86_64
./build.sh glaxnimate --abi arm64-v8a
./build.sh glaxnimate --abi x86_64
./build.sh kate --abi arm64-v8a
./build.sh kate --abi x86_64
./build.sh kalzium --abi arm64-v8a
./build.sh kalzium --abi x86_64
./build.sh kstars --abi arm64-v8a
./build.sh kstars --abi x86_64
./build.sh labplot --abi arm64-v8a
./build.sh labplot --abi x86_64
./build.sh calligrawords --abi arm64-v8a
./build.sh calligrawords --abi x86_64
./build.sh calligrasheets --abi arm64-v8a
./build.sh calligrasheets --abi x86_64
./build.sh calligrastage --abi arm64-v8a
./build.sh calligrastage --abi x86_64
./build.sh calligrakarbon --abi arm64-v8a
./build.sh calligrakarbon --abi x86_64
./build.sh calligraplan --abi arm64-v8a
./build.sh calligraplan --abi x86_64
```

- `arm64-v8a` uses the prebuilt Qt6/KF6 prefix shipped in `android-qt611-ci` (`/home/user/android-arm64-clang`).
- `x86_64` bootstraps the `android-x86_64-clang` Qt6/KF6 prefix via Craft binary cache (`files.kde.org/craft/Qt6`) and caches it under `.kdenlive-cache/x86_64`.
- Every APK is strictly single-ABI (`kdenlive-arm64-v8a.apk`, `kdenlive-x86_64.apk`, `glaxnimate-arm64-v8a.apk`, `glaxnimate-x86_64.apk`, `kate-arm64-v8a.apk`, `kate-x86_64.apk`, `subtitlecomposer-*.apk`, `okular-*.apk`, `kalzium-*.apk`, `kstars-*.apk`, `labplot-*.apk`, `calligrawords-*.apk`, `calligrasheets-*.apk`, `calligrastage-*.apk`, `calligrakarbon-*.apk`, `calligraplan-*.apk`); universal APKs are never produced.

### GitHub Actions CI Directives

`.github/workflows/build.yml` builds separate per-ABI APKs (`arm64-v8a` and `x86_64`) and accepts `artcraft-android`-style commit directives on `push`:

- `[ci: kdenlive, arm]` — build `arm64-v8a` only
- `[ci: kdenlive, amd]` — build `x86_64` only
- `[ci: kdenlive, both]` — build both `arm64-v8a` and `x86_64`
- `[ci: glaxnimate, both]` — build Glaxnimate for both ABIs (comma/space separated apps select multiple, e.g. `[ci: kdenlive, glaxnimate, both]`)
- `[build: ...]` — alias for `[ci: ...]`
- `[arch: arm|amd|both]` / `[abi: arm|amd|both]` — override target ABIs
- `[skip ci]`, `[ci skip]`, `[ci: none]`, `[build: none]` — skip the build
- `workflow_dispatch` (`apps`, `arch`, `publish_release`, `release_tag`, `version_name`, `version_code`)
- `v*` tag pushes — build both ABIs and publish a GitHub Release with signed APKs, `SHA256SUMS.txt`, and `THIRD_PARTY_NOTICES.md`

## Adding Another Qt/KF6 App

1. Create `adapters/<app>/app.conf` defining `APP_NAME`, `APP_TITLE`, `APP_ID`, `UPSTREAM_GIT`, `BUILD_TARGETS`, `MAIN_TARGET`, `APK_FILENAME` (leave empty to derive `<app>-<abi>.apk`), `ANDROID_PKG_DIR`, `QT_FEATURES`, `EXTRA_CMAKE_ARGS`, and `CRAFT_PKGS`.
2. Create `adapters/<app>/prepare.sh` to copy `qt-common/plasma_android.h`, apply any app-specific patches, and stage `adapters/<app>/android/`.
3. Add `<app>` to `ALL_APPS` in `.github/workflows/build.yml` so both ABIs build in the matrix.

## Android Integration (all apps)

- **Shared top bar fix**: `qt-common/plasma_android.h` sets `Qt::AA_DontUseNativeMenuBar` and enforces a visible in-window `QMenuBar` plus primary `QToolBar` (`mainToolBar`/`extraToolBar`) on Android, where Qt 6.11 otherwise defaults `QMenuBar` to an unreachable native platform menu under the apps' `NoActionBar` theme.
- **Shared edge-to-edge insets**: `qt-common/android/java/com/anything/common/PlasmaInsetsHelper.java` (staged into every app) keeps content padded inside system bars/cutout/IME whenever immersive mode is off on Android 15+ enforced edge-to-edge, while keeping fullscreen edge-to-edge content when immersive mode is on.
- **Shared All Files Access**: `qt-common/android/java/com/anything/common/StoragePermissionHelper.java` is staged into every app by `qt-common/build-qt-app.sh`. Each Activity calls it from `onCreate`/`onResume` to request `MANAGE_EXTERNAL_STORAGE` once (API 30+, with `ACTION_MANAGE_APP_ALL_FILES_ACCESS_PERMISSION` and fallback `ACTION_MANAGE_ALL_FILES_ACCESS_PERMISSION`) or `READ/WRITE_EXTERNAL_STORAGE` (API 28-29), guarded in `SharedPreferences` so declined users are not re-prompted. The shared **Android Settings** dialog shows an **All Files Access** status line and **Grant All Files Access** button.
- **Manifests**: all adapters declare `MANAGE_EXTERNAL_STORAGE`, `READ_MEDIA_VIDEO`, `READ_MEDIA_AUDIO`, `READ_MEDIA_IMAGES`, `READ_EXTERNAL_STORAGE` (`maxSdkVersion=32`), `WRITE_EXTERNAL_STORAGE` (`maxSdkVersion=29`), and `requestLegacyExternalStorage="true"`.

## Signing & Releases

- Package IDs: `com.anything.kdenlive` (Kdenlive), `com.anything.glaxnimate` (Glaxnimate), `com.anything.kate` (Kate), `com.anything.subtitlecomposer` (Subtitle Composer), `com.anything.okular` (Okular), `com.anything.kalzium` (Kalzium), `com.anything.kstars` (KStars), `com.anything.labplot` (LabPlot), `com.anything.calligrawords` (Calligra Words), `com.anything.calligrasheets` (Calligra Sheets), `com.anything.calligrastage` (Calligra Stage), `com.anything.calligrakarbon` (Karbon), and `com.anything.calligraplan` (Calligra Plan), `arm64-v8a` and `x86_64`, `minSdk = 28`, `targetSdk = 36`.
- Persistent release signing uses the checked-in builder keystore `keys/kde-android-builder.jks` with `keys/.keystore-password` (alias `kdenliveandroid`), matching the `artcraft-android` convention. CI restores `KDENLIVE_KEYSTORE_BASE64` / `KDENLIVE_KEYSTORE_PASSWORD` / `KDENLIVE_KEY_ALIAS` / `KDENLIVE_KEY_PASSWORD` secrets over it when configured and validates the keystore before building; tag/release builds fail hard if no persistent keystore is available (no ephemeral fallback on release tags).
- All adapters configure `signingConfigs.release` with `enableV1Signing = enableV2Signing = enableV3Signing = enableV4Signing = true`; `qt-common/build-qt-app.sh` accepts a Gradle-signed release APK or falls back to `zipalign` + `apksigner` (v1–v4), then verifies with `apksigner verify --verbose --min-sdk-version 21 --print-certs` (v1/v2/v3 required, certificate SHA-256 `B5:BB:D2:D5:1C:13:D3:FD:08:A9:05:23:92:72:2E:54:F7:3B:6F:71:8F:D1:82:66:26:52:17:6B:5F:FD:18:CC`).
- Pushing a `v*` tag (or running `workflow_dispatch` with `publish_release=true` and `release_tag`) publishes a signed GitHub Release with per-ABI APKs, combined `SHA256SUMS.txt`, and [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
- Default `versionName`: `27.03.70-android-unofficial` (Kdenlive, Kate, Okular, Kalzium, KStars, Calligra Words, Calligra Sheets, Calligra Stage, Karbon), `4.0.1-android-unofficial` (Calligra Plan), `0.6.70-android-unofficial` (Glaxnimate), `0.8.2-android-unofficial` (Subtitle Composer), and `3.0.80-android-unofficial` (LabPlot), overridable via workflow inputs.

## License & Notices

The build scripts and adapter code in this repo are MIT-licensed (see [LICENSE](LICENSE)). The compiled APKs combine GPLv2+/GPLv3/LGPL upstream software (including Kdenlive, Glaxnimate, Kate, KTextEditor, Subtitle Composer, Okular, Kalzium, KStars, LabPlot, Calligra, Calligra Plan, KChart6/KGantt6 (KDiagram), QRtfReader, Boost headers, OpenSSL, GSL, liborigin, Qt-Advanced-Docking-System, MCAP, dbc_parser_cpp, Vector BLF, QXlsx, Eigen3, Poppler, DjVuLibre, ebook-tools, Discount, FFmpeg `--enable-gpl --enable-version3`, `libx264`, `libx265`, `vid.stab`, Frei0r, Rubber Band, FFTW3, MLT, Potrace, OpenAL Soft, Termux PRoot runtime, KDE Frameworks 6, Breeze 6, and Qt 6) and are distributed under GPLv3 terms — see [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
