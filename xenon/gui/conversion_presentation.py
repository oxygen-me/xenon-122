"""Presentation helpers for media conversion."""

from dataclasses import dataclass
from pathlib import Path

from xenon.core.conversion import ConversionResult

from xenon.core.ffmpeg_capabilities import (
    CodecType,
    FFmpegCapabilities,
)

from xenon.core.media import (
    AudioStream,
    MediaInfo,
    MediaStream,
    VideoStream,
)

@dataclass(frozen=True)
class ContainerOption:
    name: str
    extension: str
    muxer: str


CONTAINER_OPTIONS = (
    ContainerOption("MP4", ".mp4", "mp4"),
    ContainerOption("Matroska", ".mkv", "matroska"),
    ContainerOption("WebM", ".webm", "webm"),
    ContainerOption("QuickTime", ".mov", "mov"),
    ContainerOption("AVI", ".avi", "avi"),
    ContainerOption("Windows Media Video", ".wmv", "asf"),
    ContainerOption("Flash Video", ".flv", "flv"),
    ContainerOption("MPEG Transport Stream", ".ts", "mpegts"),
    ContainerOption("MPEG Program Stream", ".mpg", "mpeg"),
    ContainerOption("MP3", ".mp3", "mp3"),
    ContainerOption("M4A", ".m4a", "ipod"),
    ContainerOption("WAV", ".wav", "wav"),
    ContainerOption("FLAC", ".flac", "flac"),
    ContainerOption("AAC", ".aac", "adts"),
    ContainerOption("Ogg", ".ogg", "ogg"),
    ContainerOption("Opus", ".opus", "opus"),
    ContainerOption("AIFF", ".aiff", "aiff"),
    ContainerOption("Windows Media Audio", ".wma", "asf"),
    ContainerOption("Matroska Audio", ".mka", "matroska"),
)


def find_container_option(
    extension: str,
) -> ContainerOption | None:
    extension = extension.lower()

    return next(
        (
            option
            for option in CONTAINER_OPTIONS
            if option.extension == extension
        ),
        None,
    )


def suggest_output_path(
    input_path: Path,
    container: ContainerOption,
) -> Path:
    """Suggest a destination without replacing existing files."""

    stem = f"{input_path.stem}.converted"

    candidate = input_path.with_name(
        f"{stem}{container.extension}"
    )

    index = 2

    while candidate.exists() or candidate.is_symlink():
        candidate = input_path.with_name(
            f"{stem}.{index}{container.extension}"
        )

        index += 1

    return candidate

def get_available_containers(
    capabilities: FFmpegCapabilities,
) -> tuple[ContainerOption, ...]:
    """Return supported containers with installed muxers."""

    return tuple(
        option
        for option in CONTAINER_OPTIONS
        if capabilities.find_muxer(option.muxer) is not None
    )


def get_available_encoders(
    capabilities: FFmpegCapabilities,
    codec_type: CodecType,
) -> tuple[str, ...]:
    """Return installed encoder names for a stream category."""

    return tuple(
        sorted(
            {
                encoder.name
                for encoder in capabilities.get_encoders(
                    codec_type
                )
            }
        )
    )


def format_source_stream(stream: MediaStream) -> str:
    """Format a concise description of an input stream."""

    parts = [
        stream.codec_name or "unknown codec"
    ]

    if isinstance(stream, VideoStream):
        if stream.width and stream.height:
            parts.append(
                f"{stream.width} × {stream.height}"
            )

        if stream.frame_rate is not None:
            parts.append(
                f"{stream.frame_rate:.3f}"
                .rstrip("0")
                .rstrip(".")
                + " fps"
            )

    elif isinstance(stream, AudioStream):
        if stream.sample_rate is not None:
            parts.append(
                f"{stream.sample_rate:,} Hz"
            )

        if stream.channels is not None:
            suffix = (
                "channel"
                if stream.channels == 1
                else "channels"
            )

            parts.append(
                f"{stream.channels} {suffix}"
            )

    if stream.bit_rate is not None:
        parts.append(
            f"{stream.bit_rate / 1000:g} kb/s"
        )

    return " · ".join(parts)


def format_source_streams(
    streams: tuple[MediaStream, ...],
) -> str:
    """Describe every stream in a source category."""

    if not streams:
        return "No source streams."

    return "\n".join(
        f"stream {stream.index}: "
        f"{format_source_stream(stream)}"
        for stream in streams
    )


def format_source_media(media: MediaInfo) -> str:
    """Summarize inspected source media."""

    parts = [
        media.format.format_long_name
        or media.format.format_name
        or "unknown format"
    ]

    if media.format.duration is not None:
        parts.append(
            f"{media.format.duration:.2f} seconds"
        )

    parts.extend(
        (
            f"video: {len(media.video_streams)}",
            f"audio: {len(media.audio_streams)}",
            f"subtitles: {len(media.subtitle_streams)}",
        )
    )

    return " · ".join(parts)


def format_output_size(size: int) -> str:
    """Format an output size using binary units."""

    if size < 0:
        raise ValueError("Output size cannot be negative.")

    if size < 1024:
        suffix = "byte" if size == 1 else "bytes"
        return f"{size:,} {suffix}"

    value = float(size)

    for unit in ("KiB", "MiB", "GiB", "TiB"):
        value /= 1024

        if value < 1024 or unit == "TiB":
            return f"{value:,.2f} {unit}"

    raise AssertionError("Unreachable size unit.")


def format_elapsed_time(seconds: float) -> str:
    """Format conversion elapsed time."""

    from math import isfinite

    if not isfinite(seconds) or seconds < 0:
        raise ValueError("Invalid elapsed time.")

    centiseconds = round(seconds * 100)

    hours, remainder = divmod(
        centiseconds, 360_000
    )

    minutes, remainder = divmod(
        remainder, 6_000
    )

    seconds = remainder / 100

    if hours:
        return (
            f"{hours} h {minutes:02d} min "
            f"{seconds:05.2f} s"
        )

    if minutes:
        return (
            f"{minutes} min {seconds:05.2f} s"
        )

    return f"{seconds:.2f} s"


def format_conversion_result(
    result: ConversionResult,
) -> str:
    """Format a completed conversion summary."""

    return (
        f"output: {result.output_path}\n"
        f"size: {format_output_size(result.output_size)}\n"
        f"elapsed: "
        f"{format_elapsed_time(result.elapsed_time)}"
    )