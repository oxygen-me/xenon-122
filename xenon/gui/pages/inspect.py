"""Media inspection page."""

from pathlib import Path

from PySide6.QtCore import QMimeData, Qt
from PySide6.QtGui import QDragEnterEvent, QDropEvent, QDragLeaveEvent
from PySide6.QtWidgets import (
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QProgressBar,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from xenon.core.event_types import (
    TaskFinished,
    TaskStateChanged,
)
from xenon.core.events import EventBus
from xenon.core.media import MediaInfo
from xenon.core.media_serialization import (
    serialize_media_info,
)
from xenon.core.tasks import TaskManager, TaskStatus
from xenon.gui.components.drop_overlay import DropOverlay
from xenon.gui.components.media_details import MediaDetails
from xenon.gui.tree_text import serialize_tree
from xenon.gui.styles.tokens import Dimensions, Spacing
from xenon.services.media_probe import MediaProbeService


class InspectPage(QWidget):
    """Inspect local media files asynchronously."""

    def __init__(
        self,
        event_bus: EventBus,
        task_manager: TaskManager,
        media_probe_service: MediaProbeService,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)

        self._task_manager = task_manager
        self._media_probe_service = media_probe_service
        self._media_info: MediaInfo | None = None

        self._selected_path: Path | None = None
        self._active_task_id: str | None = None

        self.setObjectName("inspectPage")
        self.setAcceptDrops(True)

        self._build_ui()

        self._subscriptions = (
            event_bus.subscribe(
                TaskFinished,
                self._on_task_finished,
            ),
            event_bus.subscribe(
                TaskStateChanged,
                self._on_task_state_changed,
            ),
        )

        self._update_controls()

    @property
    def selected_path(self) -> Path | None:
        return self._selected_path

    @property
    def is_inspecting(self) -> bool:
        return self._active_task_id is not None

    def _build_ui(self) -> None:
        self._heading = QLabel("inspect")
        self._heading.setProperty("textRole", "title")

        self._description = QLabel(
            "View container, stream and metadata information "
            "for a local media file."
        )

        self._description.setProperty(
            "textRole", "secondary"
        )

        self._description.setWordWrap(True)

        self._path_field = QLineEdit()
        self._path_field.setReadOnly(True)
        self._path_field.setPlaceholderText(
            "select a media file"
        )
        self._path_field.setAcceptDrops(False)

        self._browse_button = QPushButton("browse")
        self._inspect_button = QPushButton("inspect")
        self._cancel_button = QPushButton("cancel")

        self._browse_button.clicked.connect(
            self._browse
        )

        self._inspect_button.clicked.connect(
            self.start_inspection
        )

        self._cancel_button.clicked.connect(
            self.cancel_inspection
        )

        for control in (
                self._path_field,
                self._browse_button,
                self._inspect_button,
                self._cancel_button,
        ):
            control.setFixedHeight(
                Dimensions.CONTROL_HEIGHT
            )

        file_layout = QHBoxLayout()
        file_layout.setSpacing(Spacing.SM)

        file_layout.addWidget(self._path_field, 1)
        file_layout.addWidget(self._browse_button)
        file_layout.addWidget(self._inspect_button)
        file_layout.addWidget(self._cancel_button)

        self._message_label = QLabel(
            "select or drop a media file to begin"
        )

        self._message_label.setObjectName(
            "inspectionMessage"
        )

        self._message_label.setWordWrap(True)

        self._message_label.setTextFormat(
            Qt.TextFormat.PlainText
        )

        self._message_label.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse
        )

        self._progress_bar = QProgressBar()
        self._progress_bar.setRange(0, 0)
        self._progress_bar.setTextVisible(False)
        self._progress_bar.setFixedHeight(4)
        self._progress_bar.hide()

        self._details = MediaDetails()
        self._details.setAcceptDrops(False)
        self._details.viewport().setAcceptDrops(False)

        self._export_button = QPushButton("export")

        self._export_button.setFixedHeight(
            Dimensions.CONTROL_HEIGHT
        )

        self._export_button.clicked.connect(
            self._export
        )

        results_layout = QHBoxLayout()
        results_layout.setSpacing(Spacing.SM)

        results_layout.addWidget(
            self._message_label,
            1,
        )

        results_layout.addWidget(
            self._export_button
        )

        layout = QVBoxLayout(self)

        layout.setContentsMargins(
            Spacing.XL,
            Spacing.XL,
            Spacing.XL,
            Spacing.XL,
        )

        layout.setSpacing(Spacing.MD)

        layout.addWidget(self._heading)
        layout.addWidget(self._description)
        layout.addSpacing(Spacing.SM)
        layout.addLayout(file_layout)
        layout.addLayout(results_layout)
        layout.addWidget(self._progress_bar)
        layout.addWidget(self._details, 1)

        self._drop_overlay = DropOverlay(
            self,
            title="drop media file",
            description="release to select a file for inspection",
            hint="one local file at a time",
            icon_name="inspect",
        )

    def _browse(self) -> None:
        if self.is_inspecting:
            return

        directory = (
            str(self._selected_path.parent)
            if self._selected_path is not None
            else ""
        )

        filename, _ = QFileDialog.getOpenFileName(
            self,
            "select media file",
            directory,
            "All files (*)",
        )

        if filename:
            self.select_file(Path(filename))

    def select_file(self, path: Path) -> None:
        if self.is_inspecting:
            return

        self._selected_path = path

        self._path_field.setText(str(path))
        self._path_field.setToolTip(str(path))

        self._media_info = None
        self._details.clear()

        self._set_message("ready to inspect")

        self._update_controls()

    def start_inspection(self) -> None:
        if self.is_inspecting:
            return

        if self._selected_path is None:
            return

        self._media_info = None
        self._details.clear()

        try:
            task = self._media_probe_service.submit(
                self._selected_path
            )

        except Exception as error:
            self._set_message(
                f"could not start inspection: {error}",
                error=True,
            )

            return

        self._active_task_id = task.id

        self._set_message("inspecting media...")

        self._update_controls()

    def cancel_inspection(self) -> None:
        if self._active_task_id is None:
            return

        task = self._task_manager.get(
            self._active_task_id
        )

        if task is None:
            return

        if task.status != TaskStatus.RUNNING:
            return

        self._task_manager.request_cancellation(
            task.id
        )

    def _on_task_finished(
        self,
        event: TaskFinished,
    ) -> None:
        if event.task_id != self._active_task_id:
            return

        task = self._task_manager.get(event.task_id)

        self._active_task_id = None

        if task is None:
            self._set_message(
                "inspection result is unavailable",
                error=True,
            )

        elif task.status == TaskStatus.COMPLETED:
            if isinstance(task.result, MediaInfo):
                self._media_info = task.result

                self._details.set_media(task.result)

                self._set_message(
                    "inspection complete"
                )

            else:
                self._set_message(
                    "inspection returned an invalid result",
                    error=True,
                )

        elif task.status == TaskStatus.CANCELLED:
            self._set_message("inspection cancelled")

        elif task.status == TaskStatus.FAILED:
            self._set_message(
                task.error or "inspection failed",
                error=True,
            )

        else:
            self._set_message(
                "unexpected inspection state",
                error=True,
            )

        self._update_controls()

    def _update_controls(self) -> None:
        busy = self.is_inspecting
        if busy:
            self._drop_overlay.deactivate()

        self._browse_button.setEnabled(not busy)

        self._inspect_button.setEnabled(
            not busy and self._selected_path is not None
        )

        task = (
            self._task_manager.get(self._active_task_id)
            if self._active_task_id is not None
            else None
        )

        self._cancel_button.setEnabled(
            task is not None
            and task.status == TaskStatus.RUNNING
        )

        self._export_button.setEnabled(
            not busy and self._media_info is not None
        )

        self._progress_bar.setVisible(busy)

    def _set_message(
        self,
        message: str,
        *,
        error: bool = False,
    ) -> None:
        self._message_label.setText(message)

        self._message_label.setProperty(
            "error", error
        )

        style = self._message_label.style()

        style.unpolish(self._message_label)
        style.polish(self._message_label)

        self._message_label.update()

    def dispose(self) -> None:
        """Release external event subscriptions."""

        for subscription in self._subscriptions:
            subscription.cancel()

    @staticmethod
    def _get_dropped_file(
            mime_data: QMimeData,
    ) -> Path | None:
        if not mime_data.hasUrls():
            return None

        urls = mime_data.urls()

        if len(urls) != 1:
            return None

        url = urls[0]

        if not url.isLocalFile():
            return None

        path = Path(url.toLocalFile())

        if not path.is_file():
            return None

        return path

    def dragEnterEvent(
            self,
            event: QDragEnterEvent,
    ) -> None:
        if (
                not self.is_inspecting
                and self._get_dropped_file(event.mimeData())
                is not None
        ):
            self._drop_overlay.activate()

            event.acceptProposedAction()
            return

        self._drop_overlay.deactivate()

        event.ignore()

    def dragLeaveEvent(
            self,
            event: QDragLeaveEvent,
    ) -> None:
        self._drop_overlay.deactivate()

        event.accept()

    def dropEvent(self, event: QDropEvent) -> None:
        self._drop_overlay.deactivate()

        if self.is_inspecting:
            event.ignore()
            return

        path = self._get_dropped_file(
            event.mimeData()
        )

        if path is None:
            event.ignore()
            return

        self.select_file(path)

        event.acceptProposedAction()

    def export_results(self, path: Path) -> None:
        """Write the current inspection result to a file."""

        if self._media_info is None:
            raise RuntimeError(
                "No inspection results are available."
            )

        if (
            self._selected_path is not None
            and path.resolve() == self._selected_path.resolve()
        ):
            raise ValueError(
                "Cannot overwrite the inspected media file."
            )

        suffix = path.suffix.lower()

        if suffix == ".json":
            content = serialize_media_info(
                self._media_info
            )

        elif suffix == ".txt":
            content = serialize_tree(
                self._details
            )

        else:
            raise ValueError(
                f"Unsupported export format: {suffix}"
            )

        path.write_text(
            content + "\n",
            encoding="utf-8",
        )

    def _export(self) -> None:
        if (
                self._media_info is None
                or self._selected_path is None
                or self.is_inspecting
        ):
            return

        suggested_path = (
                self._selected_path.parent
                / f"{self._selected_path.stem}.inspection.json"
        )

        filename, selected_filter = QFileDialog.getSaveFileName(
            self,
            "export inspection results",
            str(suggested_path),
            "JSON (*.json);;Text (*.txt)",
        )

        if not filename:
            return

        path = Path(filename)

        if not path.suffix:
            suffix = (
                ".txt"
                if selected_filter == "Text (*.txt)"
                else ".json"
            )

            path = path.with_suffix(suffix)

        try:
            if path.resolve() == self._selected_path.resolve():
                raise ValueError(
                    "Cannot overwrite the inspected media file."
                )

            self.export_results(path)

        except (OSError, ValueError, RuntimeError) as error:
            self._set_message(
                f"export failed: {error}",
                error=True,
            )
            return

        self._set_message(
            f"results exported to {path.name}"
        )

    def _on_task_state_changed(
            self,
            event: TaskStateChanged,
    ) -> None:
        if event.task_id != self._active_task_id:
            return

        task = self._task_manager.get(event.task_id)

        if task is None:
            return

        if task.status == TaskStatus.CANCELLING:
            self._set_message(
                "cancelling inspection..."
            )

        self._update_controls()