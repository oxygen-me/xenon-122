"""Tests for media information data models."""

from dataclasses import FrozenInstanceError

import pytest

from xenon.core.media import (
    AudioStream,
    MediaFormat,
    MediaInfo,
    MediaStream,
    SubtitleStream,
    VideoStream,
)


@pytest.fixture
def media_info():
    return MediaInfo(
        format=MediaFormat(
            filename="example.mkv",
            duration=120.0,
        ),
        streams=(
            VideoStream(
                index=0,
                codec_type="video",
                codec_name="h264",
                width=1920,
                height=1080,
            ),
            AudioStream(
                index=1,
                codec_type="audio",
                codec_name="aac",
                sample_rate=48000,
                channels=2,
            ),
            SubtitleStream(
                index=2,
                codec_type="subtitle",
                codec_name="subrip",
            ),
            MediaStream(
                index=3,
                codec_type="attachment",
            ),
        ),
    )


def test_video_stream_filtering(media_info):
    assert len(media_info.video_streams) == 1
    assert media_info.video_streams[0].width == 1920


def test_audio_stream_filtering(media_info):
    assert len(media_info.audio_streams) == 1
    assert media_info.audio_streams[0].sample_rate == 48000


def test_subtitle_stream_filtering(media_info):
    assert len(media_info.subtitle_streams) == 1
    assert media_info.subtitle_streams[0].codec_name == "subrip"


def test_unknown_stream_is_preserved(media_info):
    assert len(media_info.streams) == 4
    assert media_info.streams[3].codec_type == "attachment"


def test_empty_streams():
    info = MediaInfo(
        format=MediaFormat(filename="example"),
        streams=(),
    )

    assert info.video_streams == ()
    assert info.audio_streams == ()
    assert info.subtitle_streams == ()


def test_media_format_is_frozen():
    media_format = MediaFormat(filename="example.mp4")

    with pytest.raises(FrozenInstanceError):
        setattr(media_format, "duration", 100.0)


def test_stream_tags_are_independent():
    first = MediaStream(index=0, codec_type="audio")
    second = MediaStream(index=1, codec_type="audio")

    first.tags["language"] = "eng"

    assert second.tags == {}