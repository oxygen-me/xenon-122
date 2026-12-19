"""Media information data models."""

from dataclasses import dataclass, field


@dataclass(frozen=True)
class MediaStream:
    index: int
    codec_type: str
    codec_name: str | None = None
    codec_long_name: str | None = None
    duration: float | None = None
    bit_rate: int | None = None
    tags: dict[str, str] = field(default_factory=dict)


@dataclass(frozen=True)
class VideoStream(MediaStream):
    width: int | None = None
    height: int | None = None
    frame_rate: float | None = None
    pixel_format: str | None = None
    aspect_ratio: str | None = None


@dataclass(frozen=True)
class AudioStream(MediaStream):
    sample_rate: int | None = None
    channels: int | None = None
    channel_layout: str | None = None
    sample_format: str | None = None


@dataclass(frozen=True)
class SubtitleStream(MediaStream):
    pass


@dataclass(frozen=True)
class MediaFormat:
    filename: str
    format_name: str | None = None
    format_long_name: str | None = None
    duration: float | None = None
    size: int | None = None
    bit_rate: int | None = None
    tags: dict[str, str] = field(default_factory=dict)


@dataclass(frozen=True)
class MediaInfo:
    format: MediaFormat
    streams: tuple[MediaStream, ...]