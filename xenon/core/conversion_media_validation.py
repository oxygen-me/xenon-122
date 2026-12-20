"""Validation of conversion requests against input media."""

from xenon.core.conversion import (
    ConversionRequest,
    StreamMode,
)
from xenon.core.errors import ValidationError
from xenon.core.media import MediaInfo


def validate_conversion_media(
    request: ConversionRequest,
    media: MediaInfo,
) -> None:
    """Ensure the input contains streams selected for output."""

    categories = (
        (
            "video",
            request.video,
            media.video_streams,
        ),
        (
            "audio",
            request.audio,
            media.audio_streams,
        ),
        (
            "subtitle",
            request.subtitles,
            media.subtitle_streams,
        ),
    )

    has_output_streams = False

    for category, options, streams in categories:
        if options.mode == StreamMode.DISCARD:
            continue

        if not streams:
            if options.mode == StreamMode.ENCODE:
                raise ValidationError(
                    f"The input contains no {category} "
                    "streams to encode."
                )

            continue

        has_output_streams = True

    if not has_output_streams:
        raise ValidationError(
            "The conversion would produce no output streams."
        )