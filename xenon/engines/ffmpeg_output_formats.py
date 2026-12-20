"""Supported single-file FFmpeg output formats."""

from xenon.core.conversion import ConversionRequest
from xenon.core.errors import ValidationError


OUTPUT_FORMATS = {
    ".mp4": "mp4",
    ".m4v": "mp4",
    ".m4a": "ipod",
    ".mov": "mov",
    ".mkv": "matroska",
    ".mka": "matroska",
    ".webm": "webm",
    ".avi": "avi",
    ".wmv": "asf",
    ".wma": "asf",
    ".flv": "flv",
    ".mp3": "mp3",
    ".wav": "wav",
    ".flac": "flac",
    ".aac": "adts",
    ".ogg": "ogg",
    ".opus": "opus",
    ".aiff": "aiff",
    ".aif": "aiff",
    ".ts": "mpegts",
    ".m2ts": "mpegts",
    ".mpg": "mpeg",
    ".mpeg": "mpeg",
}

SUPPORTED_MUXERS = frozenset(
    OUTPUT_FORMATS.values()
)


def resolve_output_format(
    request: ConversionRequest,
) -> str:
    """Resolve a supported single-file output muxer."""

    if request.container is not None:
        if request.container not in SUPPORTED_MUXERS:
            raise ValidationError(
                f"Unsupported output container: "
                f"{request.container}"
            )

        return request.container

    suffix = request.output_path.suffix.lower()

    muxer = OUTPUT_FORMATS.get(suffix)

    if muxer is None:
        raise ValidationError(
            f"Unsupported output file extension: "
            f"{suffix or '(none)'}"
        )

    return muxer