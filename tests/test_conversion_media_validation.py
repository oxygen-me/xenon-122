"""Tests for media-aware conversion validation."""

from dataclasses import replace
from pathlib import Path

import pytest

from xenon.core.conversion import (
    AudioOptions,
    ConversionRequest,
    StreamMode,
    SubtitleOptions,
    VideoOptions,
)
from xenon.core.conversion_media_validation import (
    validate_conversion_media,
)
from xenon.core.errors import ValidationError
from xenon.core.media import (
    AudioStream,
    MediaFormat,
    MediaInfo,
    MediaStream,
    SubtitleStream,
    VideoStream,
)


@pytest.fixture
def request_model():
    return ConversionRequest(
        input_path=Path("input.mkv"),
        output_path=Path("output.mkv"),
    )


@pytest.fixture
def video():
    return VideoStream(
        index=0,
        codec_type="video",
        codec_name="h264",
    )


@pytest.fixture
def audio():
    return AudioStream(
        index=1,
        codec_type="audio",
        codec_name="aac",
    )


@pytest.fixture
def subtitle():
    return SubtitleStream(
        index=2,
        codec_type="subtitle",
        codec_name="subrip",
    )


def make_media(*streams):
    return MediaInfo(
        format=MediaFormat(
            filename="input.mkv",
        ),
        streams=streams,
    )


def test_video_only(request_model, video):
    validate_conversion_media(
        request_model,
        make_media(video),
    )


def test_audio_only(request_model, audio):
    validate_conversion_media(
        request_model,
        make_media(audio),
    )


def test_subtitle_only(request_model, subtitle):
    validate_conversion_media(
        request_model,
        make_media(subtitle),
    )


def test_all_stream_categories(
    request_model,
    video,
    audio,
    subtitle,
):
    validate_conversion_media(
        request_model,
        make_media(video, audio, subtitle),
    )


def test_no_streams(request_model):
    with pytest.raises(
        ValidationError,
        match="no output streams",
    ):
        validate_conversion_media(
            request_model,
            make_media(),
        )


def test_unknown_stream_category(request_model):
    stream = MediaStream(
        index=0,
        codec_type="data",
    )

    with pytest.raises(
        ValidationError,
        match="no output streams",
    ):
        validate_conversion_media(
            request_model,
            make_media(stream),
        )


def test_missing_video_encoder_input(
    request_model,
    audio,
):
    request = replace(
        request_model,
        video=VideoOptions(
            mode=StreamMode.ENCODE,
            encoder="libx264",
        ),
    )

    with pytest.raises(
        ValidationError,
        match="no video streams",
    ):
        validate_conversion_media(
            request,
            make_media(audio),
        )


def test_missing_audio_encoder_input(
    request_model,
    video,
):
    request = replace(
        request_model,
        audio=AudioOptions(
            mode=StreamMode.ENCODE,
            encoder="aac",
        ),
    )

    with pytest.raises(
        ValidationError,
        match="no audio streams",
    ):
        validate_conversion_media(
            request,
            make_media(video),
        )


def test_missing_subtitle_encoder_input(
    request_model,
    video,
):
    request = replace(
        request_model,
        subtitles=SubtitleOptions(
            mode=StreamMode.ENCODE,
            encoder="mov_text",
        ),
    )

    with pytest.raises(
        ValidationError,
        match="no subtitle streams",
    ):
        validate_conversion_media(
            request,
            make_media(video),
        )


def test_encode_existing_video(
    request_model,
    video,
):
    request = replace(
        request_model,
        video=VideoOptions(
            mode=StreamMode.ENCODE,
            encoder="libx264",
        ),
    )

    validate_conversion_media(
        request,
        make_media(video),
    )


def test_encode_existing_audio(
    request_model,
    audio,
):
    request = replace(
        request_model,
        audio=AudioOptions(
            mode=StreamMode.ENCODE,
            encoder="aac",
        ),
    )

    validate_conversion_media(
        request,
        make_media(audio),
    )


def test_encode_existing_subtitle(
    request_model,
    subtitle,
):
    request = replace(
        request_model,
        subtitles=SubtitleOptions(
            mode=StreamMode.ENCODE,
            encoder="mov_text",
        ),
    )

    validate_conversion_media(
        request,
        make_media(subtitle),
    )


def test_discard_only_existing_stream(
    request_model,
    audio,
):
    request = replace(
        request_model,
        audio=AudioOptions(
            mode=StreamMode.DISCARD,
        ),
    )

    with pytest.raises(
        ValidationError,
        match="no output streams",
    ):
        validate_conversion_media(
            request,
            make_media(audio),
        )


def test_discard_video_retain_audio(
    request_model,
    video,
    audio,
):
    request = replace(
        request_model,
        video=VideoOptions(
            mode=StreamMode.DISCARD,
        ),
    )

    validate_conversion_media(
        request,
        make_media(video, audio),
    )


def test_discard_audio_retain_video(
    request_model,
    video,
    audio,
):
    request = replace(
        request_model,
        audio=AudioOptions(
            mode=StreamMode.DISCARD,
        ),
    )

    validate_conversion_media(
        request,
        make_media(video, audio),
    )


def test_discard_subtitle_retain_video(
    request_model,
    video,
    subtitle,
):
    request = replace(
        request_model,
        subtitles=SubtitleOptions(
            mode=StreamMode.DISCARD,
        ),
    )

    validate_conversion_media(
        request,
        make_media(video, subtitle),
    )


def test_multiple_audio_streams(
    request_model,
    audio,
):
    second_audio = replace(
        audio,
        index=2,
    )

    validate_conversion_media(
        request_model,
        make_media(audio, second_audio),
    )