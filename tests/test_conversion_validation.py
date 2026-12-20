"""Tests for structural conversion request validation."""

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
from xenon.core.conversion_validation import (
    validate_conversion_request,
)
from xenon.core.errors import ValidationError


@pytest.fixture
def request_model():
    return ConversionRequest(
        input_path=Path("input.mkv"),
        output_path=Path("output.mp4"),
    )


def test_valid_default_request(request_model):
    validate_conversion_request(request_model)


def test_identical_paths(request_model):
    request = replace(
        request_model,
        output_path=request_model.input_path,
    )

    with pytest.raises(
        ValidationError,
        match="Input and output paths",
    ):
        validate_conversion_request(request)


def test_valid_explicit_container(request_model):
    request = replace(
        request_model,
        container="matroska",
    )

    validate_conversion_request(request)


@pytest.mark.parametrize(
    "container",
    [
        "",
        " ",
        " mp4",
        "mp4 ",
        "-mp4",
        "invalid container",
        "mp4\x00",
    ],
)
def test_invalid_container(
    request_model,
    container,
):
    request = replace(
        request_model,
        container=container,
    )

    with pytest.raises(ValidationError):
        validate_conversion_request(request)


def test_valid_video_encoding(request_model):
    request = replace(
        request_model,
        video=VideoOptions(
            mode=StreamMode.ENCODE,
            encoder="libx264",
            quality=23,
            preset="medium",
            width=1280,
            height=720,
            frame_rate=30,
        ),
    )

    validate_conversion_request(request)


def test_valid_audio_encoding(request_model):
    request = replace(
        request_model,
        audio=AudioOptions(
            mode=StreamMode.ENCODE,
            encoder="aac",
            bit_rate=192_000,
            sample_rate=48_000,
            channels=2,
        ),
    )

    validate_conversion_request(request)


def test_valid_subtitle_encoding(request_model):
    request = replace(
        request_model,
        subtitles=SubtitleOptions(
            mode=StreamMode.ENCODE,
            encoder="mov_text",
        ),
    )

    validate_conversion_request(request)


@pytest.mark.parametrize(
    ("category", "options"),
    [
        (
            "video",
            VideoOptions(mode=StreamMode.ENCODE),
        ),
        (
            "audio",
            AudioOptions(mode=StreamMode.ENCODE),
        ),
        (
            "subtitles",
            SubtitleOptions(mode=StreamMode.ENCODE),
        ),
    ],
)
def test_encoding_requires_encoder(
    request_model,
    category,
    options,
):
    request = replace(
        request_model,
        **{category: options},
    )

    with pytest.raises(
        ValidationError,
        match="requires an encoder",
    ):
        validate_conversion_request(request)


@pytest.mark.parametrize(
    "encoder",
    [
        "",
        " ",
        " libx264",
        "libx264 ",
        "-libx264",
        "invalid encoder",
        "libx264\x00",
        "copy",
    ],
)
def test_invalid_encoder(
    request_model,
    encoder,
):
    request = replace(
        request_model,
        video=VideoOptions(
            mode=StreamMode.ENCODE,
            encoder=encoder,
        ),
    )

    with pytest.raises(ValidationError):
        validate_conversion_request(request)


@pytest.mark.parametrize(
    "mode",
    [
        StreamMode.COPY,
        StreamMode.DISCARD,
    ],
)
@pytest.mark.parametrize(
    ("category", "options_type", "encoder"),
    [
        ("video", VideoOptions, "libx264"),
        ("audio", AudioOptions, "aac"),
        ("subtitles", SubtitleOptions, "mov_text"),
    ],
)
def test_encoder_requires_encode_mode(
    request_model,
    mode,
    category,
    options_type,
    encoder,
):
    request = replace(
        request_model,
        **{
            category: options_type(
                mode=mode,
                encoder=encoder,
            )
        },
    )

    with pytest.raises(
        ValidationError,
        match="requires ENCODE mode",
    ):
        validate_conversion_request(request)


@pytest.mark.parametrize(
    "mode",
    [
        StreamMode.COPY,
        StreamMode.DISCARD,
    ],
)
@pytest.mark.parametrize(
    ("attribute", "value"),
    [
        ("bit_rate", 1_000_000),
        ("quality", 23),
        ("preset", "medium"),
        ("width", 1280),
        ("height", 720),
        ("frame_rate", 30),
    ],
)
def test_video_options_require_encoding(
    request_model,
    mode,
    attribute,
    value,
):
    request = replace(
        request_model,
        video=VideoOptions(
            mode=mode,
            **{attribute: value},
        ),
    )

    with pytest.raises(
        ValidationError,
        match="encoding options require ENCODE mode",
    ):
        validate_conversion_request(request)


