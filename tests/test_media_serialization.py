"""Tests for structured media serialization."""

import json

from xenon.core.media import (
    AudioStream,
    MediaFormat,
    MediaInfo,
    VideoStream,
)
from xenon.core.media_serialization import (
    serialize_media_info,
)


def make_media(*streams):
    return MediaInfo(
        format=MediaFormat(
            filename="example.mkv",
            duration=60.125,
            size=1024,
        ),
        streams=streams,
    )


def test_serialize_container():
    data = json.loads(
        serialize_media_info(make_media())
    )

    assert data["format"]["filename"] == "example.mkv"
    assert data["format"]["duration"] == 60.125
    assert data["format"]["size"] == 1024


def test_serialize_video_stream():
    media = make_media(
        VideoStream(
            index=0,
            codec_type="video",
            width=1920,
            height=1080,
            frame_rate=24.0,
        )
    )

    data = json.loads(
        serialize_media_info(media)
    )

    stream = data["streams"][0]

    assert stream["width"] == 1920
    assert stream["height"] == 1080
    assert stream["frame_rate"] == 24.0


def test_serialize_audio_stream():
    media = make_media(
        AudioStream(
            index=0,
            codec_type="audio",
            sample_rate=48000,
            channels=2,
        )
    )

    data = json.loads(
        serialize_media_info(media)
    )

    stream = data["streams"][0]

    assert stream["sample_rate"] == 48000
    assert stream["channels"] == 2


def test_serialize_missing_values():
    data = json.loads(
        serialize_media_info(make_media())
    )

    assert data["format"]["bit_rate"] is None


def test_serialize_empty_streams():
    data = json.loads(
        serialize_media_info(make_media())
    )

    assert data["streams"] == []


def test_serialize_unicode_metadata():
    media = MediaInfo(
        format=MediaFormat(
            filename="example.mkv",
            tags={"title": "日本語"},
        ),
        streams=(),
    )

    text = serialize_media_info(media)

    assert "日本語" in text
    assert json.loads(text)["format"]["tags"]["title"] == (
        "日本語"
    )