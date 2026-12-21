"""Models for media download requests."""

from dataclasses import dataclass
from enum import Enum, auto
from pathlib import Path


class DownloadMode(Enum):
    """Determines which media stream categories to download."""

    VIDEO_AUDIO = auto()
    VIDEO_ONLY = auto()
    AUDIO_ONLY = auto()


@dataclass(frozen=True)
class DownloadRequest:
    """Describes a requested media download."""

    url: str
    output_path: Path

    mode: DownloadMode = DownloadMode.VIDEO_AUDIO

    format_ids: tuple[str, ...] = ()

    overwrite: bool = False


@dataclass(frozen=True)
class DownloadResult:
    """Result of a successfully committed download."""

    url: str
    output_path: Path
    output_size: int
    elapsed_time: float