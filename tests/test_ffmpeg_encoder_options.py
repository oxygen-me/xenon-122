"""Tests for encoder-specific FFmpeg arguments."""

import pytest

from xenon.core.conversion import (
    StreamMode,
    VideoOptions,
)
from xenon.core.errors import ValidationError
from xenon.engines.ffmpeg_encoder_options import (
    build_video_encoder_options,
)


def make_options(
    encoder="libx264",
    **kwargs,
):
    return VideoOptions(
        mode=StreamMode.ENCODE,
        encoder=encoder,
        **kwargs,
    )


def test_no_encoder_options():
    assert build_video_encoder_options(
        make_options()
    ) == []


@pytest.mark.parametrize(
    "encoder",
    ["libx264", "libx265"],
)
@pytest.mark.parametrize(
    "quality",
    [0, 23, 23.5, 51],
)
def test_crf_quality(encoder, quality):
    arguments = build_video_encoder_options(
        make_options(
            encoder=encoder,
            quality=quality,
        )
    )

    assert arguments == [
        "-crf",
        str(quality),
    ]


@pytest.mark.parametrize(
    "encoder",
    ["libx264", "libx265"],
)
@pytest.mark.parametrize(
    "quality",
    [-1, 52],
)
def test_invalid_crf_quality(
    encoder,
    quality,
):
    with pytest.raises(
        ValidationError,
        match="must be between",
    ):
        build_video_encoder_options(
            make_options(
                encoder=encoder,
                quality=quality,
            )
        )


def test_unsupported_quality_control():
    with pytest.raises(
        ValidationError,
        match="Quality control is not supported",
    ):
        build_video_encoder_options(
            make_options(
                encoder="mpeg4",
                quality=5,
            )
        )


def test_quality_and_bit_rate_conflict():
    with pytest.raises(
        ValidationError,
        match="cannot be combined",
    ):
        build_video_encoder_options(
            make_options(
                quality=23,
                bit_rate=2_000_000,
            )
        )


@pytest.mark.parametrize(
    "encoder",
    ["libx264", "libx265"],
)
@pytest.mark.parametrize(
    "preset",
    [
        "ultrafast",
        "superfast",
        "veryfast",
        "faster",
        "fast",
        "medium",
        "slow",
        "slower",
        "veryslow",
        "placebo",
    ],
)
def test_supported_presets(
    encoder,
    preset,
):
    assert build_video_encoder_options(
        make_options(
            encoder=encoder,
            preset=preset,
        )
    ) == [
        "-preset",
        preset,
    ]


def test_invalid_preset():
    with pytest.raises(
        ValidationError,
        match="Invalid preset",
    ):
        build_video_encoder_options(
            make_options(
                preset="unknown",
            )
        )


def test_unsupported_preset_control():
    with pytest.raises(
        ValidationError,
        match="Preset control is not supported",
    ):
        build_video_encoder_options(
            make_options(
                encoder="mpeg4",
                preset="medium",
            )
        )


def test_combined_quality_and_preset():
    assert build_video_encoder_options(
        make_options(
            quality=23,
            preset="slow",
        )
    ) == [
        "-crf",
        "23",
        "-preset",
        "slow",
    ]


def test_other_encoder_without_private_options():
    assert build_video_encoder_options(
        make_options(
            encoder="mpeg4",
        )
    ) == []