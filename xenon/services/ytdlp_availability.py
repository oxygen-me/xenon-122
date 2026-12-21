"""Asynchronous yt-dlp availability service."""

from PySide6.QtCore import (
    QObject,
    QThread,
    QThreadPool,
    Qt,
    Slot,
)

from xenon.core.event_types import (
    YtDlpAvailabilityChanged,
)
from xenon.core.events import EventBus
from xenon.core.tool_availability import (
    ToolAvailabilityStatus,
    YtDlpAvailability,
)
from xenon.tools.ytdlp_discovery_worker import (
    YtDlpDiscoveryWorker,
)
from xenon.tools.ytdlp_locator import (
    YtDlpInstallation,
    YtDlpLocator,
)


class YtDlpAvailabilityService(QObject):
    """Maintains a cached yt-dlp availability snapshot."""

    def __init__(
        self,
        event_bus: EventBus,
        locator: YtDlpLocator,
    ) -> None:
        super().__init__()

        self._event_bus = event_bus
        self._locator = locator

        self._availability = YtDlpAvailability()

        self._worker: YtDlpDiscoveryWorker | None = None

        self._thread_pool = QThreadPool(self)
        self._thread_pool.setMaxThreadCount(1)

        self._closing = False

    @property
    def availability(self) -> YtDlpAvailability:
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

        worker = YtDlpDiscoveryWorker(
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
            YtDlpAvailability(
                status=ToolAvailabilityStatus.CHECKING,
            )
        )

        if self._closing:
            self._worker = None
            self._availability = YtDlpAvailability()

            return False

        self._thread_pool.start(worker)

        return True

    @Slot(object)
    def _on_completed(
        self,
        installation: YtDlpInstallation | None,
    ) -> None:
        self._worker = None

        if self._closing:
            return

        if installation is None:
            availability = YtDlpAvailability(
                status=ToolAvailabilityStatus.UNAVAILABLE,
            )

        else:
            availability = YtDlpAvailability(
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
            YtDlpAvailability(
                status=ToolAvailabilityStatus.ERROR,
                error=error,
            )
        )

    def _set_availability(
        self,
        availability: YtDlpAvailability,
    ) -> None:
        self._availability = availability

        self._event_bus.publish(
            YtDlpAvailabilityChanged()
        )

    def shutdown(self, timeout: int = -1) -> bool:
        """Prevent new checks and wait for discovery."""

        self._assert_thread()

        self._closing = True

        return self._thread_pool.waitForDone(timeout)

    def _assert_thread(self) -> None:
        if QThread.currentThread() != self.thread():
            raise RuntimeError(
                "YtDlpAvailabilityService methods must "
                "be called from its owning thread."
            )