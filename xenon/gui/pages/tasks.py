"""Centralized background task management page."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractItemView,
    QHeaderView,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from xenon.core.event_types import (
    TaskProgressChanged,
    TaskRegistered,
    TaskRemoved,
    TaskStateChanged,
    TaskWorkerReleased,
)
from xenon.core.events import EventBus
from xenon.core.tasks import Task, TaskManager
from xenon.gui.styles.tokens import Dimensions, Spacing
from xenon.gui.task_presentation import (
    can_cancel_task,
    format_task_progress,
    format_task_status,
)


class TasksPage(QWidget):
    """Observe and manage application background tasks."""

    TASK_ID_ROLE = Qt.ItemDataRole.UserRole

    def __init__(
        self,
        event_bus: EventBus,
        task_manager: TaskManager,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)

        self._task_manager = task_manager

        self._items: dict[str, QTreeWidgetItem] = {}

        self.setObjectName("tasksPage")

        self._build_ui()

        self._subscriptions = (
            event_bus.subscribe(
                TaskRegistered,
                self._on_task_event,
            ),
            event_bus.subscribe(
                TaskRemoved,
                self._on_task_event,
            ),
            event_bus.subscribe(
                TaskStateChanged,
                self._on_task_event,
            ),
            event_bus.subscribe(
                TaskWorkerReleased,
                self._on_task_event,
            ),
            event_bus.subscribe(
                TaskProgressChanged,
                self._on_task_progress,
            ),
        )

        self.refresh()

    def _build_ui(self) -> None:
        heading = QLabel("tasks")
        heading.setProperty("textRole", "title")

        description = QLabel(
            "Monitor and manage background operations."
        )

        description.setProperty(
            "textRole", "secondary"
        )

        self._summary = QLabel()
        self._summary.setProperty(
            "textRole", "secondary"
        )

        self._cancel_button = QPushButton("cancel")
        self._remove_button = QPushButton("remove")
        self._clear_button = QPushButton("clear finished")

        for button in (
            self._cancel_button,
            self._remove_button,
            self._clear_button,
        ):
            button.setFixedHeight(
                Dimensions.CONTROL_HEIGHT
            )

        self._cancel_button.clicked.connect(
            self.cancel_selected
        )

        self._remove_button.clicked.connect(
            self.remove_selected
        )

        self._clear_button.clicked.connect(
            self.clear_finished
        )

        toolbar = QHBoxLayout()
        toolbar.setSpacing(Spacing.SM)

        toolbar.addWidget(self._summary, 1)
        toolbar.addWidget(self._cancel_button)
        toolbar.addWidget(self._remove_button)
        toolbar.addWidget(self._clear_button)

        self._tree = QTreeWidget()

        self._tree.setObjectName("taskList")

        self._tree.setColumnCount(3)

        self._tree.setHeaderLabels(
            ["task", "status", "progress"]
        )

        self._tree.setRootIsDecorated(False)
        self._tree.setItemsExpandable(False)
        self._tree.setAlternatingRowColors(True)
        self._tree.setUniformRowHeights(True)

        self._tree.setSelectionMode(
            QAbstractItemView.SelectionMode.SingleSelection
        )

        self._tree.setSelectionBehavior(
            QAbstractItemView.SelectionBehavior.SelectRows
        )

        header = self._tree.header()

        header.setStretchLastSection(False)

        header.setSectionResizeMode(
            0,
            QHeaderView.ResizeMode.Stretch,
        )

        header.setSectionResizeMode(
            1,
            QHeaderView.ResizeMode.Interactive,
        )

        header.setSectionResizeMode(
            2,
            QHeaderView.ResizeMode.Interactive,
        )

        self._tree.setColumnWidth(1, 140)
        self._tree.setColumnWidth(2, 120)

        self._tree.itemSelectionChanged.connect(
            self._update_controls
        )

        self._error_label = QLabel()

        self._error_label.setObjectName(
            "taskErrorMessage"
        )

        self._error_label.setWordWrap(True)

        self._error_label.setTextFormat(
            Qt.TextFormat.PlainText
        )

        self._error_label.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse
        )

        self._error_label.hide()

        layout = QVBoxLayout(self)

        layout.setContentsMargins(
            Spacing.XL,
            Spacing.XL,
            Spacing.XL,
            Spacing.XL,
        )

        layout.setSpacing(Spacing.MD)

        layout.addWidget(heading)
        layout.addWidget(description)
        layout.addSpacing(Spacing.SM)
        layout.addLayout(toolbar)
        layout.addWidget(self._tree, 1)
        layout.addWidget(self._error_label)

    @property
    def selected_task(self) -> Task | None:
        item = self._tree.currentItem()

        if item is None or not item.isSelected():
            return None

        task_id = item.data(0, self.TASK_ID_ROLE)

        return self._task_manager.get(task_id)

    def refresh(self) -> None:
        tasks = self._task_manager.get_all()

        current_ids = {
            task.id for task in tasks
        }

        for task_id in tuple(self._items):
            if task_id not in current_ids:
                self._remove_item(task_id)

        for task in tasks:
            self._upsert_task(task)

        self._update_controls()

    def _upsert_task(self, task: Task) -> None:
        item = self._items.get(task.id)

        if item is None:
            item = QTreeWidgetItem()

            item.setData(
                0,
                self.TASK_ID_ROLE,
                task.id,
            )

            self._items[task.id] = item

            self._tree.insertTopLevelItem(0, item)

        item.setText(0, task.name)

        item.setText(
            1,
            format_task_status(task.status),
        )

        item.setText(
            2,
            format_task_progress(task),
        )

        item.setToolTip(0, task.name)
        item.setToolTip(1, task.error or "")

    def _remove_item(self, task_id: str) -> None:
        item = self._items.pop(task_id, None)

        if item is None:
            return

        index = self._tree.indexOfTopLevelItem(item)

        if index >= 0:
            self._tree.takeTopLevelItem(index)

    def _on_task_event(
            self,
            event: (
                    TaskRegistered
                    | TaskRemoved
                    | TaskStateChanged
                    | TaskWorkerReleased
            ),
    ) -> None:
        task = self._task_manager.get(event.task_id)

        if task is None:
            self._remove_item(event.task_id)
        else:
            self._upsert_task(task)

        self._update_controls()

    def _update_controls(self) -> None:
        task = self.selected_task

        tasks = self._task_manager.get_all()

        active = sum(
            not item.is_finished
            for item in tasks
        )

        finished = len(tasks) - active

        self._summary.setText(
            f"{active} active · {finished} finished"
        )

        self._cancel_button.setEnabled(
            task is not None
            and can_cancel_task(task)
        )

        self._remove_button.setEnabled(
            task is not None
            and self._task_manager.can_remove(task.id)
        )

        self._clear_button.setEnabled(
            any(
                self._task_manager.can_remove(item.id)
                for item in tasks
            )
        )

        error = task.error if task is not None else None

        self._error_label.setText(error or "")
        self._error_label.setVisible(bool(error))

    def cancel_selected(self) -> None:
        task = self.selected_task

        if task is None or not can_cancel_task(task):
            return

        self._task_manager.request_cancellation(
            task.id
        )

        self._update_controls()

    def remove_selected(self) -> None:
        task = self.selected_task

        if task is None:
            return

        if not self._task_manager.can_remove(task.id):
            return

        self._task_manager.remove(task.id)

    def clear_finished(self) -> None:
        for task in self._task_manager.get_all():
            if self._task_manager.can_remove(task.id):
                self._task_manager.remove(task.id)

    def dispose(self) -> None:
        """Release external event subscriptions."""

        for subscription in self._subscriptions:
            subscription.cancel()

    def _on_task_progress(
            self,
            event: TaskProgressChanged,
    ) -> None:
        task = self._task_manager.get(event.task_id)

        if task is None:
            return

        item = self._items.get(task.id)

        if item is None:
            self._upsert_task(task)
            return

        item.setText(
            2,
            format_task_progress(task),
        )