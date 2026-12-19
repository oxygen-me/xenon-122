"""Root xenon-122 window."""

from PySide6.QtGui import QCloseEvent
from PySide6.QtWidgets import QMainWindow

from xenon.core.events import EventBus
from xenon.core.tasks import TaskManager
from xenon.metadata import APPLICATION_NAME


class Shell(QMainWindow):
    def __init__(
        self,
        event_bus: EventBus,
        task_manager: TaskManager,
    ) -> None:
        super().__init__()

        self.event_bus = event_bus
        self.task_manager = task_manager

        self.setWindowTitle(APPLICATION_NAME)

    def closeEvent(self, event: QCloseEvent) -> None:
        workers_finished = self.task_manager.shutdown(timeout=5000)

        if workers_finished:
            event.accept()
        else:
            event.ignore()
            self.statusBar().showMessage(
                "Background tasks are still running. "
                "Wait for them to finish before closing."
            )