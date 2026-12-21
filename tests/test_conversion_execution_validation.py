"""Tests for conversion execution validation."""

import os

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
from xenon.core.conversion_execution_validation import (
    validate_conversion_execution,
)
from xenon.core.errors import ValidationError
from xenon.core.ffmpeg_capabilities import (
    CodecCapability,
    CodecType,
    FFmpegCapabilities,
    FormatCapability,
)


@pytest.fixture
def capabilities():
    return FFmpegCapabilities(
        encoders=(
            CodecCapability(
                name="libx264",
                codec_type=CodecType.VIDEO,
                description="H.264",
                flags="V.....",
            ),
            CodecCapability(
                name="aac",
                codec_type=CodecType.AUDIO,
                description="AAC",
                flags="A.....",
            ),
            CodecCapability(
                name="mov_text",
                codec_type=CodecType.SUBTITLE,
                description="Timed Text",
                flags="S.....",
            ),
        ),
        muxers=(
            FormatCapability(
                names=("mp4",),
                description="MP4",
            ),
        ),
    )


@pytest.fixture
def request_model(tmp_path):
    input_path = tmp_path / "input.mkv"

    input_path.write_bytes(b"input media")

    return ConversionRequest(
        input_path=input_path,
        output_path=tmp_path / "output.mp4",
    )


def test_valid_request(request_model, capabilities):
    validated = validate_conversion_execution(
        request_model,
        capabilities,
    )

    assert validated.input_path.is_absolute()
    assert validated.output_path.is_absolute()


def test_relative_paths(
    request_model,
    capabilities,
    monkeypatch,
):
    monkeypatch.chdir(
        request_model.input_path.parent
    )

    request = replace(
        request_model,
        input_path=Path("input.mkv"),
        output_path=Path("output.mp4"),
    )

    validated = validate_conversion_execution(
        request,
        capabilities,
    )

    assert (
        validated.input_path
        == request_model.input_path.resolve()
    )

    assert (
        validated.output_path
        == request_model.output_path.resolve()
    )


def test_original_request_unchanged(
    request_model,
    capabilities,
    monkeypatch,
):
    monkeypatch.chdir(
        request_model.input_path.parent
    )

    request = replace(
        request_model,
        input_path=Path("input.mkv"),
        output_path=Path("output.mp4"),
    )

    validated = validate_conversion_execution(
        request,
        capabilities,
    )

    assert not request.input_path.is_absolute()
    assert validated.input_path.is_absolute()
    assert validated is not request


def test_missing_input(
    request_model,
    capabilities,
):
    request_model.input_path.unlink()

    with pytest.raises(ValidationError):
        validate_conversion_execution(
            request_model,
            capabilities,
        )


def test_input_is_directory(
    request_model,
    capabilities,
):
    request = replace(
        request_model,
        input_path=request_model.input_path.parent,
    )

    with pytest.raises(ValidationError):
        validate_conversion_execution(
            request,
            capabilities,
        )


def test_missing_output_directory(
    request_model,
    capabilities,
):
    request = replace(
        request_model,
        output_path=(
            request_model.output_path.parent
            / "missing"
            / "output.mp4"
        ),
    )

    with pytest.raises(ValidationError):
        validate_conversion_execution(
            request,
            capabilities,
        )


def test_output_is_directory(
    request_model,
    capabilities,
):
    request_model.output_path.mkdir()

    request = replace(
        request_model,
        overwrite=True,
    )

    with pytest.raises(ValidationError):
        validate_conversion_execution(
            request,
            capabilities,
        )


def test_existing_output_rejected(
    request_model,
    capabilities,
):
    request_model.output_path.write_bytes(
        b"existing output"
    )

    with pytest.raises(
        ValidationError,
        match="Output already exists",
    ):
        validate_conversion_execution(
            request_model,
            capabilities,
        )


def test_existing_output_allowed(
    request_model,
    capabilities,
):
    request_model.output_path.write_bytes(
        b"existing output"
    )

    request = replace(
        request_model,
        overwrite=True,
    )

    validate_conversion_execution(
        request,
        capabilities,
    )

    assert (
        request.output_path.read_bytes()
        == b"existing output"
    )


def test_identical_resolved_paths(
    request_model,
    capabilities,
    monkeypatch,
):
    monkeypatch.chdir(
        request_model.input_path.parent
    )

    request = replace(
        request_model,
        output_path=Path("input.mkv"),
        overwrite=True,
    )

    with pytest.raises(
        ValidationError,
        match="different files",
    ):
        validate_conversion_execution(
            request,
            capabilities,
        )


def test_hard_link_destination(
    request_model,
    capabilities,
):
    os.link(
        request_model.input_path,
        request_model.output_path,
    )

    request = replace(
        request_model,
        overwrite=True,
    )

    with pytest.raises(
        ValidationError,
        match="same file",
    ):
        validate_conversion_execution(
            request,
            capabilities,
        )


def test_symbolic_link_destination(
    request_model,
    capabilities,
):
    try:
        request_model.output_path.symlink_to(
            request_model.input_path
        )

    except OSError:
        pytest.skip(
            "Symbolic link creation is unavailable."
        )

    request = replace(
        request_model,
        overwrite=True,
    )

    with pytest.raises(
        ValidationError,
        match="Symbolic link",
    ):
        validate_conversion_execution(
            request,
            capabilities,
        )


