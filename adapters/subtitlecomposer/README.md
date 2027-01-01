# Subtitle Composer Android Adapter (`com.anything.subtitlecomposer`)

Android port of KDE **Subtitle Composer** (`0.8.2`) built with the shared `qt-common/` Qt6/KF6 toolchain.

## Features

- Native KDE **Breeze 6 `QStyle`** + **Breeze Dark** icon theme + `PlasmaPopupWM` (draggable, resizable Breeze/KWin-styled dialogs & popups).
- Subtitle editing: SRT, ASS/SSA, WebVTT, MicroDVD, SubViewer, TMPlayer, MPL2, YouTube SBV captions, VobSub (`.idx`/`.sub`), and all built-in text formats, rich-text styling/classes/voices, timing tools, error checking, waveform, scripts (QJSEngine).
- In-process video/audio playback with **FFmpeg 7.1.1** (Android `MediaCodec` hardware codecs + bundled software codecs + `libass`/`fribidi`) + **OpenAL Soft 1.25.2** (`OpenSL ES`), plus OpenGL ES 3.0 video renderer.
- Subtitle stream demuxing from media containers, automatic video loading alongside subtitles, and `ACTION_VIEW` / `ACTION_EDIT` intents for subtitle and media files (`.srt`, `.ass`, `.ssa`, `.vtt`, `.sub`, `.idx`, video/audio).
- Sticky immersive mode (toggleable in **Android Settings** toolbar dialog), hold-to-right-click (`135–4000 ms`), keyboard meta normalization, writable POSIX file dialogs defaulting to app-private storage (`HOME`).
- Online translation engines (DeepL, MinT, Google Cloud) via Qt Network; Google Cloud signing uses OpenSSL when available in the Craft prefix.

## Disabled / Omitted on Android

- **PocketSphinx** speech recognition plugin (not built; upstream plugin optional).
- **ICU** charset detection (not in Craft Android prefix; uses built-in `KEncodingProber` fallback).
- **KIOFuse / DBus** network URL mounting (desktop-only; guarded out).
- **Qt private headers** (`WidgetsPrivate`, `QPlatformTheme` private include) replaced with Android-safe equivalents.
- **Whisper / GStreamer / Xine / Phonon** are not components of Subtitle Composer 0.8.2 (Playback uses in-process FFmpeg + OpenAL).

## Build

```bash
./build.sh subtitlecomposer --abi arm64-v8a
./build.sh subtitlecomposer --abi x86_64
```

Produces `output/subtitlecomposer-arm64-v8a.apk` and `output/subtitlecomposer-x86_64.apk` (strictly single-ABI, never universal), signed with the shared persistent release keystore.
