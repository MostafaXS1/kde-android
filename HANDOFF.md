# ADB Pending Queue

**ADB access was re-allowed by the user on 2027-01-01.**
The device-side verification/cleanup items queued below may be executed when appropriate (keep zero `/sdcard` writes and clean `/data/local/tmp`).

## ADB_PENDING_T005b
- Device cleanup from Glaxnimate UI testing:
  - Remove `/data/local/tmp/glaxnimate-t005b/glaxnimate.apk` (and directory).
  - Delete scratch APK/PNG copies once verification completes.
  - Restore display sleep setting: `stay_on_while_plugged_in` was originally `0`, currently `7` (`svc power stayon false` / `settings put global stay_on_while_plugged_in 0`).
  - Confirm `accelerometer_rotation=1` and `user_rotation=0`.
- Complete live crash/UI stress test on final `com.anything.glaxnimate` v715 (`94fcaab1`):
  - Menus (`File`/`Edit`/`View`/`Object`/`Help`), drawing/brush, timeline playback, dock switching, Android Settings dialog open/close (immersive off/on preserving topbar), Open/Save dialog default directory `/storage/emulated/0` + default format filter, save `.rawr` & reopen, back button, 500 ms long-press right-click, portrait/landscape rotation, force-stop/relaunch.
  - Direct visual PNG inspection of screenshots (not OCR-only), plus `logcat -b crash` / main log check for FATAL/SIGSEGV/SIGABRT/ANR/Tombstone/dlopen failures.
- Constraints: zero `/sdcard` writes/deletions; keep `/data` free space healthy by installing/removing one APK at a time.

## ADB_PENDING_T005c
- Install rebuilt `arm64-v8a` APKs for `kdenlive`, `kate`, `subtitlecomposer`, `okular` one at a time after CI green.
- Verify `cmd package query-activities -a android.intent.action.VIEW -d file:///storage/emulated/0/<name>` matrix for `.mp4`, `.kdenlive`, `.pdf`, `.epub`, `.srt`, `.ass`, `.rawr`, `.svg`, `.py`, `.txt`, `.png`, `.zip`, `.docx`:
  - Only appropriate app(s) resolve; `.zip`, `.docx` resolve none of the 5; `.mp4` resolves Kdenlive only; `.pdf`/`.epub` Okular only; `.srt`/`.ass` SubtitleComposer only; `.py` Kate only; `.kdenlive` Kdenlive only.
- Verify runtime guards reject wrong-extension explicit `am start -a VIEW -d file:///...wrong.ext` with `Log.w` + Toast and zero crash, while valid filetypes still open.
- Verify Open dialogs default to `/storage/emulated/0` and own-type file filters (`All files (*)` secondary/last only).
- Verify top bar (`QMenuBar` + `QToolBar` + Android Settings button), All Files Access prompt/toggle, zero crashes/ANRs, then clean `/data/local/tmp` and restore device settings.

## ADB_PENDING_T006
- Install rebuilt `kalzium-arm64-v8a.apk` when user re-allows ADB; verify cold launch, full desktop `QMenuBar`/`QToolBar` + `Android` Settings button, periodic table rendering with bundled element data, element details dialog, isotope table, calculators, plot data, glossary, R/S phrases, tables, export dialog default `/storage/emulated/0` + image filter, disabled Molecular Editor/Convert actions hidden, All Files Access flow, rotation/back button, zero FATAL/crash, and cleanup (`/data/local/tmp` APK + restore `stay_on_while_plugged_in=0`/rotation). Zero `/sdcard` writes.

## ADB_PENDING_T007
- Install `kstars-arm64-v8a.apk` from CI on `SM-X216B`; verify cold launch + bundled asset extraction (`/data/user/0/com.anything.kstars/files/{kstars,citydb.sqlite,skycultures.sqlite}`), QPainter sky map rendering (no black screen/crash), time/location simulation, Find Object, What's Up Tonight, Altitude vs Time, Sky Calendar, FOV/settings dialogs, What's Interesting QML panel, hidden disabled INDI/Ekos/FITS/XPlanet/Script actions, non-immersive system-bar bordered inset layout, Android Settings immersive toggle + hold-to-right-click, All Files Access flow, Open/Save image export filters + `/storage/emulated/0`, back button, rotation, and zero FATAL/crash logs; clean `/data/local/tmp` afterwards.

## ADB_PENDING_T008
- Install `labplot-arm64-v8a.apk` from CI on `SM-X216B`; verify cold launch + bundled asset extraction (`/data/user/0/com.anything.labplot/files/{functions.json,splash.png,colormaps,themes,examples,icons/breeze/breeze-icons-dark.rcc}`), full desktop Widgets/KXmlGui UI (project explorer/properties docks, worksheet with Cartesian plot, spreadsheet/matrix, notes, Breeze 6 `QStyle`, Android Settings toolbar button), GSL/Eigen3 analysis/fitting, Discount Markdown notes, Poppler PDF/SVG/PNG export, Open/Save dialogs defaulting to `/storage/emulated/0` with LabPlot project filter first, non-immersive system-bar inset border, rotation/back button, zero FATAL/crash logs, and cleanup (`/data/local/tmp` APK + restore `stay_on_while_plugged_in=0`, `accelerometer_rotation=1`, `user_rotation=0`). Zero `/sdcard` writes.
- Note: user requested direct ADB install of all 7 earlier apps from run `53165381982` (workflow_dispatch `apps=all`, `arch=arm64-v8a`) — all 7 (`kalzium`, `kstars`, `okular`, `subtitlecomposer`, `kate`, `glaxnimate`, `kdenlive`) installed successfully with persistent cert and `stay_on=0/accel=1/rot=0` restored; APKs/chunks deleted immediately.

## ADB_PENDING_T009
- Install `calligrawords-arm64-v8a.apk`, `calligrasheets-arm64-v8a.apk`, `calligrastage-arm64-v8a.apk`, `calligrakarbon-arm64-v8a.apk`, and `calligraplan-arm64-v8a.apk` one at a time from CI on `SM-X216B`; verify cold launch + bundled asset extraction (`/data/user/0/com.anything.calligra*/files/{calligra,calligrawords,calligrasheets,calligrastage,karbon,calligraplan,kxmlgui5,icons}`), full desktop Widgets/KXmlGui UI (`QMenuBar`+`QToolBar`+Android Settings button, Breeze 6 `QStyle`, PlasmaPopupWM), open/save dialogs defaulting to `/storage/emulated/0` with own filetype filters first + `All files (*)` last, ODF/OOXML/RTF/CSV/SVG round-trips and Plan `.plan` save/open + template creation, `ACTION_VIEW`/`ACTION_EDIT` MIME + file fallback + runtime wrong-extension rejection (Log.w + Toast), non-immersive system-bar inset border, rotation/back button, zero FATAL/crash logs, and cleanup (`/data/local/tmp` APK + restore `stay_on_while_plugged_in=0`, `accelerometer_rotation=1`, `user_rotation=0`). Zero `/sdcard` writes.
- Not ported (verified upstream status): Braindump requires Qt6WebEngine (unavailable on Android Craft; disabled upstream in release builds); Kexi (`office/kexi` master) is Qt5/KF5-only (`QT_MIN_VERSION 5.12.0`, `KF5_MIN_VERSION 5.68.0`) and cannot build without a major port. CalligraPlan (`office/calligraplan` 4.0.1, Qt6/KF6 6.3+) is ported as `adapters/calligraplan`.
