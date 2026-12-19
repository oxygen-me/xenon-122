"""xenon-122 application composition and lifecycle."""

from PySide6.QtCore import QCoreApplication
from PySide6.QtWidgets import QApplication

from xenon.core.events import EventBus
from xenon.core.tasks import TaskManager
from xenon.gui.shell import Shell
from xenon.metadata import (
    APPLICATION_NAME,
    ORGANIZATION_NAME,
    VERSION,
)


class XenonApplication:
    def __init__(self, argv: list[str]) -> None:
        self.qt_app = QApplication(argv)
        self._configure_metadata()

        self.event_bus = EventBus()
        self.task_manager = TaskManager(self.event_bus)

        self.shell: Shell | None = None

    def run(self) -> int:
        self.shell = Shell(
            event_bus=self.event_bus,
            task_manager=self.task_manager,
        )
        self.shell.show()

        return self.qt_app.exec()

    @staticmethod
    def _configure_metadata() -> None:
        QCoreApplication.setApplicationName(APPLICATION_NAME)
        QCoreApplication.setApplicationVersion(VERSION)
        QCoreApplication.setOrganizationName(ORGANIZATION_NAME)