"""root xenon-122 widget."""

from PySide6.QtWidgets import QMainWindow

from xenon.core.events import EventBus
from xenon.metadata import APPLICATION_NAME


class Shell(QMainWindow):
    def __init__(self, event_bus: EventBus) -> None:
        super().__init__()

        self.event_bus = event_bus

        self.setWindowTitle(APPLICATION_NAME)