"""FFmpeg capability availability models."""

from dataclasses import dataclass

from xenon.core.ffmpeg_capabilities import (
    FFmpegCapabilities,
)
from xenon.core.tool_availability import (
    ToolAvailabilityStatus,
)
from xenon.tools.ffmpeg_locator import (
    FFmpegInstallation,
)


@dataclass(frozen=True)
class FFmpegCapabilityAvailability:
    """Snapshot of an installation's discovered capabilities."""

    status: ToolAvailabilityStatus = (
        ToolAvailabilityStatus.UNCHECKED
    )

    installation: FFmpegInstallation | None = None
    capabilities: FFmpegCapabilities | None = None
    error: str | None = None

    @property
    def is_available(self) -> bool:
        return (
            self.status == ToolAvailabilityStatus.AVAILABLE
            and self.installation is not None
            and self.capabilities is not None
        )

    @property
    def is_checking(self) -> bool:
        return (
            self.status == ToolAvailabilityStatus.CHECKING
        )