"""Models for media conversion requests."""

from dataclasses import dataclass, field
from enum import Enum, auto
from pathlib import Path


class StreamMode(Enum):
    """Determines how a stream category is processed."""

    ENCODE = auto()
    COPY = auto()
    DISCARD = auto()


@dataclass(frozen=True)
class VideoOptions:
    """Video stream processing options."""

    mode: StreamMode = StreamMode.COPY

    encoder: str | None = None
    bit_rate: int | None = None
    quality: float | None = None
    preset: str | None = None

    width: int | None = None
    height: int | None = None
    frame_rate: float | None = None


@dataclass(frozen=True)
class AudioOptions:
    """Audio stream processing options."""

    mode: StreamMode = StreamMode.COPY

    encoder: str | None = None
    bit_rate: int | None = None

    sample_rate: int | None = None
    channels: int | None = None


@dataclass(frozen=True)
class SubtitleOptions:
    """Subtitle stream processing options."""

    mode: StreamMode = StreamMode.COPY

    encoder: str | None = None


@dataclass(frozen=True)
class ConversionRequest:
    """Describes a requested media conversion."""

    input_path: Path
    output_path: Path

    container: str | None = None

    video: VideoOptions = field(
        default_factory=VideoOptions
    )

    audio: AudioOptions = field(
        default_factory=AudioOptions
    )

    subtitles: SubtitleOptions = field(
        default_factory=SubtitleOptions
    )

    preserve_metadata: bool = True
    overwrite: bool = False


@dataclass(frozen=True)
class ConversionResult:
    """Result of a successfully committed conversion."""

    input_path: Path
    output_path: Path
    output_size: int
    elapsed_time: float