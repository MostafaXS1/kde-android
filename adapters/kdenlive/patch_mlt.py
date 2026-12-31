#!/usr/bin/env python3
"""Idempotent Android patches for MLT v7.42.0:
1. Add MediaCodec hwaccel selection in producer_avformat.c (with safe software fallback).
2. Restrict mlt_repository_init() on __ANDROID__ to only dlopen MLT plugins
   (libmlt*.so / lib_mltplugin_*.so) when MLT_REPOSITORY points at nativeLibraryDir.
"""

from pathlib import Path
import sys


def patch_producer_avformat(path: Path) -> None:
    text = path.read_text(encoding="utf-8")
    if "AV_HWDEVICE_TYPE_MEDIACODEC" in text:
        print("mlt producer_avformat.c: mediacodec hwaccel already patched")
        return

    anchor = """                } else {
                    // TODO: init other hardware types
                }"""
    if anchor not in text:
        raise SystemExit("ERROR: MLT producer_avformat.c hwaccel anchor not found")

    replacement = """#if defined(__ANDROID__)
                } else if ((hwaccel && hwaccel->value && !strcmp(hwaccel->value, "mediacodec"))
                           || (hwaccel_env && !strcmp(hwaccel_env, "mediacodec"))) {
                    self->hwaccel.pix_fmt = AV_PIX_FMT_MEDIACODEC;
                    self->hwaccel.device_type = AV_HWDEVICE_TYPE_MEDIACODEC;
#endif
                } else {
                    // TODO: init other hardware types
                }"""
    text = text.replace(anchor, replacement, 1)

    # Also allow hardware decoder wrapper selection (h264_mediacodec, hevc_mediacodec, etc.)
    # when MLT_AVFORMAT_HWACCEL=mediacodec and libavcodec exposes the codec by name.
    open_anchor = """        // If we don't have a codec and we can't initialise it, we can't do much more...
        pthread_mutex_lock(&self->open_mutex);
        if (codec && avcodec_open2(codec_context, codec, NULL) >= 0) {"""
    if open_anchor in text and "mediacodec_decoder_fallback" not in text:
        open_replacement = """        // If we don't have a codec and we can't initialise it, we can't do much more...
        pthread_mutex_lock(&self->open_mutex);
#if defined(__ANDROID__)
        const AVCodec *sw_fallback_codec = NULL;
        if (codec && self->hwaccel.device_type == AV_HWDEVICE_TYPE_MEDIACODEC) {
            const char *mc_name = NULL;
            if (codec->id == AV_CODEC_ID_H264) mc_name = "h264_mediacodec";
            else if (codec->id == AV_CODEC_ID_HEVC) mc_name = "hevc_mediacodec";
            else if (codec->id == AV_CODEC_ID_VP8) mc_name = "vp8_mediacodec";
            else if (codec->id == AV_CODEC_ID_VP9) mc_name = "vp9_mediacodec";
            else if (codec->id == AV_CODEC_ID_AV1) mc_name = "av1_mediacodec";
            if (mc_name) {
                const AVCodec *mc_codec = avcodec_find_decoder_by_name(mc_name);
                if (mc_codec) {
                    sw_fallback_codec = codec;
                    codec = mc_codec;
                    // Clear hw_device_ctx if opening ByteBuffer MediaCodec wrapper directly.
                    av_buffer_unref(&codec_context->hw_device_ctx);
                    codec_context->codec_id = mc_codec->id;
                }
            }
        }
        int opened = codec ? avcodec_open2(codec_context, codec, NULL) : -1;
        if (opened < 0 && sw_fallback_codec) {
            mlt_log_warning(MLT_PRODUCER_SERVICE(self->parent),
                            "mediacodec_decoder_fallback: %s failed, falling back to %s\\n",
                            codec->name, sw_fallback_codec->name);
            codec = sw_fallback_codec;
            av_buffer_unref(&codec_context->hw_device_ctx);
            opened = avcodec_open2(codec_context, codec, NULL);
        }
        if (codec && opened >= 0) {
#else
        if (codec && avcodec_open2(codec_context, codec, NULL) >= 0) {
#endif"""
        text = text.replace(open_anchor, open_replacement, 1)
    path.write_text(text, encoding="utf-8")
    print("mlt producer_avformat.c: mediacodec hwaccel patched")


