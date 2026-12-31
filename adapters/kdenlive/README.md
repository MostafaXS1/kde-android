# Kdenlive Adapter (`kdenlive-android`)

Port of [KDE Kdenlive](https://invent.kde.org/multimedia/kdenlive) to Android (`arm64-v8a` and `x86_64`, separate per-ABI APKs) built on top of the shared [`qt-common/`](../../qt-common/) Qt6/KF6 Android builder.

## Files

- `app.conf` — Declarative manifest consumed by `qt-common/build-qt-app.sh`.
- `prepare.sh` — Copies `qt-common/plasma_android.h` and `android_render.h`, runs `patch_kdenlive.py`, and stages `android/`.
- `patch_kdenlive.py` — Kdenlive-specific patches: OpenGL ES 3.0 + MediaCodec JVM bridge, persistent YUV textures + BT.2020 shader, Android `libmelt.so`/`libffmpeg.so`/`libffprobe.so`/`libffplay.so` resolution, in-process export hooks, Android `QFileDialog`, MediaCodec transcode/proxy presets, `Splash.qml`/`Simplesplash.qml` banner + ComboBox widths, `KCompletionBox` deadlock guard, drag hotspot fixes, and startup timeline readout fix.
- `android_render.h` — In-process MLT render bridge replacing desktop `kdenlive_render` subprocess IPC.
- `android/` — `AndroidManifest.xml`, `build.gradle`, `KdenliveActivity.java`, launcher icon, and styles.
- `ci_build.sh` — Thin wrapper calling `qt-common/build-qt-app.sh kdenlive`.
