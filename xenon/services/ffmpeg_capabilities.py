"""Asynchronous FFmpeg capability service."""

from threading import Event

from PySide6.QtCore import (
    QObject,
    QThread,
    QThreadPool,
    Qt,
    Slot,
)

from xenon.core.capability_availability import (
    FFmpegCapabilityAvailability,
)
from xenon.core.event_types import (
    FFmpegCapabilitiesChanged,
)
from xenon.core.events import EventBus
from xenon.core.ffmpeg_capabilities import (
    FFmpegCapabilities,
)
from xenon.core.tool_availability import (
    ToolAvailabilityStatus,
)
from xenon.tools.ffmpeg_capability_worker import (
    FFmpegCapabilityWorker,
)
from xenon.tools.ffmpeg_locator import (
    FFmpegInstallation,
    FFmpegLocator,
)


class FFmpegCapabilityService(QObject):
    """Maintains a cached FFmpeg capability snapshot."""

    def __init__(
        self,
        event_bus: EventBus,
        locator: FFmpegLocator,
    ) -> None:
        super().__init__()

        self._event_bus = event_bus
        self._locator = locator

        self._availability = (
            FFmpegCapabilityAvailability()
        )

        self._worker: FFmpegCapabilityWorker | None = None

        self._cancellation_event: Event | None = None

        self._thread_pool = QThreadPool(self)
        self._thread_pool.setMaxThreadCount(1)

        self._closing = False

    @property
    def availability(
        self,
    ) -> FFmpegCapabilityAvailability:
        return self._availability

    def check(self) -> bool:
        """Discover capabilities if not previously checked."""

        self._assert_thread()

        if (
            self._availability.status
            != ToolAvailabilityStatus.UNCHECKED
        ):
            return False

        return self.refresh()

    def refresh(self) -> bool:
        """Start a new background capability discovery."""

        self._assert_thread()

        if self._closing:
            return False

        if self._worker is not None:
            return False

        cancellation_event = Event()

        worker = FFmpegCapabilityWorker(
            self._locator,
            cancellation_event,
        )

        worker.signals.completed.connect(
            self._on_completed,
            Qt.ConnectionType.QueuedConnection,
        )

        worker.signals.failed.connect(
            self._on_failed,
            Qt.ConnectionType.QueuedConnection,
        )

        worker.signals.cancelled.connect(
            self._on_cancelled,
            Qt.ConnectionType.QueuedConnection,
        )

        self._worker = worker
        self._cancellation_event = cancellation_event

        self._set_availability(
            FFmpegCapabilityAvailability(
                status=ToolAvailabilityStatus.CHECKING,
            )
        )

        # Event subscribers run synchronously and may
        # initiate shutdown while CHECKING is published.
        if self._closing:
            self._release_worker()
            return False

        self._thread_pool.start(worker)

        return True

    @Slot(object, object)
    def _on_completed(
        self,
        installation: FFmpegInstallation | None,
        capabilities: FFmpegCapabilities | None,
    ) -> None:
        self._release_worker()

        if self._closing:
            return

        if installation is None:
            availability = FFmpegCapabilityAvailability(
                status=ToolAvailabilityStatus.UNAVAILABLE,
            )

        elif capabilities is None:
            availability = FFmpegCapabilityAvailability(
                status=ToolAvailabilityStatus.ERROR,
                error="Capability discovery returned no result.",
            )

        else:
            availability = FFmpegCapabilityAvailability(
                status=ToolAvailabilityStatus.AVAILABLE,
                installation=installation,
                capabilities=capabilities,
            )

        self._set_availability(availability)

    @Slot(str)
    def _on_failed(self, error: str) -> None:
        self._release_worker()

        if self._closing:
            return

        self._set_availability(
            FFmpegCapabilityAvailability(
                status=ToolAvailabilityStatus.ERROR,
                error=error,
            )
        )

    @Slot()
    def _on_cancelled(self) -> None:
        self._release_worker()

        if self._closing:
            return

        self._set_availability(
            FFmpegCapabilityAvailability()
        )

    def _release_worker(self) -> None:
        self._worker = None
        self._cancellation_event = None

    def _set_availability(
        self,
        availability: FFmpegCapabilityAvailability,
    ) -> None:
        self._availability = availability

        self._event_bus.publish(
            FFmpegCapabilitiesChanged()
        )

    def shutdown(self, timeout: int = -1) -> bool:
        """Prevent new discovery and wait for active work."""

        self._assert_thread()

        self._closing = True

        if self._cancellation_event is not None:
            self._cancellation_event.set()

        return self._thread_pool.waitForDone(timeout)

    def _assert_thread(self) -> None:
        if QThread.currentThread() != self.thread():
            raise RuntimeError(
                "FFmpegCapabilityService methods must "
                "be called from its owning thread."
            )