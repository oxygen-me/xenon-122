"""Asynchronous FFmpeg availability service."""

from PySide6.QtCore import (
    QObject,
    QThread,
    QThreadPool,
    Qt,
    Slot,
)

from xenon.core.event_types import (
    FFmpegAvailabilityChanged,
)
from xenon.core.events import EventBus
from xenon.core.tool_availability import (
    FFmpegAvailability,
    ToolAvailabilityStatus,
)
from xenon.tools.ffmpeg_discovery_worker import (
    FFmpegDiscoveryWorker,
)
from xenon.tools.ffmpeg_locator import (
    FFmpegInstallation,
    FFmpegLocator,
)


class FFmpegAvailabilityService(QObject):
    """Maintains a cached FFmpeg availability snapshot."""

    def __init__(
        self,
        event_bus: EventBus,
        locator: FFmpegLocator,
    ) -> None:
        super().__init__()

        self._event_bus = event_bus
        self._locator = locator

        self._availability = FFmpegAvailability()

        self._worker: FFmpegDiscoveryWorker | None = None

        self._thread_pool = QThreadPool(self)
        self._thread_pool.setMaxThreadCount(1)

        self._closing = False

    @property
    def availability(self) -> FFmpegAvailability:
        return self._availability

    def check(self) -> bool:
        """Check availability if not previously checked."""

        self._assert_thread()

        if (
            self._availability.status
            != ToolAvailabilityStatus.UNCHECKED
        ):
            return False

        return self.refresh()

    def refresh(self) -> bool:
        """Start a new background availability check."""

        self._assert_thread()

        if self._closing:
            return False

        if self._worker is not None:
            return False

        worker = FFmpegDiscoveryWorker(
            self._locator
        )

        worker.signals.completed.connect(
            self._on_completed,
            Qt.ConnectionType.QueuedConnection,
        )

        worker.signals.failed.connect(
            self._on_failed,
            Qt.ConnectionType.QueuedConnection,
        )

        self._worker = worker

        self._set_availability(
            FFmpegAvailability(
                status=ToolAvailabilityStatus.CHECKING,
            )
        )

        if self._closing:
            self._worker = None
            self._availability = FFmpegAvailability()

            return False

        self._thread_pool.start(worker)

        return True

    @Slot(object)
    def _on_completed(
        self,
        installation: FFmpegInstallation | None,
    ) -> None:
        self._worker = None

        if self._closing:
            return

        if installation is None:
            availability = FFmpegAvailability(
                status=ToolAvailabilityStatus.UNAVAILABLE,
            )

        else:
            availability = FFmpegAvailability(
                status=ToolAvailabilityStatus.AVAILABLE,
                installation=installation,
            )

        self._set_availability(availability)

    @Slot(str)
    def _on_failed(self, error: str) -> None:
        self._worker = None

        if self._closing:
            return

        self._set_availability(
            FFmpegAvailability(
                status=ToolAvailabilityStatus.ERROR,
                error=error,
            )
        )

    def _set_availability(
        self,
        availability: FFmpegAvailability,
    ) -> None:
        self._availability = availability

        self._event_bus.publish(
            FFmpegAvailabilityChanged()
        )

    def shutdown(self, timeout: int = -1) -> bool:
        """Prevent new checks and wait for discovery."""

        self._assert_thread()

        self._closing = True

        return self._thread_pool.waitForDone(timeout)

    def _assert_thread(self) -> None:
        if QThread.currentThread() != self.thread():
            raise RuntimeError(
                "FFmpegAvailabilityService methods must "
                "be called from its owning thread."
            )