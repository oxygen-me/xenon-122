"""Application home page."""

from PySide6.QtCore import Qt, Signal, QSize
from PySide6.QtWidgets import (
    QAbstractItemView,
    QHeaderView,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from xenon.core.event_types import (
    TaskRegistered,
    TaskRemoved,
    TaskStateChanged,
)
from xenon.core.events import EventBus
from xenon.core.tasks import TaskManager, TaskStatus
from xenon.gui.components.ffmpeg_status import FFmpegStatusPanel
from xenon.gui.components.metric_card import MetricCard
from xenon.gui.icons import get_icon
from xenon.gui.navigation import PageId
from xenon.services.ffmpeg_availability import FFmpegAvailabilityService
from xenon.gui.styles.tokens import Dimensions, Spacing
from xenon.gui.task_presentation import format_task_status


class HomePage(QWidget):
    """Provides an overview of application activity."""

    page_requested = Signal(object)

    RECENT_TASK_LIMIT = 5

    def __init__(
        self,
        event_bus: EventBus,
        task_manager: TaskManager,
        ffmpeg_availability_service: FFmpegAvailabilityService,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)

        self._task_manager = task_manager

        self.setObjectName("homePage")

        self._ffmpeg_status_panel = FFmpegStatusPanel(
            event_bus=event_bus,
            availability_service=ffmpeg_availability_service,
            parent=self,
        )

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
        )

        self.refresh()

    def _build_ui(self) -> None:
        heading = QLabel("home")
        heading.setProperty("textRole", "title")

        description = QLabel(
            "Manage your media and background operations."
        )

        description.setProperty(
            "textRole", "secondary"
        )

        description.setWordWrap(True)

        self._active_card = MetricCard("active tasks")
        self._completed_card = MetricCard("completed")
        self._failed_card = MetricCard("failed")

        metrics = QHBoxLayout()
        metrics.setSpacing(Spacing.MD)

        metrics.addWidget(self._active_card, 1)
        metrics.addWidget(self._completed_card, 1)
        metrics.addWidget(self._failed_card, 1)

        actions_heading = QLabel("quick actions")

        actions_heading.setProperty(
            "textRole", "subheading"
        )

        self._inspect_button = self._create_action(
            "inspect media",
            "View media properties and metadata.",
            "inspect",
            PageId.INSPECT,
        )

        self._convert_button = self._create_action(
            "convert media",
            "Convert media formats and configure output streams.",
            "convert",
            PageId.CONVERT,
        )

        actions = QHBoxLayout()
        actions.setSpacing(Spacing.MD)

        actions.addWidget(self._inspect_button, 1)
        actions.addWidget(self._convert_button, 1)

        recent_heading = QLabel("recent activity")

        recent_heading.setProperty(
            "textRole", "subheading"
        )

        self._view_all_button = QPushButton(
            "view all tasks"
        )

        self._view_all_button.setFixedHeight(
            Dimensions.CONTROL_HEIGHT
        )

        self._view_all_button.clicked.connect(
            lambda: self.page_requested.emit(
                PageId.TASKS
            )
        )

        recent_header = QHBoxLayout()

        recent_header.addWidget(recent_heading)
        recent_header.addStretch()
        recent_header.addWidget(self._view_all_button)

        self._recent_tree = QTreeWidget()

        self._recent_tree.setObjectName(
            "recentTaskList"
        )

        self._recent_tree.setColumnCount(2)

        self._recent_tree.setHeaderLabels(
            ["task", "status"]
        )

        self._recent_tree.setRootIsDecorated(False)
        self._recent_tree.setItemsExpandable(False)
        self._recent_tree.setAlternatingRowColors(True)
        self._recent_tree.setUniformRowHeights(True)

        self._recent_tree.setSelectionMode(
            QAbstractItemView.SelectionMode.NoSelection
        )

        self._recent_tree.setFocusPolicy(
            Qt.FocusPolicy.NoFocus
        )

        header = self._recent_tree.header()

        header.setStretchLastSection(False)

        header.setSectionResizeMode(
            0,
            QHeaderView.ResizeMode.Stretch,
        )

        header.setSectionResizeMode(
            1,
            QHeaderView.ResizeMode.Fixed,
        )

        self._recent_tree.setColumnWidth(1, 140)

        self._empty_label = QLabel(
            "no recent activity"
        )

        self._empty_label.setProperty(
            "textRole", "muted"
        )

        self._empty_label.setAlignment(
            Qt.AlignmentFlag.AlignCenter
        )

        self._empty_label.setMinimumHeight(100)

        content = QWidget()

        layout = QVBoxLayout(content)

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
        layout.addLayout(metrics)
        layout.addSpacing(Spacing.SM)
        layout.addWidget(actions_heading)
        layout.addLayout(actions)
        layout.addSpacing(Spacing.SM)
        layout.addLayout(recent_header)
        layout.addWidget(self._recent_tree)
        layout.addWidget(self._empty_label)
        layout.addStretch()

        layout.addWidget(
            self._ffmpeg_status_panel
        )

        scroll_area = QScrollArea(self)

        scroll_area.setObjectName("homeScrollArea")
        scroll_area.setWidgetResizable(True)

        scroll_area.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff
        )

        scroll_area.setWidget(content)

        outer_layout = QVBoxLayout(self)

        outer_layout.setContentsMargins(0, 0, 0, 0)
        outer_layout.setSpacing(0)

        outer_layout.addWidget(scroll_area)

    def _create_action(
        self,
        text: str,
        description: str,
        icon_name: str,
        page_id: PageId,
    ) -> QPushButton:
        button = QPushButton(text)

        button.setProperty("homeAction", True)

        button.setIcon(
            get_icon(
                icon_name,
                size=Dimensions.ICON_LARGE,
            )
        )

        button.setIconSize(
            QSize(
                Dimensions.ICON_LARGE,
                Dimensions.ICON_LARGE,
            )
        )

        button.setMinimumHeight(64)
        button.setToolTip(description)
        button.setAccessibleDescription(description)

        button.clicked.connect(
            lambda: self.page_requested.emit(
                page_id
            )
        )

        return button

    def refresh(self) -> None:
        tasks = self._task_manager.get_all()

        active = sum(
            not task.is_finished
            for task in tasks
        )

        completed = sum(
            task.status == TaskStatus.COMPLETED
            for task in tasks
        )

        failed = sum(
            task.status == TaskStatus.FAILED
            for task in tasks
        )

        self._active_card.set_value(str(active))
        self._completed_card.set_value(str(completed))
        self._failed_card.set_value(str(failed))

        recent = sorted(
            tasks,
            key=lambda task: task.created_at,
            reverse=True,
        )[:self.RECENT_TASK_LIMIT]

        self._recent_tree.clear()

        for task in recent:
            item = QTreeWidgetItem(
                [
                    task.name,
                    format_task_status(task.status),
                ]
            )

            self._recent_tree.addTopLevelItem(item)

        self._recent_tree.setVisible(bool(recent))
        self._empty_label.setVisible(not recent)

    def _on_task_event(
        self,
        event: (
            TaskRegistered
            | TaskRemoved
            | TaskStateChanged
        ),
    ) -> None:
        self.refresh()

    def dispose(self) -> None:
        """Release external event subscriptions."""

        self._ffmpeg_status_panel.dispose()

        for subscription in self._subscriptions:
            subscription.cancel()