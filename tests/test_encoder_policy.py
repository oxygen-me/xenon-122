"""Tests for shared encoder parameter policies."""

from dataclasses import FrozenInstanceError

import pytest

from xenon.core.encoder_policy import (
    SOFTWARE_PRESETS,
    VIDEO_ENCODER_POLICIES,
    AUDIO_ENCODER_POLICIES,
    get_video_encoder_policy,
    get_audio_encoder_policy,
)


@pytest.mark.parametrize(
    "encoder",
    ["libx264", "libx265"],
)
def test_software_video_policy(encoder):
    policy = get_video_encoder_policy(encoder)

    assert policy.supports_bitrate
    assert policy.supports_quality
    assert policy.supports_preset

    assert policy.quality_range == (0, 51)
    assert policy.presets == SOFTWARE_PRESETS


@pytest.mark.parametrize(
    "encoder",
    [
        "libvpx",
        "libvpx-vp9",
        "libaom-av1",
        "libsvtav1",
        "mpeg4",
        "mpeg2video",
        "unknown",
        None,
    ],
)
def test_generic_video_policy(encoder):
    policy = get_video_encoder_policy(encoder)

    assert policy.supports_bitrate
    assert not policy.supports_quality
    assert not policy.supports_preset

    assert policy.quality_range is None
    assert policy.presets == ()


def test_ffv1_policy():
    policy = get_video_encoder_policy("ffv1")

    assert not policy.supports_bitrate
    assert not policy.supports_quality
    assert not policy.supports_preset


@pytest.mark.parametrize(
    "encoder",
    [
        "aac",
        "libmp3lame",
        "libopus",
        "libvorbis",
        "ac3",
        "eac3",
        "unknown",
        None,
    ],
)
def test_generic_audio_policy(encoder):
    policy = get_audio_encoder_policy(encoder)

    assert policy.supports_bitrate


@pytest.mark.parametrize(
    "encoder",
    [
        "flac",
        "alac",
        "truehd",
        "wavpack",
    ],
)
def test_lossless_audio_policy(encoder):
    policy = get_audio_encoder_policy(encoder)

    assert not policy.supports_bitrate


@pytest.mark.parametrize(
    "encoder",
    [
        "pcm_s16le",
        "pcm_s24le",
        "pcm_s32le",
        "pcm_s16be",
        "pcm_f32le",
        "pcm_u8",
    ],
)
def test_pcm_audio_policy(encoder):
    policy = get_audio_encoder_policy(encoder)

    assert not policy.supports_bitrate


def test_video_policy_immutable():
    policy = get_video_encoder_policy("libx264")

    with pytest.raises(FrozenInstanceError):
        setattr(policy, "supports_bitrate", False)


def test_audio_policy_immutable():
    policy = get_audio_encoder_policy("aac")

    with pytest.raises(FrozenInstanceError):
        setattr(policy, "supports_bitrate", False)


def test_video_policy_mapping_immutable():
    with pytest.raises(TypeError):
        VIDEO_ENCODER_POLICIES["unknown"] = (
            get_video_encoder_policy("libx264")
        )


def test_audio_policy_mapping_immutable():
    with pytest.raises(TypeError):
        AUDIO_ENCODER_POLICIES["unknown"] = (
            get_audio_encoder_policy("flac")
        )