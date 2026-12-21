"""Shared parameter policies for media encoders."""

from dataclasses import dataclass
from types import MappingProxyType

from xenon.core.conversion import (
    AudioOptions,
    VideoOptions,
)
from xenon.core.errors import ValidationError


@dataclass(frozen=True)
class VideoEncoderPolicy:
    """Supported video encoder parameters."""

    supports_bitrate: bool = True

    quality_range: tuple[float, float] | None = None

    presets: tuple[str, ...] = ()

    @property
    def supports_quality(self) -> bool:
        return self.quality_range is not None

    @property
    def supports_preset(self) -> bool:
        return bool(self.presets)


@dataclass(frozen=True)
class AudioEncoderPolicy:
    """Supported audio encoder parameters."""

    supports_bitrate: bool = True


SOFTWARE_PRESETS = (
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
)


_DEFAULT_VIDEO_POLICY = VideoEncoderPolicy()

_DEFAULT_AUDIO_POLICY = AudioEncoderPolicy()


_SOFTWARE_CRF_POLICY = VideoEncoderPolicy(
    supports_bitrate=True,
    quality_range=(0, 51),
    presets=SOFTWARE_PRESETS,
)


_LOSSLESS_VIDEO_POLICY = VideoEncoderPolicy(
    supports_bitrate=False,
)


_LOSSLESS_AUDIO_POLICY = AudioEncoderPolicy(
    supports_bitrate=False,
)


VIDEO_ENCODER_POLICIES = MappingProxyType(
    {
        "libx264": _SOFTWARE_CRF_POLICY,
        "libx265": _SOFTWARE_CRF_POLICY,
        "ffv1": _LOSSLESS_VIDEO_POLICY,
    }
)


AUDIO_ENCODER_POLICIES = MappingProxyType(
    {
        "flac": _LOSSLESS_AUDIO_POLICY,
        "alac": _LOSSLESS_AUDIO_POLICY,
        "truehd": _LOSSLESS_AUDIO_POLICY,
        "wavpack": _LOSSLESS_AUDIO_POLICY,
    }
)


def get_video_encoder_policy(
    encoder: str | None,
) -> VideoEncoderPolicy:
    """Return the parameter policy for a video encoder."""

    return VIDEO_ENCODER_POLICIES.get(
        encoder,
        _DEFAULT_VIDEO_POLICY,
    )


def get_audio_encoder_policy(
    encoder: str | None,
) -> AudioEncoderPolicy:
    """Return the parameter policy for an audio encoder."""

    if encoder is not None and encoder.startswith("pcm_"):
        return _LOSSLESS_AUDIO_POLICY

    return AUDIO_ENCODER_POLICIES.get(
        encoder,
        _DEFAULT_AUDIO_POLICY,
    )


def validate_video_encoder_options(
    options: VideoOptions,
) -> None:
    """Validate encoder-specific video parameters."""

    encoder = options.encoder

    policy = get_video_encoder_policy(encoder)

    if (
        options.bit_rate is not None
        and not policy.supports_bitrate
    ):
        raise ValidationError(
            f"Video bit rate is not supported "
            f"for encoder '{encoder}'."
        )

    if options.quality is not None:
        limits = policy.quality_range

        if limits is None:
            raise ValidationError(
                f"Quality control is not supported "
                f"for encoder '{encoder}'."
            )

        minimum, maximum = limits

        if not minimum <= options.quality <= maximum:
            raise ValidationError(
                f"Quality for encoder '{encoder}' "
                f"must be between {minimum} and {maximum}."
            )

        if options.bit_rate is not None:
            raise ValidationError(
                "Video bit rate and CRF quality "
                "cannot be combined in this request."
            )

    if options.preset is not None:
        if not policy.supports_preset:
            raise ValidationError(
                f"Preset control is not supported "
                f"for encoder '{encoder}'."
            )

        if options.preset not in policy.presets:
            raise ValidationError(
                f"Invalid preset '{options.preset}' "
                f"for encoder '{encoder}'."
            )


def validate_audio_encoder_options(
    options: AudioOptions,
) -> None:
    """Validate encoder-specific audio parameters."""

    policy = get_audio_encoder_policy(
        options.encoder
    )

    if (
        options.bit_rate is not None
        and not policy.supports_bitrate
    ):
        raise ValidationError(
            f"Audio bit rate is not supported "
            f"for encoder '{options.encoder}'."
        )