@pytest.mark.parametrize(
    ("category", "options"),
    [
        (
            "video",
            VideoOptions(
                mode=StreamMode.ENCODE,
                encoder="libx264",
            ),
        ),
        (
            "audio",
            AudioOptions(
                mode=StreamMode.ENCODE,
                encoder="aac",
            ),
        ),
        (
            "subtitles",
            SubtitleOptions(
                mode=StreamMode.ENCODE,
                encoder="mov_text",
            ),
        ),
    ],
)
def test_available_encoder(
    request_model,
    capabilities,
    category,
    options,
):
    request = replace(
        request_model,
        **{category: options},
    )

    validate_conversion_execution(
        request,
        capabilities,
    )


@pytest.mark.parametrize(
    ("category", "options_type"),
    [
        ("video", VideoOptions),
        ("audio", AudioOptions),
        ("subtitles", SubtitleOptions),
    ],
)
def test_unavailable_encoder(
    request_model,
    capabilities,
    category,
    options_type,
):
    request = replace(
        request_model,
        **{
            category: options_type(
                mode=StreamMode.ENCODE,
                encoder="unknown",
            )
        },
    )

    with pytest.raises(
        ValidationError,
        match="is not available",
    ):
        validate_conversion_execution(
            request,
            capabilities,
        )


@pytest.mark.parametrize(
    ("category", "options"),
    [
        (
            "video",
            VideoOptions(
                mode=StreamMode.ENCODE,
                encoder="aac",
            ),
        ),
        (
            "audio",
            AudioOptions(
                mode=StreamMode.ENCODE,
                encoder="libx264",
            ),
        ),
        (
            "subtitles",
            SubtitleOptions(
                mode=StreamMode.ENCODE,
                encoder="aac",
            ),
        ),
    ],
)
def test_encoder_category_mismatch(
    request_model,
    capabilities,
    category,
    options,
):
    request = replace(
        request_model,
        **{category: options},
    )

    with pytest.raises(
        ValidationError,
        match="encoder",
    ):
        validate_conversion_execution(
            request,
            capabilities,
        )


def test_available_muxer(
    request_model,
    capabilities,
):
    request = replace(
        request_model,
        container="mp4",
    )

    validate_conversion_execution(
        request,
        capabilities,
    )


def test_unavailable_muxer(
    request_model,
    capabilities,
):
    request = replace(
        request_model,
        container="unknown",
    )

    with pytest.raises(
        ValidationError,
        match="Muxer",
    ):
        validate_conversion_execution(
            request,
            capabilities,
        )


def test_copy_requires_no_encoder(
    request_model,
):
    validate_conversion_execution(
        request_model,
        FFmpegCapabilities(),
    )


def test_validation_does_not_create_output(
    request_model,
    capabilities,
):
    validate_conversion_execution(
        request_model,
        capabilities,
    )

    assert not request_model.output_path.exists()

    assert (
        request_model.input_path.read_bytes()
        == b"input media"
    )


@pytest.mark.parametrize(
    "path",
    [
        Path(r"\\server\share\input.mkv"),
        Path(r"\\.\NUL"),
        Path(r"C:input.mkv"),
        Path("input.mkv:stream"),
    ],
)
def test_unsupported_input_path(
    request_model,
    capabilities,
    path,
):
    request = replace(
        request_model,
        input_path=path,
    )

    with pytest.raises(ValidationError):
        validate_conversion_execution(
            request,
            capabilities,
        )


@pytest.mark.parametrize(
    "path",
    [
        Path(r"\\server\share\output.mp4"),
        Path(r"\\.\NUL"),
        Path(r"C:output.mp4"),
        Path("output.mp4:stream"),
        Path("NUL.mp4"),
    ],
)
def test_unsupported_output_path(
    request_model,
    capabilities,
    path,
):
    request = replace(
        request_model,
        output_path=path,
    )

    with pytest.raises(ValidationError):
        validate_conversion_execution(
            request,
            capabilities,
        )


def test_execution_rejects_invalid_quality(
    request_model,
    capabilities,
):
    request = replace(
        request_model,
        video=VideoOptions(
            mode=StreamMode.ENCODE,
            encoder="libx264",
            quality=52,
        ),
    )

    with pytest.raises(
        ValidationError,
        match="must be between",
    ):
        validate_conversion_execution(
            request,
            capabilities,
        )


def test_execution_rejects_conflicting_rate_control(
    request_model,
    capabilities,
):
    request = replace(
        request_model,
        video=VideoOptions(
            mode=StreamMode.ENCODE,
            encoder="libx264",
            quality=23,
            bit_rate=2_000_000,
        ),
    )

    with pytest.raises(
        ValidationError,
        match="cannot be combined",
    ):
        validate_conversion_execution(
            request,
            capabilities,
        )


def test_execution_rejects_lossless_audio_bitrate(
    request_model,
    capabilities,
):
    capabilities = replace(
        capabilities,
        encoders=(
            *capabilities.encoders,
            CodecCapability(
                name="flac",
                codec_type=CodecType.AUDIO,
                description="FLAC",
                flags="A.....",
            ),
        ),
    )

    request = replace(
        request_model,
        audio=AudioOptions(
            mode=StreamMode.ENCODE,
            encoder="flac",
            bit_rate=192_000,
        ),
    )

    with pytest.raises(
        ValidationError,
        match="Audio bit rate is not supported",
    ):
        validate_conversion_execution(
            request,
            capabilities,
        )

    assert not request.output_path.exists()