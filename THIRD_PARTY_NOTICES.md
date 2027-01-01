# Third-Party Notices & License Attribution

**kde-android** is an **unofficial** community Android port and build system for KDE Kdenlive (`com.anything.kdenlive`), KDE Glaxnimate (`com.anything.glaxnimate`), KDE Kate (`com.anything.kate`), KDE Subtitle Composer (`com.anything.subtitlecomposer`), KDE Okular (`com.anything.okular`), KDE Kalzium (`com.anything.kalzium`), KDE KStars (`com.anything.kstars`), and KDE LabPlot (`com.anything.labplot`). It is not affiliated with, sponsored by, or endorsed by KDE e.V. or the upstream teams.

The build scripts and adapter code in this repository are licensed under the MIT License (see [LICENSE](LICENSE)). The compiled APKs distribute combined work under **GPL-3.0-or-later** due to GPLv3/GPLv2+ upstream components listed below.

## Corresponding Source

All build scripts, patches, and exact dependency versions used to produce the APKs (`arm64-v8a` and `x86_64`) are published in this repository:
- Repository: https://github.com/MostafaXS1/kde-android
- Build driver: `qt-common/build-qt-app.sh` and `qt-common/build_*.sh`
- Kdenlive patches: `adapters/kdenlive/patch_kdenlive.py`, `adapters/kdenlive/android_render.h`, `qt-common/plasma_android.h`
- Glaxnimate patches: `adapters/glaxnimate/patch_glaxnimate.py`, `qt-common/plasma_android.h`
- Kate patches & Termux/PRoot bridge: `adapters/kate/patch_kate.py`, `adapters/kate/android/`, `qt-common/patch_ktexteditor.py`
- Subtitle Composer patches & Android bridge: `adapters/subtitlecomposer/patch_subtitlecomposer.py`, `adapters/subtitlecomposer/android/`, `qt-common/build_openal.sh`
- Okular patches & Android bridge: `adapters/okular/patch_okular.py`, `adapters/okular/android/`, `qt-common/build_poppler.sh`, `qt-common/build_doc_deps.sh`, `qt-common/patches/djvulibre-3.5.30-cmake.patch`
- Kalzium patches & Android bridge: `adapters/kalzium/patch_kalzium.py`, `adapters/kalzium/android/`, `qt-common/build_kf6_extra.sh` (KPlotting/KUnitConversion)
- KStars patches & Android bridge: `adapters/kstars/patch_kstars.py`, `adapters/kstars/android/`, `qt-common/build_eigen3.sh` (Eigen 3.4.0), `qt-common/build_kf6_extra.sh` (KPlotting/KNewStuff/KNotifyConfig)
- LabPlot patches & Android bridge: `adapters/labplot/patch_labplot.py`, `adapters/labplot/android/`, `qt-common/build_gsl.sh` (GSL 2.7.0), `qt-common/build_discount.sh` (Discount 3.0.2.0)
- MLT patches: `qt-common/patch_mlt.py`

## Bundled Upstream Components