def patch_mlt_repository(path: Path) -> None:
    text = path.read_text(encoding="utf-8")
    if "lib_mltplugin_" in text:
        print("mlt mlt_repository.c: Android plugin filter already patched")
        return

    anchor = """        // Open the shared object
        void *object = dlopen(object_name, flags);"""
    if anchor not in text:
        raise SystemExit("ERROR: MLT mlt_repository.c dlopen anchor not found")

    replacement = """#ifdef __ANDROID__
        // Android nativeLibraryDir contains Qt/KF6/FFmpeg libs alongside MLT modules;
        // only dlopen actual MLT plugins (libmlt*.so or Krita-style lib_mltplugin_*.so).
        const char *slash = strrchr(object_name, '/');
        const char *base_name = slash ? (slash + 1) : object_name;
        if (strcmp(base_name, "libmlt-7.so") == 0
            || strcmp(base_name, "libmlt++-7.so") == 0) {
            continue;
        }
        if (strncmp(base_name, "libmlt", 6) != 0
            && strncmp(base_name, "lib_mltplugin_", 14) != 0) {
            continue;
        }
#endif

        // Open the shared object
        void *object = dlopen(object_name, flags);"""
    text = text.replace(anchor, replacement, 1)
    path.write_text(text, encoding="utf-8")
    print("mlt mlt_repository.c: Android plugin filter patched")


def patch_consumer_sdl2_audio(path: Path) -> None:
    if not path.is_file():
        print("mlt consumer_sdl2_audio.c: not present, skipping")
        return
    text = path.read_text(encoding="utf-8")
    if "SDL_SetMainReady" in text:
        print("mlt consumer_sdl2_audio.c: SDL_SetMainReady already patched")
        return
    anchor = """        pthread_mutex_lock(&mlt_sdl_mutex);
        int ret = SDL_Init(SDL_INIT_AUDIO | SDL_INIT_NOPARACHUTE);"""
    if anchor not in text:
        raise SystemExit("ERROR: MLT consumer_sdl2_audio.c SDL_Init anchor not found")
    replacement = """        pthread_mutex_lock(&mlt_sdl_mutex);
#ifdef __ANDROID__
        // Kdenlive runs under QtActivity rather than SDLActivity; mark SDL main ready.
        SDL_SetMainReady();
#endif
        int ret = SDL_Init(SDL_INIT_AUDIO | SDL_INIT_NOPARACHUTE);"""
    path.write_text(text.replace(anchor, replacement, 1), encoding="utf-8")
    print("mlt consumer_sdl2_audio.c: SDL_SetMainReady patched for Android")


def patch_frei0r_factory(path: Path) -> None:
    if not path.is_file():
        print("mlt frei0r/factory.c: not present, skipping")
        return
    text = path.read_text(encoding="utf-8")
    if "lib_frei0r_" in text:
        print("mlt frei0r/factory.c: Android lib_frei0r_ filter already patched")
        return

    list_anchor = '        mlt_properties_dir_list(direntries, dirname, "*" LIBSUF, 1);'
    if list_anchor not in text:
        raise SystemExit("ERROR: MLT frei0r/factory.c dir_list anchor not found")

    list_repl = """#ifdef __ANDROID__
        // Android APK nativeLibraryDir only extracts lib*.so; frei0r plugins are named lib_frei0r_<name>.so.
        mlt_properties_dir_list(direntries, dirname, "lib_frei0r_*" LIBSUF, 1);
#else
        mlt_properties_dir_list(direntries, dirname, "*" LIBSUF, 1);
#endif"""
    text = text.replace(list_anchor, list_repl, 1)

    short_anchor = "            char *shortname = name + strlen(dirname) + 1;"
    if short_anchor not in text:
        raise SystemExit("ERROR: MLT frei0r/factory.c shortname anchor not found")
    short_repl = """            char *shortname = name + strlen(dirname) + 1;
#ifdef __ANDROID__
            if (strncmp(shortname, "lib_frei0r_", 11) == 0) {
                shortname += 11;
            }
#endif"""
    text = text.replace(short_anchor, short_repl, 1)
    path.write_text(text, encoding="utf-8")
    print("mlt frei0r/factory.c: Android lib_frei0r_ prefix loader patched")


def main() -> int:
    if len(sys.argv) != 2:
        print("Usage: patch_mlt.py <mlt-source-dir>", file=sys.stderr)
        return 2
    root = Path(sys.argv[1])
    patch_producer_avformat(root / "src/modules/avformat/producer_avformat.c")
    patch_mlt_repository(root / "src/framework/mlt_repository.c")
    patch_consumer_sdl2_audio(root / "src/modules/sdl2/consumer_sdl2_audio.c")
    patch_frei0r_factory(root / "src/modules/frei0r/factory.c")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
