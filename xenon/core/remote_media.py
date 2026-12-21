"""Remote media information and downloadable format models."""

from dataclasses import dataclass
from enum import Enum, auto


class RemoteFormatType(Enum):
    """Stream composition of a remote media format."""

    VIDEO_AUDIO = auto()
    VIDEO_ONLY = auto()
    AUDIO_ONLY = auto()
    UNKNOWN = auto()


@dataclass(frozen=True)
class RemoteFormat:
    """An individually selectable remote media format."""

    format_id: str

    extension: str | None = None
    description: str | None = None
    protocol: str | None = None

    video_codec: str | None = None
    audio_codec: str | None = None

    width: int | None = None
    height: int | None = None
    frame_rate: float | None = None

    video_bit_rate: float | None = None
    audio_bit_rate: float | None = None
    total_bit_rate: float | None = None

    sample_rate: int | None = None
    audio_channels: int | None = None

    file_size: int | None = None
    approximate_file_size: int | None = None

    language: str | None = None
    has_drm: bool | None = None

    @property
    def has_video(self) -> bool:
        return (
            self.video_codec is not None
            and self.video_codec != "none"
        )

    @property
    def has_audio(self) -> bool:
        return (
            self.audio_codec is not None
            and self.audio_codec != "none"
        )

    @property
    def format_type(self) -> RemoteFormatType:
        if self.has_video and self.has_audio:
            return RemoteFormatType.VIDEO_AUDIO

        if self.has_video and self.audio_codec == "none":
            return RemoteFormatType.VIDEO_ONLY

        if self.has_audio and self.video_codec == "none":
            return RemoteFormatType.AUDIO_ONLY

        return RemoteFormatType.UNKNOWN

    @property
    def estimated_size(self) -> int | None:
        if self.file_size is not None:
            return self.file_size

        return self.approximate_file_size

    @property
    def is_size_estimated(self) -> bool:
        return (
            self.file_size is None
            and self.approximate_file_size is not None
        )


@dataclass(frozen=True)
class RemoteMediaInfo:
    """Metadata and available formats for remote media."""

    url: str
    media_id: str
    title: str

    webpage_url: str | None = None
    extractor: str | None = None
    extractor_key: str | None = None

    description: str | None = None
    uploader: str | None = None
    duration: float | None = None
    thumbnail_url: str | None = None

    is_live: bool | None = None
    live_status: str | None = None

    formats: tuple[RemoteFormat, ...] = ()

    @property
    def combined_formats(self) -> tuple[RemoteFormat, ...]:
        return tuple(
            format_info
            for format_info in self.formats
            if (
                format_info.format_type
                == RemoteFormatType.VIDEO_AUDIO
            )
        )

    @property
    def video_only_formats(self) -> tuple[RemoteFormat, ...]:
        return tuple(
            format_info
            for format_info in self.formats
            if (
                format_info.format_type
                == RemoteFormatType.VIDEO_ONLY
            )
        )

    @property
    def audio_only_formats(self) -> tuple[RemoteFormat, ...]:
        return tuple(
            format_info
            for format_info in self.formats
            if (
                format_info.format_type
                == RemoteFormatType.AUDIO_ONLY
            )
        )

    @property
    def unknown_formats(self) -> tuple[RemoteFormat, ...]:
        return tuple(
            format_info
            for format_info in self.formats
            if (
                format_info.format_type
                == RemoteFormatType.UNKNOWN
            )
        )

    def find_format(
        self,
        format_id: str,
    ) -> RemoteFormat | None:
        return next(
            (
                format_info
                for format_info in self.formats
                if format_info.format_id == format_id
            ),
            None,
        )