| Component | License | Upstream Source |
|---|---|---|
| **Kdenlive** | GPL-3.0-only OR LicenseRef-KDE-Accepted-GPL | https://invent.kde.org/multimedia/kdenlive |
| **MLT** (`v7.42.0`) | LGPL-2.1-or-later / GPL-2.0-or-later (plusgpl, vidstab, rubberband) | https://github.com/mltframework/mlt |
| **FFmpeg** (`7.1.1`, `--enable-gpl --enable-version3`) | GPL-3.0-or-later | https://ffmpeg.org/releases/ |
| **x264** | GPL-2.0-or-later | https://code.videolan.org/videolan/x264 |
| **x265** (`Release_4.1`) | GPL-2.0-or-later | https://bitbucket.org/multicoreware/x265_git |
| **vid.stab** (`v1.1.2`) | GPL-2.0-or-later | https://github.com/georgmartius/vid.stab |
| **Frei0r** (`v3.10.0`) | GPL-2.0-or-later | https://github.com/dyne/frei0r |
| **Rubber Band** (`v4.0.0`) | GPL-2.0-or-later | https://github.com/breakfastquay/rubberband |
| **FFTW3** (`3.3.10`) | GPL-2.0-or-later | https://www.fftw.org/ |
| **Glaxnimate** | GPL-3.0-or-later | https://invent.kde.org/graphics/glaxnimate |
| **Kate** (`27.03.70`) | LGPL-2.0-or-later / GPL-2.0-or-later | https://invent.kde.org/utilities/kate |
| **Subtitle Composer** (`0.8.2`) | GPL-2.0-or-later | https://invent.kde.org/multimedia/subtitlecomposer |
| **Okular** (`27.03.70`) | GPL-2.0-or-later | https://invent.kde.org/graphics/okular |
| **Kalzium** (`27.03.70`) / **libscience** | GPL-2.0-or-later | https://invent.kde.org/education/kalzium |
| **KStars** (`3.8.7` upstream / `27.03.70` Android versionName) and bundled astronomical data | GPL-2.0-or-later (data includes public-domain Tycho-2/NOMAD/OpenNGC entries and GPLv2+-compatible Stellarium sky cultures) | https://invent.kde.org/education/kstars |
| **LabPlot** (`3.0.80`) | GPL-2.0-or-later | https://invent.kde.org/education/labplot |
| **Calligra** (`27.03.70`: Words, Sheets, Stage, Karbon) | GPL-2.0-or-later / LGPL-2.0-or-later (mixed components) | https://invent.kde.org/office/calligra |
| **Calligra Plan** (`4.0.1`) | GPL-2.0-or-later / LGPL-2.0-or-later (mixed components) | https://invent.kde.org/office/calligraplan |
| **KDiagram** (`3.0.1`: KChart6, KGantt6) | GPL-2.0-or-later / LGPL-2.0-or-later | https://invent.kde.org/graphics/kdiagram |
| **QRtfReader** (`1.0.0`) | BSD-2-Clause | https://invent.kde.org/libraries/qrtfreader |
| **Boost** (`1.86.0`, header-only build-time multi_index) | BSL-1.0 | https://www.boost.org/ |
| **OpenSSL** (Craft Android prefix) | Apache-2.0 | https://www.openssl.org/ |
| **GSL** (`2.7.0`, ampl CMake fork, linked statically) | GPL-3.0-or-later | https://www.gnu.org/software/gsl/ / https://github.com/ampl/gsl |
| **liborigin** (`3.0.4`, bundled in LabPlot, linked statically) | GPL-2.0-or-later | https://sourceforge.net/projects/liborigin/ |
| **Qt-Advanced-Docking-System** (`2.4.x`/LabPlot bundled, linked statically) | LGPL-2.1-or-later / GPL-3.0-or-later | https://github.com/githubuser0xFFFF/Qt-Advanced-Docking-System |
| **MCAP** (`1.4.0` headers, bundled in LabPlot) | MIT | https://github.com/foxglove/mcap |
| **dbc_parser_cpp** (`0.5.0`, bundled in LabPlot) | MIT | https://github.com/astand/dbc_parser_cpp |
| **Vector BLF** (`2.4.2`, bundled in LabPlot) | GPL-3.0-or-later | https://github.com/TobiasLorenz/vector_blf |
| **QXlsx** (`1.5.1`, bundled in LabPlot when Qt6::GuiPrivate available) | MIT | https://github.com/QtExcel/QXlsx |
| **Eigen** (`3.4.0`, header-only) | MPL-2.0 | https://gitlab.com/libeigen/eigen |
| **KPlotting** / **KUnitConversion** / **KNewStuff** / **KNotifyConfig** (`v6.33.0`) | LGPL-2.0-or-later / LGPL-2.1-or-later | https://invent.kde.org/frameworks/kplotting / https://invent.kde.org/frameworks/kunitconversion / https://invent.kde.org/frameworks/knewstuff / https://invent.kde.org/frameworks/knotifyconfig |
| **Poppler** (`26.12.0`, Qt6 frontend) | GPL-2.0-or-later | https://poppler.freedesktop.org/ |
| **DjVuLibre** (`3.5.30`) | GPL-2.0-or-later | https://djvu.sourceforge.net/ |
| **ebook-tools** (`0.2.2`) / **libzip** (`1.11.3`) | BSD-2-Clause / BSD-3-Clause | http://sourceforge.net/projects/ebook-tools / https://libzip.org/ |
| **Discount** (`3.0.2.0`) | BSD-3-Clause | https://www.pell.portland.or.us/~orc/Code/discount/ |
| **kdegraphics-mobipocket** (`3.0.0`) | LGPL-2.0-or-later | https://invent.kde.org/graphics/kdegraphics-mobipocket |
| **URW++ base 35 fonts** (`20200910`, OTF base-14 subset) | AGPL-3.0-or-later (with font embedding exception) | https://github.com/ArtifexSoftware/urw-base35-fonts |
| **KTextEditor** (`v6.33.0`) | LGPL-2.0-or-later | https://invent.kde.org/frameworks/ktexteditor |
| **Termux PRoot runtime** (`proot`, `libtalloc`, `libandroid-shmem`, `xz-utils`, `liblzma`) | GPL-2.0-or-later / LGPL-2.1-or-later / MIT | https://github.com/termux/proot / https://packages.termux.dev/ |
| **Termux app & proot-distro images** (downloaded at user request, not bundled in APK) | GPL-3.0-only / GPL-3.0-or-later | https://github.com/termux/termux-app / https://github.com/termux/proot-distro |
| **ThorVG** (bundled with Glaxnimate) | MIT | https://github.com/thorvg/thorvg |
| **Potrace** (`1.16`, bundled with Glaxnimate) | GPL-2.0-or-later | https://potrace.sourceforge.net/ |
| **Noto Emoji** (`v2.051`, bundled with Glaxnimate) / **Twemoji** (`jdecked/twemoji`, downloaded in-app on user request) | Apache-2.0 / CC-BY-SA-4.0 | https://github.com/googlefonts/noto-emoji / https://github.com/jdecked/twemoji |
| **KDE Breeze Icons** (`v6.33.0`) | LGPL-3.0-or-later | https://invent.kde.org/frameworks/breeze-icons |
| **libvpx** (`1.15.2`) | BSD-3-Clause | https://github.com/webmproject/libvpx |
| **SVT-AV1** (`v2.3.0`) | BSD-3-Clause-Clear | https://github.com/AOMediaCodec/SVT-AV1 |
| **libmp3lame** (`3.100`) | LGPL-2.1-or-later | https://lame.sourceforge.io/ |
| **libogg** (`1.3.5`) | BSD-3-Clause | https://github.com/xiph/ogg |
| **libvorbis** (`1.3.7`) | BSD-3-Clause | https://github.com/xiph/vorbis |
| **libopus** (`1.5.2`) | BSD-3-Clause | https://opus-codec.org/ |
| **libtheora** (`1.1.1`) | BSD-3-Clause | https://www.theora.org/ |
| **libass** / **fribidi** | ISC / LGPL-2.1-or-later | https://github.com/libass/libass / https://github.com/fribidi/fribidi |
| **pixman** (`0.44.2`) / **Cairo** (`1.18.2`) | MIT / (LGPL-2.1-only OR MPL-1.1) | https://gitlab.freedesktop.org/pixman/pixman / https://gitlab.freedesktop.org/cairo/cairo |
| **SDL2** (`2.32.2`) | Zlib | https://github.com/libsdl-org/SDL |
| **OpenAL Soft** (`1.25.2`) | LGPL-2.0-or-later | https://github.com/kcat/openal-soft |
| **KDDockWidgets** (`2.4.1`) | GPL-2.0-only / GPL-3.0-only | https://github.com/KDAB/KDDockWidgets |
| **Qt 6** / **KDE Frameworks 6** / **Breeze** | LGPL-2.1-or-later / LGPL-3.0-or-later / GPL-2.0-or-later | https://invent.kde.org/plasma/breeze / https://invent.kde.org/frameworks |

*Note: Android platform libraries (`libc`, `libm`, `libdl`, `MediaCodec` NDK APIs) are provided by the user's Android OS and not redistributed in the APK.*
