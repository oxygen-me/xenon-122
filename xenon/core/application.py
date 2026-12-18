"""xenon-122 application composition and lifecycle."""

from PySide6.QtWidgets import QApplication
from PySide6.QtCore import QCoreApplication

from xenon.gui.shell import Shell
from xenon.core.events import EventBus
from xenon.metadata import (
    APPLICATION_NAME,
    VERSION,
    ORGANIZATION_NAME,
)


class XenonApplication:
    def __init__(self, argv: list[str]) -> None:
        self.qt = QApplication(argv)
        self._configure_metadata()

        self.event_bus = EventBus()

    def run(self) -> int:
        self.shell = Shell(self.event_bus)
        self.shell.show()
        return self.qt.exec()

    def _configure_metadata(self) -> None:
        QCoreApplication.setApplicationName(APPLICATION_NAME)
        QCoreApplication.setApplicationVersion(VERSION)
        QCoreApplication.setOrganizationName(ORGANIZATION_NAME)