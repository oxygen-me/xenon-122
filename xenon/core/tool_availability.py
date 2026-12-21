"""External tool availability models."""

from dataclasses import dataclass
from enum import Enum, auto

from xenon.tools.ffmpeg_locator import FFmpegInstallation
from xenon.tools.ytdlp_locator import YtDlpInstallation

class ToolAvailabilityStatus(Enum):
    UNCHECKED = auto()
    CHECKING = auto()
    AVAILABLE = auto()
    UNAVAILABLE = auto()
    ERROR = auto()


@dataclass(frozen=True)
class FFmpegAvailability:
    """Snapshot of FFmpeg and FFprobe availability."""

    status: ToolAvailabilityStatus = (
        ToolAvailabilityStatus.UNCHECKED
    )

    installation: FFmpegInstallation | None = None
    error: str | None = None

    @property
    def is_available(self) -> bool:
        return (
            self.status == ToolAvailabilityStatus.AVAILABLE
            and self.installation is not None
        )

    @property
    def is_checking(self) -> bool:
        return (
            self.status == ToolAvailabilityStatus.CHECKING
        )


@dataclass(frozen=True)
class YtDlpAvailability:
    """Snapshot of yt-dlp availability."""

    status: ToolAvailabilityStatus = (
        ToolAvailabilityStatus.UNCHECKED
    )

    installation: YtDlpInstallation | None = None
    error: str | None = None

    @property
    def is_available(self) -> bool:
        return (
            self.status == ToolAvailabilityStatus.AVAILABLE
            and self.installation is not None
        )

    @property
    def is_checking(self) -> bool:
        return (
            self.status == ToolAvailabilityStatus.CHECKING
        )