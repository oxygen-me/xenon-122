"""Encoder-specific FFmpeg argument generation."""

from xenon.core.conversion import VideoOptions

from xenon.core.encoder_policy import (
    validate_video_encoder_options,
)


def build_video_encoder_options(
    options: VideoOptions,
) -> list[str]:
    """Build encoder-specific video arguments."""

    validate_video_encoder_options(options)

    arguments: list[str] = []

    if options.quality is not None:
        arguments.extend(
            [
                "-crf",
                str(options.quality),
            ]
        )

    if options.preset is not None:
        arguments.extend(
            [
                "-preset",
                options.preset,
            ]
        )

    return arguments