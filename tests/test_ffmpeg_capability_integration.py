"""Integration tests against an installed FFmpeg build."""

import pytest

from xenon.core.ffmpeg_capabilities import CodecType
from xenon.engines.ffmpeg_capability_discovery import (
    FFmpegCapabilityDiscovery,
)
from xenon.tools.ffmpeg_locator import FFmpegLocator


@pytest.fixture(scope="module")
def real_capabilities(tmp_path_factory):
    managed_directory = tmp_path_factory.mktemp(
        "ffmpeg_capabilities"
    )

    locator = FFmpegLocator(
        managed_directory=managed_directory,
    )

    if locator.locate() is None:
        pytest.skip(
            "FFmpeg is not available."
        )

    engine = FFmpegCapabilityDiscovery(locator)

    return engine.discover()


def test_real_encoders(real_capabilities):
    assert real_capabilities.encoders


def test_real_decoders(real_capabilities):
    assert real_capabilities.decoders


def test_real_muxers(real_capabilities):
    assert real_capabilities.muxers


def test_real_demuxers(real_capabilities):
    assert real_capabilities.demuxers


def test_real_video_encoders(real_capabilities):
    assert real_capabilities.video_encoders

    assert all(
        encoder.codec_type == CodecType.VIDEO
        for encoder in real_capabilities.video_encoders
    )


def test_real_audio_encoders(real_capabilities):
    assert real_capabilities.audio_encoders

    assert all(
        encoder.codec_type == CodecType.AUDIO
        for encoder in real_capabilities.audio_encoders
    )


def test_real_pcm_encoder(real_capabilities):
    encoder = real_capabilities.find_encoder(
        "pcm_s16le"
    )

    assert encoder is not None
    assert encoder.codec_type == CodecType.AUDIO


def test_real_pcm_decoder(real_capabilities):
    decoder = real_capabilities.find_decoder(
        "pcm_s16le"
    )

    assert decoder is not None
    assert decoder.codec_type == CodecType.AUDIO


def test_real_wav_muxer(real_capabilities):
    assert real_capabilities.find_muxer("wav")


def test_real_wav_demuxer(real_capabilities):
    assert real_capabilities.find_demuxer("wav")


def test_real_hardware_accelerators(
    real_capabilities,
):
    accelerators = (
        real_capabilities.hardware_accelerators
    )

    assert isinstance(accelerators, tuple)

    assert len(accelerators) == len(
        set(accelerators)
    )


def test_real_unique_encoder_names(
    real_capabilities,
):
    names = [
        encoder.name
        for encoder in real_capabilities.encoders
    ]

    assert len(names) == len(set(names))