"""Media information data models."""

from dataclasses import dataclass, field


@dataclass(frozen=True)
class MediaStream:
    """Base representation of a media stream."""

    index: int
    codec_type: str
    codec_name: str | None = None
    codec_long_name: str | None = None
    duration: float | None = None
    bit_rate: int | None = None
    tags: dict[str, str] = field(default_factory=dict)


@dataclass(frozen=True)
class VideoStream(MediaStream):
    """Video-specific stream information."""

    width: int | None = None
    height: int | None = None
    frame_rate: float | None = None
    pixel_format: str | None = None
    aspect_ratio: str | None = None


@dataclass(frozen=True)
class AudioStream(MediaStream):
    """Audio-specific stream information."""

    sample_rate: int | None = None
    channels: int | None = None
    channel_layout: str | None = None
    sample_format: str | None = None


@dataclass(frozen=True)
class SubtitleStream(MediaStream):
    """Subtitle-specific stream information."""


@dataclass(frozen=True)
class MediaFormat:
    """Container-level media information."""

    filename: str
    format_name: str | None = None
    format_long_name: str | None = None
    duration: float | None = None
    size: int | None = None
    bit_rate: int | None = None
    tags: dict[str, str] = field(default_factory=dict)


@dataclass(frozen=True)
class MediaInfo:
    """Complete media inspection result."""

    format: MediaFormat
    streams: tuple[MediaStream, ...]

    @property
    def video_streams(self) -> tuple[VideoStream, ...]:
        return tuple(
            stream for stream in self.streams
            if isinstance(stream, VideoStream)
        )

    @property
    def audio_streams(self) -> tuple[AudioStream, ...]:
        return tuple(
            stream for stream in self.streams
            if isinstance(stream, AudioStream)
        )

    @property
    def subtitle_streams(self) -> tuple[SubtitleStream, ...]:
        return tuple(
            stream for stream in self.streams
            if isinstance(stream, SubtitleStream)
        )