@pytest.mark.parametrize(
    "mode",
    [
        StreamMode.COPY,
        StreamMode.DISCARD,
    ],
)
@pytest.mark.parametrize(
    ("attribute", "value"),
    [
        ("bit_rate", 192_000),
        ("sample_rate", 48_000),
        ("channels", 2),
    ],
)
def test_audio_options_require_encoding(
    request_model,
    mode,
    attribute,
    value,
):
    request = replace(
        request_model,
        audio=AudioOptions(
            mode=mode,
            **{attribute: value},
        ),
    )

    with pytest.raises(
        ValidationError,
        match="encoding options require ENCODE mode",
    ):
        validate_conversion_request(request)


@pytest.mark.parametrize(
    "attribute",
    [
        "bit_rate",
        "width",
        "height",
    ],
)
@pytest.mark.parametrize(
    "value",
    [0, -1, 1.5, True],
)
def test_invalid_video_integer_options(
    request_model,
    attribute,
    value,
):
    request = replace(
        request_model,
        video=VideoOptions(
            mode=StreamMode.ENCODE,
            encoder="libx264",
            **{attribute: value},
        ),
    )

    with pytest.raises(
        ValidationError,
        match="positive integer",
    ):
        validate_conversion_request(request)


@pytest.mark.parametrize(
    "attribute",
    [
        "bit_rate",
        "sample_rate",
        "channels",
    ],
)
@pytest.mark.parametrize(
    "value",
    [0, -1, 1.5, True],
)
def test_invalid_audio_integer_options(
    request_model,
    attribute,
    value,
):
    request = replace(
        request_model,
        audio=AudioOptions(
            mode=StreamMode.ENCODE,
            encoder="aac",
            **{attribute: value},
        ),
    )

    with pytest.raises(
        ValidationError,
        match="positive integer",
    ):
        validate_conversion_request(request)


@pytest.mark.parametrize(
    "frame_rate",
    [
        0,
        -1,
        float("nan"),
        float("inf"),
        float("-inf"),
    ],
)
def test_invalid_frame_rate(
    request_model,
    frame_rate,
):
    request = replace(
        request_model,
        video=VideoOptions(
            mode=StreamMode.ENCODE,
            encoder="libx264",
            frame_rate=frame_rate,
        ),
    )

    with pytest.raises(
        ValidationError,
        match="frame rate",
    ):
        validate_conversion_request(request)


@pytest.mark.parametrize(
    "quality",
    [
        float("nan"),
        float("inf"),
        float("-inf"),
    ],
)
def test_nonfinite_quality(
    request_model,
    quality,
):
    request = replace(
        request_model,
        video=VideoOptions(
            mode=StreamMode.ENCODE,
            encoder="libx264",
            quality=quality,
        ),
    )

    with pytest.raises(
        ValidationError,
        match="quality must be finite",
    ):
        validate_conversion_request(request)


@pytest.mark.parametrize(
    "preset",
    [
        "",
        " ",
        "-medium",
        " medium",
        "medium ",
    ],
)
def test_invalid_preset(
    request_model,
    preset,
):
    request = replace(
        request_model,
        video=VideoOptions(
            mode=StreamMode.ENCODE,
            encoder="libx264",
            preset=preset,
        ),
    )

    with pytest.raises(
        ValidationError,
        match="preset",
    ):
        validate_conversion_request(request)


def test_discarding_all_streams(request_model):
    request = replace(
        request_model,
        video=VideoOptions(
            mode=StreamMode.DISCARD,
        ),
        audio=AudioOptions(
            mode=StreamMode.DISCARD,
        ),
        subtitles=SubtitleOptions(
            mode=StreamMode.DISCARD,
        ),
    )

    with pytest.raises(
        ValidationError,
        match="At least one stream category",
    ):
        validate_conversion_request(request)


def test_audio_only_request(request_model):
    request = replace(
        request_model,
        video=VideoOptions(
            mode=StreamMode.DISCARD,
        ),
        subtitles=SubtitleOptions(
            mode=StreamMode.DISCARD,
        ),
    )

    validate_conversion_request(request)


def test_video_only_request(request_model):
    request = replace(
        request_model,
        audio=AudioOptions(
            mode=StreamMode.DISCARD,
        ),
        subtitles=SubtitleOptions(
            mode=StreamMode.DISCARD,
        ),
    )

    validate_conversion_request(request)


def test_invalid_stream_mode(request_model):
    request = replace(
        request_model,
        video=VideoOptions(mode="copy"),
    )

    with pytest.raises(
        ValidationError,
        match="stream mode is invalid",
    ):
        validate_conversion_request(request)


def test_fractional_frame_rate(request_model):
    request = replace(
        request_model,
        video=VideoOptions(
            mode=StreamMode.ENCODE,
            encoder="libx264",
            frame_rate=29.97,
        ),
    )

    validate_conversion_request(request)