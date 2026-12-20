"""Presentation helpers for media conversion."""

from dataclasses import dataclass
from pathlib import Path

from xenon.core.ffmpeg_capabilities import (
    CodecType,
    FFmpegCapabilities,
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