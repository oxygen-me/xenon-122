"""Persistent application status bar."""

from PySide6.QtCore import Signal, QSize, Qt
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QToolButton,
    QWidget,
)

from xenon.core.event_types import (
    TaskRegistered,
    TaskRemoved,
    TaskStateChanged,
)
from xenon.core.events import EventBus
from xenon.core.tasks import TaskManager, TaskStatus
from xenon.gui.icons import get_icon
from xenon.gui.styles.tokens import Dimensions, Spacing


class StatusBar(QWidget):
    """Displays application and background task status."""

    tasks_requested = Signal()

    def __init__(
        self,
        event_bus: EventBus,
        task_manager: TaskManager,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)

        self._task_manager = task_manager

        self.setObjectName("statusBar")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setFixedHeight(Dimensions.STATUS_BAR_HEIGHT)

        self._build_ui()

        self._subscriptions = (
            event_bus.subscribe(
                TaskRegistered,
                self._on_task_registry_changed,
            ),
            event_bus.subscribe(
                TaskRemoved,
                self._on_task_registry_changed,
            ),
            event_bus.subscribe(
                TaskStateChanged,
                self._on_task_registry_changed,
            ),
        )

        self._refresh_task_count()

    def _build_ui(self) -> None:
        self._status_label = QLabel("ready")
        self._status_label.setProperty(
            "textRole",
            "secondary",
        )

        self._tasks_button = QToolButton(self)
        self._tasks_button.setObjectName("statusTasksButton")

        self._tasks_button.setToolButtonStyle(
            Qt.ToolButtonStyle.ToolButtonTextBesideIcon
        )

        self._tasks_button.setIconSize(
            QSize(
                Dimensions.ICON_SMALL,
                Dimensions.ICON_SMALL,
            )
        )

        self._tasks_button.setIcon(
            get_icon(
                "tasks",
                size=Dimensions.ICON_SMALL,
            )
        )

        self._tasks_button.setAccessibleName(
            "background tasks"
        )

        self._tasks_button.clicked.connect(
            self.tasks_requested.emit
        )

        layout = QHBoxLayout(self)

        layout.setContentsMargins(
            Spacing.MD,
            0,
            Spacing.SM,
            0,
        )

        layout.setSpacing(Spacing.SM)

        layout.addWidget(self._status_label)
        layout.addStretch()
        layout.addWidget(self._tasks_button)

    @property
    def message(self) -> str:
        return self._status_label.text()

    @property
    def active_task_count(self) -> int:
        active_statuses = (
            TaskStatus.PENDING,
            TaskStatus.RUNNING,
            TaskStatus.CANCELLING,
        )

        return sum(
            task.status in active_statuses
            for task in self._task_manager.get_all()
        )

    def set_message(self, message: str) -> None:
        self._status_label.setText(message)

    def clear_message(self) -> None:
        self.set_message("ready")

    def set_tasks_available(self, available: bool) -> None:
        self._tasks_button.setEnabled(available)

    def _on_task_registry_changed(
            self,
            event: (
                    TaskRegistered
                    | TaskRemoved
                    | TaskStateChanged
            ),
    ) -> None:
        self._refresh_task_count()

    def _refresh_task_count(self) -> None:
        count = self.active_task_count

        label = "task" if count == 1 else "tasks"

        self._tasks_button.setText(
            f"{count} active {label}"
        )

        self._tasks_button.setToolTip(
            f"{count} active {label}"
        )

    def dispose(self) -> None:
        """Release external event subscriptions."""

        for subscription in self._subscriptions:
            subscription.cancel()