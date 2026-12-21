"""Structural validation for media conversion requests."""

import math

from xenon.core.conversion import (
    AudioOptions,
    ConversionRequest,
    StreamMode,
    SubtitleOptions,
    VideoOptions,
)
from xenon.core.errors import ValidationError
from xenon.core.encoder_policy import (
    validate_audio_encoder_options,
    validate_video_encoder_options,
)


def validate_conversion_request(
    request: ConversionRequest,
) -> None:
    """Validate the internal consistency of a request."""

    if request.input_path == request.output_path:
        raise ValidationError(
            "Input and output paths must be different."
        )

    if request.container is not None:
        _validate_name(
            request.container,
            "Container",
        )

    _validate_video(request.video)
    _validate_audio(request.audio)
    _validate_subtitles(request.subtitles)

    if all(
        options.mode == StreamMode.DISCARD
        for options in (
            request.video,
            request.audio,
            request.subtitles,
        )
    ):
        raise ValidationError(
            "At least one stream category must be retained."
        )


def _validate_video(
    options: VideoOptions,
) -> None:
    _validate_encoder(
        options.mode,
        options.encoder,
        "Video",
    )

    _validate_encoding_options(
        options.mode,
        "Video",
        options.bit_rate,
        options.quality,
        options.preset,
        options.width,
        options.height,
        options.frame_rate,
    )

    _validate_positive_integer(
        options.bit_rate,
        "Video bit rate",
    )

    _validate_positive_integer(
        options.width,
        "Video width",
    )

    _validate_positive_integer(
        options.height,
        "Video height",
    )

    if options.frame_rate is not None:
        if (
            not math.isfinite(options.frame_rate)
            or options.frame_rate <= 0
        ):
            raise ValidationError(
                "Video frame rate must be finite "
                "and greater than zero."
            )

    if options.quality is not None:
        if not math.isfinite(options.quality):
            raise ValidationError(
                "Video quality must be finite."
            )

    if options.preset is not None:
        _validate_name(
            options.preset,
            "Video preset",
        )

    if options.mode == StreamMode.ENCODE:
        validate_video_encoder_options(options)


def _validate_audio(
    options: AudioOptions,
) -> None:
    _validate_encoder(
        options.mode,
        options.encoder,
        "Audio",
    )

    _validate_encoding_options(
        options.mode,
        "Audio",
        options.bit_rate,
        options.sample_rate,
        options.channels,
    )

    _validate_positive_integer(
        options.bit_rate,
        "Audio bit rate",
    )

    _validate_positive_integer(
        options.sample_rate,
        "Audio sample rate",
    )

    _validate_positive_integer(
        options.channels,
        "Audio channel count",
    )

    if options.mode == StreamMode.ENCODE:
        validate_audio_encoder_options(options)


def _validate_subtitles(
    options: SubtitleOptions,
) -> None:
    _validate_encoder(
        options.mode,
        options.encoder,
        "Subtitle",
    )


def _validate_encoder(
    mode: StreamMode,
    encoder: str | None,
    category: str,
) -> None:
    if not isinstance(mode, StreamMode):
        raise ValidationError(
            f"{category} stream mode is invalid."
        )

    if mode == StreamMode.ENCODE:
        if encoder is None:
            raise ValidationError(
                f"{category} encoding requires an encoder."
            )

        _validate_name(
            encoder,
            f"{category} encoder",
        )

        if encoder == "copy":
            raise ValidationError(
                f"{category} stream copying requires COPY mode."
            )

    elif encoder is not None:
        raise ValidationError(
            f"{category} encoder requires ENCODE mode."
        )


def _validate_encoding_options(
    mode: StreamMode,
    category: str,
    *values: object,
) -> None:
    if mode == StreamMode.ENCODE:
        return

    if any(value is not None for value in values):
        raise ValidationError(
            f"{category} encoding options require ENCODE mode."
        )


def _validate_positive_integer(
    value: int | None,
    name: str,
) -> None:
    if value is None:
        return

    if type(value) is not int or value <= 0:
        raise ValidationError(
            f"{name} must be a positive integer."
        )


def _validate_name(
    value: str,
    name: str,
) -> None:
    if (
        not isinstance(value, str)
        or not value
        or value != value.strip()
        or value.startswith("-")
        or any(character.isspace() for character in value)
        or "\x00" in value
    ):
        raise ValidationError(
            f"{name} is invalid."
        )