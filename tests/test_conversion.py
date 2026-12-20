"""Tests for media conversion request models."""

from dataclasses import FrozenInstanceError
from pathlib import Path

import pytest

from xenon.core.conversion import (
    AudioOptions,
    ConversionRequest,
    StreamMode,
    SubtitleOptions,
    VideoOptions,
)


def test_default_video_options():
    options = VideoOptions()

    assert options.mode == StreamMode.COPY
    assert options.encoder is None
    assert options.bit_rate is None
    assert options.quality is None
    assert options.preset is None
    assert options.width is None
    assert options.height is None
    assert options.frame_rate is None


def test_default_audio_options():
    options = AudioOptions()

    assert options.mode == StreamMode.COPY
    assert options.encoder is None
    assert options.bit_rate is None
    assert options.sample_rate is None
    assert options.channels is None


def test_default_subtitle_options():
    options = SubtitleOptions()

    assert options.mode == StreamMode.COPY
    assert options.encoder is None


def test_default_conversion_request():
    request = ConversionRequest(
        input_path=Path("input.mkv"),
        output_path=Path("output.mp4"),
    )

    assert request.container is None

    assert request.video.mode == StreamMode.COPY
    assert request.audio.mode == StreamMode.COPY
    assert request.subtitles.mode == StreamMode.COPY

    assert request.preserve_metadata
    assert not request.overwrite


def test_custom_conversion_request():
    video = VideoOptions(
        mode=StreamMode.ENCODE,
        encoder="libx264",
        quality=23,
    )

    audio = AudioOptions(
        mode=StreamMode.ENCODE,
        encoder="aac",
        bit_rate=192_000,
    )

    subtitles = SubtitleOptions(
        mode=StreamMode.DISCARD,
    )

    request = ConversionRequest(
        input_path=Path("input.mkv"),
        output_path=Path("output.mp4"),
        container="mp4",
        video=video,
        audio=audio,
        subtitles=subtitles,
        preserve_metadata=False,
        overwrite=True,
    )

    assert request.container == "mp4"
    assert request.video == video
    assert request.audio == audio
    assert request.subtitles == subtitles
    assert not request.preserve_metadata
    assert request.overwrite


@pytest.mark.parametrize(
    ("model", "attribute", "value"),
    [
        (
            VideoOptions(),
            "encoder",
            "libx264",
        ),
        (
            AudioOptions(),
            "encoder",
            "aac",
        ),
        (
            SubtitleOptions(),
            "encoder",
            "mov_text",
        ),
        (
            ConversionRequest(
                input_path=Path("input.mkv"),
                output_path=Path("output.mp4"),
            ),
            "overwrite",
            True,
        ),
    ],
)
def test_models_are_immutable(
    model,
    attribute,
    value,
):
    with pytest.raises(FrozenInstanceError):
        setattr(model, attribute, value)


def test_default_options_are_independent():
    first = ConversionRequest(
        input_path=Path("first.mkv"),
        output_path=Path("first.mp4"),
    )

    second = ConversionRequest(
        input_path=Path("second.mkv"),
        output_path=Path("second.mp4"),
    )

    assert first.video is not second.video
    assert first.audio is not second.audio
    assert first.subtitles is not second.subtitles