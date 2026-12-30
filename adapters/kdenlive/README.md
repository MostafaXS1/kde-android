# Kdenlive Android Adapter

Port of [KDE Kdenlive](https://invent.kde.org/multimedia/kdenlive) to Android (`arm64-v8a`) inside the `kdenlive-android` fork of `artcraft-android`.

## Architecture (informed by Krita's official Android port)

Krita's official Android packaging (`packaging/android/apk/`) proved the blueprint for shipping Qt + MLT apps on Android:

1. **Prebuilt KDE Qt6/NDK CI container** (`invent-registry.kde.org/sysadmin/ci-images/android-qt611-ci:latest`):
   Provides Qt 6.11.2, Android NDK r30 (`30.0.16248370`), SDK 36, CMake 3.30.5, Ninja, host Qt6 tools (`/opt/nativetooling`), host KF6 `kconfig_compiler_kf6` (`/opt/nativetooling6`), and prebuilt Craft base libraries for `android-arm64-clang`.
2. **Android plugin extraction (`lib_mltplugin_*.so`)**:
   Android only extracts shared libraries from `lib/<abi>/` matching `lib*.so` with `useLegacyPackaging = true`. Like Krita's `copyMltPlugins` Gradle task, MLT modules are renamed `libmlt*.so` -> `lib_mltplugin_*.so`, and `mlt_repository.c` is patched on `__ANDROID__` to only `dlopen()` MLT plugins instead of scanning 150+ unrelated Qt/KF6 libraries in `nativeLibraryDir`.
3. **Java `QtActivity` host (`KdenliveActivity.java`)**:
   Sets `MLT_REPOSITORY`, `MLT_DATA`, `MLT_PROFILES_PATH`, `MLT_PRESETS_PATH`, `MLT_AVFORMAT_HWACCEL=mediacodec`, `XDG_DATA_DIRS`, `FONTCONFIG_FILE`, `HOME`, and `TMPDIR` via `Os.setenv()` before `super.onCreate()` loads native libraries, extracts version-stamped APK assets (`mlt-7`, `kdenlive`, `etc`, `icons`) into app-private storage, enables sticky immersive mode, and probes available hardware `MediaCodec` decoders/encoders.

## GPU Acceleration & Rendering Optimizations

Informed by open-source Android video editors (Media3/ExoPlayer, Grafika, GPUVideo-android) and MLT/Kdenlive internals:

- **FFmpeg MediaCodec hardware decode & encode**: `build_ffmpeg_mediacodec.sh` compiles FFmpeg with `--enable-mediacodec --enable-jni` plus `h264_mediacodec`, `hevc_mediacodec`, `vp8_mediacodec`, `vp9_mediacodec`, and `av1_mediacodec` decoders and `h264_mediacodec`/`hevc_mediacodec` encoders. `src/main.cpp` registers the JVM via `av_jni_set_java_vm()` before MLT initializes.
- **MLT `mediacodec` hwaccel backend**: `patch_mlt.py` adds native `mediacodec` selection to `src/modules/avformat/producer_avformat.c` (`AV_PIX_FMT_MEDIACODEC` / `AV_HWDEVICE_TYPE_MEDIACODEC`, with safe fallback to software decoding when a stream fails hardware decode).
- **Qt Quick + OpenGL ES 3.0**: `src/main.cpp` switches Android from `Qt::AA_UseDesktopOpenGL` to `Qt::AA_UseOpenGLES` + `QSurfaceFormat::OpenGLES` 3.0 (with automatic fallback) sharing one hardware EGL context (`Qt::AA_ShareOpenGLContexts`).
- **Persistent GPU YUV textures in `OpenGLVideoWidget`**: Upstream `openglvideowidget.cpp` calls `glDeleteTextures` + `glGenTextures` + `glTexImage2D` on every single video frame. `patch_kdenlive.py` reuses persistent Y/U/V textures via `glTexSubImage2D` (reallocating only when frame dimensions or interpolation mode change) and adds BT.2020 colorspace conversion alongside BT.601 and BT.709 in the GLSL ES fragment shader.
