"""Background FFmpeg capability discovery."""

import logging

from threading import Event

from PySide6.QtCore import (
    QObject,
    QRunnable,
    Signal,
    Slot,
)

from xenon.core.errors import OperationCancelledError
from xenon.engines.ffmpeg_capability_discovery import (
    FFmpegCapabilityDiscovery,
)
from xenon.tools.ffmpeg_locator import FFmpegLocator


logger = logging.getLogger(__name__)


class FFmpegCapabilityWorkerSignals(QObject):
    """Signals emitted by capability discovery workers."""

    completed = Signal(object, object)
    failed = Signal(str)
    cancelled = Signal()


class FFmpegCapabilityWorker(QRunnable):
    """Discover capabilities without blocking the GUI."""

    def __init__(
        self,
        locator: FFmpegLocator,
        cancellation_event: Event,
    ) -> None:
        super().__init__()

        self._locator = locator
        self._cancellation_event = cancellation_event

        self.signals = FFmpegCapabilityWorkerSignals()

    @Slot()
    def run(self) -> None:
        try:
            self._check_cancellation()

            installation = self._locator.locate()

            self._check_cancellation()

            if installation is None:
                self.signals.completed.emit(
                    None,
                    None,
                )

                return

            discovery = FFmpegCapabilityDiscovery(
                self._locator
            )

            capabilities = discovery.discover_executable(
                installation.ffmpeg_path,
                is_cancelled=(
                    self._cancellation_event.is_set
                ),
            )

            self._check_cancellation()

        except OperationCancelledError:
            self.signals.cancelled.emit()

        except Exception as error:
            logger.exception(
                "FFmpeg capability discovery failed."
            )

            self.signals.failed.emit(
                str(error) or type(error).__name__
            )

        else:
            self.signals.completed.emit(
                installation,
                capabilities,
            )

    def _check_cancellation(self) -> None:
        if self._cancellation_event.is_set():
            raise OperationCancelledError(
                "FFmpeg capability discovery cancelled."
            )