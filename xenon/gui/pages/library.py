"""Local media inventory workspace."""
from pathlib import Path

from PySide6.QtCore import Qt, QTimer, QSignalBlocker, Signal
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QLineEdit,
    QComboBox, QCheckBox, QTreeWidget, QTreeWidgetItem, QAbstractItemView,
    QFileDialog, QMessageBox,
)

from xenon.core.errors import XenonError, ValidationError
from xenon.core.library_scanning import inspect_path
import stat
from xenon.core.event_types import TaskFinished, TaskProgressChanged
from xenon.core.library import LibraryQuery, LibraryMediaType, LibraryAvailability, LibrarySort
from xenon.gui.components.drop_overlay import DropOverlay
from xenon.gui.styles.tokens import Spacing
from xenon.services.library import LibraryIndexResult


class LibraryPage(QWidget):
    inspect_requested = Signal(object)
    convert_requested = Signal(object)

    def __init__(self, service, event_bus, task_manager, parent=None):
        super().__init__(parent)
        self._service = service
        self._task_manager = task_manager
        self._task_id = None
        self._disposed = False
        self._build_ui()
        self._drop_overlay = DropOverlay(self, title="import media", description="Drop files or folders to add them to the library.")
        self._subscriptions = (
            event_bus.subscribe(TaskFinished, self._finished),
            event_bus.subscribe(TaskProgressChanged, self._progress),
        )
        self._update_actions()

    def _build_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(*([Spacing.XL] * 4))
        layout.setSpacing(Spacing.MD)
        heading = QLabel("library")
        heading.setProperty("textRole", "title")
        layout.addWidget(heading)
        self._summary = QLabel()
        self._summary.setProperty("textRole", "secondary")
        layout.addWidget(self._summary)
        toolbar = QHBoxLayout()
        self._buttons = []
        for text, callback in (("import files", self._choose_files), ("import folder", self._choose_folder), ("refresh", self.refresh), ("remove", self.remove_selected)):
            button = QPushButton(text)
            button.clicked.connect(callback)
            toolbar.addWidget(button)
            self._buttons.append(button)
        self._inspect_button = QPushButton("inspect")
        self._convert_button = QPushButton("convert")
        self._inspect_button.clicked.connect(lambda: self._open_selected(self.inspect_requested))
        self._convert_button.clicked.connect(lambda: self._open_selected(self.convert_requested))
        toolbar.addWidget(self._inspect_button)
        toolbar.addWidget(self._convert_button)
        toolbar.addStretch()
        layout.addLayout(toolbar)
        filters = QHBoxLayout()
        self._search = QLineEdit()
        self._search.setPlaceholderText("search library")
        filters.addWidget(self._search, 1)
        self._media_type = QComboBox()
        self._availability = QComboBox()
        self._sort = QComboBox()
        for combo, options in ((self._media_type, LibraryMediaType), (self._availability, LibraryAvailability), (self._sort, LibrarySort)):
            for option in options:
                combo.addItem(option.value, option)
            filters.addWidget(combo)
            combo.currentIndexChanged.connect(self.reload)
        self._descending = QCheckBox("descending")
        filters.addWidget(self._descending)
        self._descending.toggled.connect(self.reload)
        layout.addLayout(filters)
        self._search_timer = QTimer(self)
        self._search_timer.setSingleShot(True)
        self._search_timer.setInterval(200)
        self._search_timer.timeout.connect(self.reload)
        self._search.textChanged.connect(lambda: self._search_timer.start())
        self._tree = QTreeWidget()
        self._tree.setHeaderLabels(["name", "status", "size (bytes)", "duration (s)", "video", "audio", "path"])
        self._tree.setRootIsDecorated(False)
        self._tree.setAlternatingRowColors(True)
        self._tree.setUniformRowHeights(True)
        self._tree.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self._tree.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self._tree.itemSelectionChanged.connect(self._update_actions)
        self._tree.itemDoubleClicked.connect(self._open_double_clicked)
        layout.addWidget(self._tree, 1)
        self._feedback = QLabel()
        self._feedback.setTextFormat(Qt.TextFormat.PlainText)
        self._feedback.setWordWrap(True)
        layout.addWidget(self._feedback)

    def selected_paths(self):
        return tuple(Path(item.data(0, Qt.ItemDataRole.UserRole)) for item in self._tree.selectedItems())

    def _ready(self):
        return not self._disposed and self._task_id is None and self.isEnabled()

    def _update_actions(self):
        ready = self._ready()
        for button in self._buttons:
            button.setEnabled(ready)
        self._buttons[-1].setEnabled(ready and bool(self.selected_paths()))
        available = ready and self._selected_available_path() is not None
        self._inspect_button.setEnabled(available)
        self._convert_button.setEnabled(available)
        self.setAcceptDrops(ready)

    def _selected_available_path(self):
        items = self._tree.selectedItems()
        if len(items) != 1 or items[0].data(0, Qt.ItemDataRole.UserRole + 1):
            return None
        return Path(items[0].data(0, Qt.ItemDataRole.UserRole))

    def _open_double_clicked(self, item, column):
        if item.isSelected():
            self._open_selected(self.inspect_requested)

    def set_operation_error(self, message):
        self._feedback.setToolTip("")
        self._feedback.setText(message)

    def _open_selected(self, signal):
        if not self._ready():
            return
        path = self._selected_available_path()
        if path is None:
            return
        try:
            if not stat.S_ISREG(inspect_path(path).st_mode):
                raise ValidationError("Expected a regular file.")
        except (OSError, XenonError) as error:
            self.set_operation_error(f"Unable to open media: {error}")
            return
        self.set_operation_error("")
        signal.emit(path)

    def reload(self):
        if not self._ready():
            return
        query = LibraryQuery(self._search.text(), self._media_type.currentData(), self._availability.currentData(), self._sort.currentData(), self._descending.isChecked())
        try:
            entries = self._service.query(query)
            stats = self._service.statistics()
        except XenonError as error:
            self.set_operation_error(str(error))
            return
        selected = set(self.selected_paths())
        with QSignalBlocker(self._tree):
            self._tree.clear()
            for entry in entries:
                item = QTreeWidgetItem([entry.path.name, "missing" if entry.missing else "available", str(entry.size), "—" if entry.duration is None else f"{entry.duration:.2f}", entry.video_codec or "—", entry.audio_codec or "—", str(entry.path)])
                item.setData(0, Qt.ItemDataRole.UserRole, str(entry.path))
                item.setData(0, Qt.ItemDataRole.UserRole + 1, entry.missing)
                self._tree.addTopLevelItem(item)
                item.setSelected(entry.path in selected)
        self._summary.setText(f"{len(entries)} shown / {stats.total} files · {stats.missing} missing · {stats.total_bytes:,} bytes")
        self._update_actions()

    def _choose_files(self):
        if self._ready():
            paths, _ = QFileDialog.getOpenFileNames(self, "import media files")
            self.import_paths(tuple(map(Path, paths)))

    def _choose_folder(self):
        if self._ready():
            path = QFileDialog.getExistingDirectory(self, "import media folder")
            if path:
                self.import_paths((Path(path),))

    def _submit(self, callback, *args):
        if not self._ready():
            return
        try:
            task = callback(*args)
        except XenonError as error:
            self.set_operation_error(str(error))
            return
        self._task_id = task.id
        self._feedback.setToolTip("")
        self._feedback.setText("indexing media…")
        self._update_actions()

    def import_paths(self, paths):
        if paths:
            self._submit(self._service.submit_import, paths)

    def refresh(self):
        self._submit(self._service.submit_refresh)

    def remove_selected(self):
        paths = self.selected_paths()
        if not self._ready() or not paths:
            return
        answer = QMessageBox.question(self, "remove records", f"Remove {len(paths)} records from the library? Physical files will not be deleted.", QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No, QMessageBox.StandardButton.No)
        if answer != QMessageBox.StandardButton.Yes or not self._ready():
            return
        try:
            count = self._service.remove(paths)
        except XenonError as error:
            self.set_operation_error(str(error))
            return
        self.set_operation_error(f"{count} records removed")
        self.reload()

    def _progress(self, event):
        if not self._disposed and event.task_id == self._task_id:
            self._feedback.setText(f"indexing media… {event.progress:.0f}%")

    def _finished(self, event):
        if self._disposed or event.task_id != self._task_id:
            return
        task = self._task_manager.get(event.task_id)
        result = task.result if task is not None else None
        self._task_id = None
        if isinstance(result, LibraryIndexResult):
            self._feedback.setText(f"{result.indexed} indexed · {result.skipped} unchanged · {result.missing} missing · {len(result.failures)} failures")
            self._feedback.setToolTip('\n'.join(f'{path}: {error}' for path, error in result.failures[:20]))
        else:
            self._feedback.setText(event.error or str(event.status))
            self._feedback.setToolTip("")
        self._update_actions()
        self.reload()

    def _drop_paths(self, event):
        urls = event.mimeData().urls()
        if not urls or not all(url.isLocalFile() and url.toLocalFile() for url in urls):
            return ()
        return tuple(Path(url.toLocalFile()) for url in urls)

    def dragEnterEvent(self, event):
        if self._ready() and self._drop_paths(event):
            self._drop_overlay.activate()
            event.setDropAction(Qt.DropAction.CopyAction)
            event.accept()
        else:
            self._drop_overlay.deactivate()
            event.ignore()

    def dragMoveEvent(self, event):
        self.dragEnterEvent(event)

    def dragLeaveEvent(self, event):
        self._drop_overlay.deactivate()
        event.accept()

    def dropEvent(self, event):
        self._drop_overlay.deactivate()
        paths = self._drop_paths(event)
        if not self._ready() or not paths:
            event.ignore()
            return
        event.setDropAction(Qt.DropAction.CopyAction)
        event.accept()
        self.import_paths(paths)

    def dispose(self):
        self._disposed = True
        self._search_timer.stop()
        self._drop_overlay.deactivate()
        for subscription in self._subscriptions:
            subscription.cancel()
        self._update_actions()
