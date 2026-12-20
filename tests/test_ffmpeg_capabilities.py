"""Tests for FFmpeg capability models."""

from dataclasses import FrozenInstanceError

import pytest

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
        decoders=(
            CodecCapability(
                name="h264",
                codec_type=CodecType.VIDEO,
                description="H.264",
                flags="V.....",
            ),
        ),
        muxers=(
            FormatCapability(
                names=("mp4",),
                description="MP4",
            ),
        ),
        demuxers=(
            FormatCapability(
                names=("mov", "mp4", "m4a"),
                description="QuickTime",
            ),
        ),
        hardware_accelerators=(
            "cuda",
            "d3d11va",
        ),
    )


def test_empty_capabilities():
    capabilities = FFmpegCapabilities()

    assert capabilities.encoders == ()
    assert capabilities.decoders == ()
    assert capabilities.muxers == ()
    assert capabilities.demuxers == ()
    assert capabilities.hardware_accelerators == ()


def test_primary_format_name():
    capability = FormatCapability(
        names=("mov", "mp4", "m4a"),
        description="QuickTime",
    )

    assert capability.name == "mov"


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("mov", True),
        ("mp4", True),
        ("m4a", True),
        ("mkv", False),
    ],
)
def test_format_aliases(name, expected):
    capability = FormatCapability(
        names=("mov", "mp4", "m4a"),
        description="QuickTime",
    )

    assert capability.matches(name) == expected


@pytest.mark.parametrize(
    ("property_name", "expected"),
    [
        ("video_encoders", "libx264"),
        ("audio_encoders", "aac"),
        ("subtitle_encoders", "mov_text"),
    ],
)
def test_encoder_categories(
    capabilities,
    property_name,
    expected,
):
    encoders = getattr(
        capabilities,
        property_name,
    )

    assert len(encoders) == 1
    assert encoders[0].name == expected


def test_get_decoders(capabilities):
    decoders = capabilities.get_decoders(
        CodecType.VIDEO
    )

    assert len(decoders) == 1
    assert decoders[0].name == "h264"


def test_empty_decoder_category(capabilities):
    assert capabilities.get_decoders(
        CodecType.AUDIO
    ) == ()


def test_find_encoder(capabilities):
    encoder = capabilities.find_encoder("libx264")

    assert encoder is not None
    assert encoder.codec_type == CodecType.VIDEO


def test_find_decoder(capabilities):
    decoder = capabilities.find_decoder("h264")

    assert decoder is not None
    assert decoder.name == "h264"


def test_find_muxer(capabilities):
    muxer = capabilities.find_muxer("mp4")

    assert muxer is not None
    assert muxer.name == "mp4"


def test_find_demuxer_by_alias(capabilities):
    demuxer = capabilities.find_demuxer("m4a")

    assert demuxer is not None
    assert demuxer.name == "mov"


@pytest.mark.parametrize(
    "method",
    [
        "find_encoder",
        "find_decoder",
        "find_muxer",
        "find_demuxer",
    ],
)
def test_missing_capability(
    capabilities,
    method,
):
    assert getattr(
        capabilities,
        method,
    )("unknown") is None


def test_supported_hardware_accelerator(
    capabilities,
):
    assert capabilities.supports_hardware_accelerator(
        "cuda"
    )


def test_unsupported_hardware_accelerator(
    capabilities,
):
    assert not capabilities.supports_hardware_accelerator(
        "unknown"
    )


def test_capabilities_are_immutable(capabilities):
    with pytest.raises(FrozenInstanceError):
        setattr(capabilities, "encoders", ())