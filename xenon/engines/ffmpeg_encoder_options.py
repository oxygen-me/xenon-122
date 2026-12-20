"""Encoder-specific FFmpeg argument generation."""

from xenon.core.conversion import VideoOptions
from xenon.core.errors import ValidationError


CRF_RANGES = {
    "libx264": (0, 51),
    "libx265": (0, 51),
}

SOFTWARE_PRESETS = frozenset(
    {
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
    }
)

PRESET_ENCODERS = frozenset(
    {
        "libx264",
        "libx265",
    }
)


def build_video_encoder_options(
    options: VideoOptions,
) -> list[str]:
    """Build encoder-specific video arguments."""

    arguments: list[str] = []

    if options.quality is not None:
        arguments.extend(
            _build_quality_options(options)
        )

    if options.preset is not None:
        arguments.extend(
            _build_preset_options(options)
        )

    return arguments


def _build_quality_options(
    options: VideoOptions,
) -> list[str]:
    encoder = options.encoder
    quality = options.quality

    if quality is None:
        return []

    limits = CRF_RANGES.get(encoder)

    if limits is None:
        raise ValidationError(
            f"Quality control is not supported "
            f"for encoder '{encoder}'."
        )

    minimum, maximum = limits

    if not minimum <= quality <= maximum:
        raise ValidationError(
            f"Quality for encoder '{encoder}' "
            f"must be between {minimum} and {maximum}."
        )

    if options.bit_rate is not None:
        raise ValidationError(
            "Video bit rate and CRF quality "
            "cannot be combined in this request."
        )

    return [
        "-crf",
        str(quality),
    ]


def _build_preset_options(
    options: VideoOptions,
) -> list[str]:
    encoder = options.encoder
    preset = options.preset

    if preset is None:
        return []

    if encoder not in PRESET_ENCODERS:
        raise ValidationError(
            f"Preset control is not supported "
            f"for encoder '{encoder}'."
        )

    if preset not in SOFTWARE_PRESETS:
        raise ValidationError(
            f"Invalid preset '{preset}' "
            f"for encoder '{encoder}'."
        )

    return [
        "-preset",
        preset,
    ]