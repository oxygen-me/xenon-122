"""Tests for FFprobe media information parsing."""

import pytest

from xenon.core.errors import FFprobeParseError
from xenon.core.media import (
    AudioStream,
    MediaStream,
    SubtitleStream,
    VideoStream,
)
from xenon.engines.ffprobe_parser import parse_media_info


@pytest.fixture
def raw_media():
    return {
        "format": {
            "filename": "example.mkv",
            "format_name": "matroska,webm",
            "duration": "120.500000",
            "size": "10485760",
            "bit_rate": "696130",
            "tags": {
                "title": "Example",
            },
        },
        "streams": [
            {
                "index": 0,
                "codec_type": "video",
                "codec_name": "h264",
                "width": 1920,
                "height": 1080,
                "avg_frame_rate": "30000/1001",
                "pix_fmt": "yuv420p",
                "display_aspect_ratio": "16:9",
            },
            {
                "index": 1,
                "codec_type": "audio",
                "codec_name": "aac",
                "sample_rate": "48000",
                "channels": 2,
                "channel_layout": "stereo",
                "sample_fmt": "fltp",
                "tags": {
                    "language": "eng",
                },
            },
            {
                "index": 2,
                "codec_type": "subtitle",
                "codec_name": "subrip",
            },
            {
                "index": 3,
                "codec_type": "attachment",
            },
        ],
    }


def test_parse_format(raw_media):
    info = parse_media_info(raw_media)

    assert info.format.filename == "example.mkv"
    assert info.format.format_name == "matroska,webm"
    assert info.format.duration == 120.5
    assert info.format.size == 10485760
    assert info.format.bit_rate == 696130
    assert info.format.tags == {"title": "Example"}


def test_parse_video_stream(raw_media):
    info = parse_media_info(raw_media)
    stream = info.video_streams[0]

    assert isinstance(stream, VideoStream)
    assert stream.codec_name == "h264"
    assert stream.width == 1920
    assert stream.height == 1080
    assert stream.frame_rate == pytest.approx(30000 / 1001)
    assert stream.pixel_format == "yuv420p"
    assert stream.aspect_ratio == "16:9"


def test_parse_audio_stream(raw_media):
    info = parse_media_info(raw_media)
    stream = info.audio_streams[0]

    assert isinstance(stream, AudioStream)
    assert stream.codec_name == "aac"
    assert stream.sample_rate == 48000
    assert stream.channels == 2
    assert stream.channel_layout == "stereo"
    assert stream.sample_format == "fltp"
    assert stream.tags == {"language": "eng"}


def test_parse_subtitle_stream(raw_media):
    info = parse_media_info(raw_media)
    stream = info.subtitle_streams[0]

    assert isinstance(stream, SubtitleStream)
    assert stream.codec_name == "subrip"


def test_preserve_unknown_stream(raw_media):
    info = parse_media_info(raw_media)
    stream = info.streams[3]

    assert type(stream) is MediaStream
    assert stream.codec_type == "attachment"


def test_missing_optional_fields():
    info = parse_media_info({
        "format": {
            "filename": "example.mp4",
        },
        "streams": [
            {
                "index": 0,
                "codec_type": "video",
            },
        ],
    })

    assert info.format.duration is None
    assert info.format.bit_rate is None
    assert info.format.tags == {}

    stream = info.video_streams[0]

    assert stream.width is None
    assert stream.height is None
    assert stream.frame_rate is None


@pytest.mark.parametrize(
    "value",
    ["N/A", "", "invalid", "NaN", "Infinity"],
)
def test_invalid_numeric_values(value):
    info = parse_media_info({
        "format": {
            "filename": "example.mp4",
            "duration": value,
            "size": value,
            "bit_rate": value,
        },
    })

    assert info.format.duration is None
    assert info.format.size is None
    assert info.format.bit_rate is None


def test_frame_rate_fallback(raw_media):
    raw_media["streams"][0]["avg_frame_rate"] = "0/0"
    raw_media["streams"][0]["r_frame_rate"] = "25/1"

    info = parse_media_info(raw_media)

    assert info.video_streams[0].frame_rate == 25.0


@pytest.mark.parametrize(
    "value",
    ["0/0", "0/1", "-25/1", "invalid"],
)
def test_invalid_frame_rate(raw_media, value):
    raw_media["streams"][0]["avg_frame_rate"] = value

    info = parse_media_info(raw_media)

    assert info.video_streams[0].frame_rate is None


def test_missing_stream_collection():
    info = parse_media_info({
        "format": {
            "filename": "example.mp4",
        },
    })

    assert info.streams == ()


def test_rejects_missing_format():
    with pytest.raises(FFprobeParseError):
        parse_media_info({})


def test_rejects_missing_filename():
    with pytest.raises(FFprobeParseError):
        parse_media_info({"format": {}})


def test_rejects_invalid_stream_collection(raw_media):
    raw_media["streams"] = {}

    with pytest.raises(FFprobeParseError):
        parse_media_info(raw_media)


def test_rejects_invalid_stream_structure(raw_media):
    raw_media["streams"] = ["invalid"]

    with pytest.raises(FFprobeParseError):
        parse_media_info(raw_media)


def test_rejects_missing_stream_index(raw_media):
    del raw_media["streams"][0]["index"]

    with pytest.raises(FFprobeParseError):
        parse_media_info(raw_media)