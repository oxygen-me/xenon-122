"""Background yt-dlp installation discovery."""

import logging

from PySide6.QtCore import QObject, QRunnable, Signal

from xenon.tools.ytdlp_locator import YtDlpLocator


logger = logging.getLogger(__name__)


class YtDlpDiscoverySignals(QObject):
    """Signals emitted by yt-dlp discovery."""

    completed = Signal(object)
    failed = Signal(str)


class YtDlpDiscoveryWorker(QRunnable):
    """Locates and validates a yt-dlp installation."""

    def __init__(
        self,
        locator: YtDlpLocator,
    ) -> None:
        super().__init__()

        self._locator = locator
        self.signals = YtDlpDiscoverySignals()

    def run(self) -> None:
        try:
            installation = self._locator.locate()

        except Exception as error:
            logger.exception(
                "yt-dlp discovery failed."
            )

            self.signals.failed.emit(
                str(error) or type(error).__name__
            )

        else:
            self.signals.completed.emit(
                installation
            )