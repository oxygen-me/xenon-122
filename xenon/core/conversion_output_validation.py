"""Validation of generated conversion output."""

from xenon.core.conversion import (
    ConversionRequest,
    StreamMode,
)
from xenon.core.errors import FFmpegVerificationError
from xenon.core.media import MediaInfo


def validate_conversion_output(
    request: ConversionRequest,
    source: MediaInfo,
    output: MediaInfo,
) -> None:
    """Verify that the output contains the expected streams."""

    categories = (
        (
            "video",
            request.video,
            source.video_streams,
            output.video_streams,
        ),
        (
            "audio",
            request.audio,
            source.audio_streams,
            output.audio_streams,
        ),
        (
            "subtitle",
            request.subtitles,
            source.subtitle_streams,
            output.subtitle_streams,
        ),
    )

    for category, options, source_streams, output_streams in categories:
        expected_count = (
            0
            if options.mode == StreamMode.DISCARD
            else len(source_streams)
        )

        actual_count = len(output_streams)

        if actual_count != expected_count:
            raise FFmpegVerificationError(
                f"Unexpected {category} stream count: "
                f"expected {expected_count}, "
                f"received {actual_count}."
            )

    if not output.streams:
        raise FFmpegVerificationError(
            "The output contains no media streams."
        )

    supported_stream_count = (
        len(output.video_streams)
        + len(output.audio_streams)
        + len(output.subtitle_streams)
    )

    if supported_stream_count != len(output.streams):
        raise FFmpegVerificationError(
            "The output contains unsupported stream types."
        )