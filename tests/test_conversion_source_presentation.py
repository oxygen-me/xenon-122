"""Tests for conversion source presentation."""

from xenon.core.media import (
    AudioStream,
    MediaFormat,
    MediaInfo,
    SubtitleStream,
    VideoStream,
)

from xenon.gui.conversion_presentation import (
    format_source_media,
    format_source_stream,
    format_source_streams,
)


def test_video_summary():
    stream = VideoStream(
        index=0,
        codec_type="video",
        codec_name="h264",
        width=1920,
        height=1080,
        frame_rate=30,
    )

    assert format_source_stream(stream) == (
        "h264 · 1920 × 1080 · 30 fps"
    )


def test_fractional_frame_rate():
    stream = VideoStream(
        index=0,
        codec_type="video",
        codec_name="h264",
        frame_rate=29.970,
    )

    assert format_source_stream(stream) == (
        "h264 · 29.97 fps"
    )


def test_audio_summary():
    stream = AudioStream(
        index=1,
        codec_type="audio",
        codec_name="aac",
        sample_rate=48_000,
        channels=2,
        bit_rate=192_000,
    )

    assert format_source_stream(stream) == (
        "aac · 48,000 Hz · 2 channels · 192 kb/s"
    )


def test_mono_audio_summary():
    stream = AudioStream(
        index=0,
        codec_type="audio",
        codec_name="flac",
        channels=1,
    )

    assert format_source_stream(stream) == (
        "flac · 1 channel"
    )


def test_subtitle_summary():
    stream = SubtitleStream(
        index=2,
        codec_type="subtitle",
        codec_name="subrip",
    )

    assert format_source_stream(stream) == "subrip"


def test_unknown_codec():
    stream = VideoStream(
        index=0,
        codec_type="video",
    )

    assert format_source_stream(stream) == (
        "unknown codec"
    )


def test_empty_stream_summary():
    assert format_source_streams(()) == (
        "No source streams."
    )


def test_multiple_stream_summary():
    streams = (
        AudioStream(
            index=1,
            codec_type="audio",
            codec_name="aac",
        ),
        AudioStream(
            index=2,
            codec_type="audio",
            codec_name="flac",
        ),
    )

    assert format_source_streams(streams) == (
        "stream 1: aac\n"
        "stream 2: flac"
    )


def test_media_summary():
    media = MediaInfo(
        format=MediaFormat(
            filename="input.mkv",
            format_long_name="Matroska",
            duration=12.5,
        ),
        streams=(
            VideoStream(
                index=0,
                codec_type="video",
            ),
            AudioStream(
                index=1,
                codec_type="audio",
            ),
        ),
    )

    assert format_source_media(media) == (
        "Matroska · 12.50 seconds · "
        "video: 1 · audio: 1 · subtitles: 0"
    )


def test_unknown_media_format():
    media = MediaInfo(
        format=MediaFormat(
            filename="input",
        ),
        streams=(),
    )

    assert format_source_media(media) == (
        "unknown format · "
        "video: 0 · audio: 0 · subtitles: 0"
    )