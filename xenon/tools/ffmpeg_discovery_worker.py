"""Background FFmpeg installation discovery."""

import logging

from PySide6.QtCore import QObject, QRunnable, Signal

from xenon.tools.ffmpeg_locator import FFmpegLocator


logger = logging.getLogger(__name__)


class FFmpegDiscoverySignals(QObject):
    """Signals emitted by FFmpeg discovery."""

    completed = Signal(object)
    failed = Signal(str)


class FFmpegDiscoveryWorker(QRunnable):
    """Locates and validates an FFmpeg installation."""

    def __init__(
        self,
        locator: FFmpegLocator,
    ) -> None:
        super().__init__()

        self._locator = locator
        self.signals = FFmpegDiscoverySignals()

    def run(self) -> None:
        try:
            installation = self._locator.locate()

        except Exception as error:
            logger.exception(
                "FFmpeg discovery failed."
            )

            self.signals.failed.emit(
                str(error) or type(error).__name__
            )

        else:
            self.signals.completed.emit(
                installation
            )