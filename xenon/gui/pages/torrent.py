"""Torrent transfer inventory and action dispatch."""

from pathlib import Path

from PySide6.QtCore import Qt, QSignalBlocker, Signal
from PySide6.QtGui import QDragEnterEvent, QDragMoveEvent, QDragLeaveEvent, QDropEvent
from PySide6.QtWidgets import (
    QAbstractItemView, QHeaderView, QHBoxLayout, QLabel, QMessageBox, QPushButton, QTreeWidget,
    QTreeWidgetItem, QVBoxLayout, QWidget,
)

from xenon.core.errors import ValidationError
from xenon.core.local_paths import validate_local_path
from xenon.core.torrent_validation import validate_magnet_uri
from xenon.gui.components.drop_overlay import DropOverlay
from xenon.core.torrent import TorrentStatus, TorrentTransfer, TorrentSourceType
from xenon.gui.pages.torrent_import import TorrentImportDialog, TorrentSelectionDialog
from xenon.gui.styles.tokens import Spacing


def _format_bytes(value: int) -> str:
    for unit in ("B", "KiB", "MiB", "GiB", "TiB"):
        if value < 1024 or unit == "TiB":
            return f"{value:.1f} {unit}" if unit != "B" else f"{value} B"
        value /= 1024


class TorrentPage(QWidget):
    """Present immutable snapshots supplied by the application."""

    registration_requested = Signal(object)
    action_requested = Signal(str, str)
    selection_requested = Signal(str, object)

    TRANSFER_ID_ROLE = Qt.ItemDataRole.UserRole

    def __init__(self, parent: QWidget | None = None, *, inspect=None, allow_magnets=False) -> None:
        super().__init__(parent)
        self._disposed = False
        self._pending_ids: frozenset[str] = frozenset()
        self._dispatching = False
        self._importing = False
        self._selecting = False
        self._inspect = inspect
        self._allow_magnets = allow_magnets
        self._items: dict[str, QTreeWidgetItem] = {}
        self._transfers: dict[str, TorrentTransfer] = {}
        self.setObjectName("torrentPage")
        self._build_ui()
        self._drop_overlay = DropOverlay(
            self, title="drop torrent file",
            description=("Drop a .torrent file or magnet link." if allow_magnets
                         else "Drop a .torrent file to configure its transfer."),
        )
        self.setAcceptDrops(self._inspect is not None)
        self.set_transfers(())

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(*([Spacing.XL] * 4))
        layout.setSpacing(Spacing.MD)
        heading = QLabel("torrents")
        heading.setProperty("textRole", "title")
        description = QLabel("Monitor torrent transfers and their progress. Drop a .torrent file to add a transfer.")
        description.setProperty("textRole", "secondary")
        description.setWordWrap(True)
        self._summary = QLabel()
        self._summary.setProperty("textRole", "secondary")
        self._tree = QTreeWidget()
        self._tree.setObjectName("torrentList")
        self._tree.setHeaderLabels([
            "name", "status", "progress", "size", "download", "upload",
            "peers", "seeds",
        ])
        self._tree.setRootIsDecorated(False)
        self._tree.setItemsExpandable(False)
        self._tree.setAlternatingRowColors(True)
        self._tree.setUniformRowHeights(True)
        self._tree.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self._tree.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        header = self._tree.header()
        header.setStretchLastSection(False)
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        for column, width in enumerate((125, 85, 95, 100, 100, 60, 60), 1):
            header.setSectionResizeMode(column, QHeaderView.ResizeMode.Interactive)
            self._tree.setColumnWidth(column, width)
        self._detail = QLabel()
        self._error_label = QLabel()
        for label in (self._detail, self._error_label):
            label.setTextFormat(Qt.TextFormat.PlainText)
            label.setWordWrap(True)
            label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            label.hide()
        self._detail.setProperty("textRole", "secondary")
        self._error_label.setObjectName("taskErrorMessage")
        self._tree.itemSelectionChanged.connect(self._update_details)
        for widget in (heading, description, self._summary):
            layout.addWidget(widget)
        self._add_button = QPushButton("add torrent")
        self._add_button.setEnabled(self._inspect is not None)
        self._add_button.clicked.connect(lambda: self.open_import())
        layout.addWidget(self._add_button)
        toolbar = QHBoxLayout()
        self._action_buttons = {}
        for action in ("start", "pause", "resume", "cancel", "remove"):
            button = QPushButton(action)
            button.clicked.connect(lambda checked=False, action=action: self.request_action(action))
            self._action_buttons[action] = button
            toolbar.addWidget(button)
        self._select_button = QPushButton("select files")
        self._select_button.clicked.connect(self.open_selection)
        toolbar.addWidget(self._select_button)
        toolbar.addStretch()
        layout.addLayout(toolbar)
        layout.addWidget(self._tree, 1)
        layout.addWidget(self._detail)
        layout.addWidget(self._error_label)
        self._operation_error = QLabel()
        self._operation_error.setTextFormat(Qt.TextFormat.PlainText)
        self._operation_error.setWordWrap(True)
        self._operation_error.setObjectName("taskErrorMessage")
        self._operation_error.hide()
        layout.addWidget(self._operation_error)

    def _can_import(self) -> bool:
        return (not self._disposed and not self._importing
                and self._inspect is not None and self.isEnabled())

    def _get_dropped_file(self, event) -> Path | str | None:
        mime = event.mimeData()
        urls = mime.urls()
        if self._allow_magnets:
            value = (urls[0].toString() if len(urls) == 1 else
                     mime.text().strip() if not urls else "")
            if value.lower().startswith("magnet:"):
                try:
                    validate_magnet_uri(value)
                except ValidationError:
                    return None
                return value
        if len(urls) != 1 or not urls[0].isLocalFile():
            return None
        path = Path(urls[0].toLocalFile())
        try:
            validate_local_path(path)
            if path.suffix.lower() != ".torrent" or not path.is_file():
                return None
        except (ValidationError, OSError):
            return None
        return path

    def dragEnterEvent(self, event: QDragEnterEvent) -> None:
        if not self._can_import() or self._get_dropped_file(event) is None:
            self._drop_overlay.deactivate()
            event.ignore()
            return
        self._drop_overlay.activate()
        event.setDropAction(Qt.DropAction.CopyAction)
        event.accept()

    def dragMoveEvent(self, event: QDragMoveEvent) -> None:
        self.dragEnterEvent(event)

    def dragLeaveEvent(self, event: QDragLeaveEvent) -> None:
        self._drop_overlay.deactivate()
        event.accept()

    def dropEvent(self, event: QDropEvent) -> None:
        self._drop_overlay.deactivate()
        path = self._get_dropped_file(event) if self._can_import() else None
        if path is None:
            event.ignore()
            return
        event.setDropAction(Qt.DropAction.CopyAction)
        event.accept()
        self.open_import(path)

    def open_import(self, source: Path | str | None = None) -> None:
        if not self._can_import():
            return
        self._importing = True
        self._drop_overlay.deactivate()
        self.setAcceptDrops(False)
        self._add_button.setEnabled(False)
        dialog = None
        try:
            dialog = TorrentImportDialog(self._inspect, self, allow_magnets=self._allow_magnets,
                                         initial_source=source)
            if dialog.exec() and dialog.request is not None and not self._disposed and self.isEnabled():
                self.registration_requested.emit(dialog.request)
        finally:
            if dialog is not None:
                dialog.deleteLater()
            self._importing = False
            self.setAcceptDrops(self._can_import())
            self._add_button.setEnabled(self._can_import())

    @property
    def selected_transfer(self) -> TorrentTransfer | None:
        item = self._tree.currentItem()
        if item is None or not item.isSelected():
            return None
        return self._transfers.get(item.data(0, self.TRANSFER_ID_ROLE))

    def set_transfers(self, transfers: tuple[TorrentTransfer, ...]) -> None:
        """Reconcile the inventory without replacing surviving rows."""
        if self._disposed:
            return
        incoming = {transfer.id: transfer for transfer in transfers}
        selected = self.selected_transfer
        self._transfers = incoming
        with QSignalBlocker(self._tree):
            for transfer_id in tuple(self._items):
                if transfer_id not in incoming:
                    item = self._items.pop(transfer_id)
                    self._tree.takeTopLevelItem(self._tree.indexOfTopLevelItem(item))
            for transfer in transfers:
                self._upsert(transfer)
            if selected is not None and selected.id in self._items:
                self._tree.setCurrentItem(self._items[selected.id])
            elif selected is not None:
                self._tree.clearSelection()
                self._tree.setCurrentItem(None)
        self._summary.setText(f"{len(incoming)} transfers")
        self._update_details()

    def _upsert(self, transfer: TorrentTransfer) -> None:
        item = self._items.get(transfer.id)
        if item is None:
            item = QTreeWidgetItem()
            item.setData(0, self.TRANSFER_ID_ROLE, transfer.id)
            self._items[transfer.id] = item
            self._tree.addTopLevelItem(item)
        progress = transfer.progress
        name = transfer.metadata.name if transfer.metadata else "magnet transfer"
        live = transfer.status in (
            TorrentStatus.DOWNLOADING, TorrentStatus.SEEDING,
            TorrentStatus.COMPLETED, TorrentStatus.CHECKING_FILES,
        )
        values = (
            name, transfer.status.name.lower().replace("_", " "),
            f"{progress.percentage:.1f}%" if transfer.metadata else "—",
            _format_bytes(progress.total_bytes) if transfer.metadata else "—",
            _format_bytes(progress.download_rate if live else 0) + "/s",
            _format_bytes(progress.upload_rate if live else 0) + "/s",
            str(progress.peer_count) if live else "—",
            str(progress.seed_count) if live else "—",
        )
        for column, value in enumerate(values):
            if item.text(column) != value:
                item.setText(column, value)

    def _update_details(self) -> None:
        transfer = self.selected_transfer
        self._detail.setText(str(transfer.request.destination) if transfer else "")
        self._detail.setVisible(transfer is not None)
        error = (transfer.error or "") if transfer else ""
        self._error_label.setText(error)
        self._error_label.setVisible(bool(error))
        self._update_actions()

    def set_pending_actions(self, transfer_ids: frozenset[str]) -> None:
        if not self._disposed:
            self._pending_ids = frozenset(transfer_ids)
            self._update_actions()

    def set_operation_error(self, message: str) -> None:
        if not self._disposed:
            self._operation_error.setText(message)
            self._operation_error.setVisible(bool(message))

    def _can_request(self, action: str, transfer: TorrentTransfer | None) -> bool:
        if (self._disposed or self._dispatching or self._selecting or not self.isEnabled() or transfer is None
                or transfer.id in self._pending_ids):
            return False
        status = transfer.status
        return {
            "start": status is TorrentStatus.QUEUED and (
                transfer.request.source.source_type is not TorrentSourceType.MAGNET
                or transfer.request.selected_file_indices is not None),
            "pause": status in (TorrentStatus.CHECKING_FILES, TorrentStatus.DOWNLOADING,
                                TorrentStatus.COMPLETED, TorrentStatus.SEEDING),
            "resume": status is TorrentStatus.PAUSED,
            "cancel": status not in (TorrentStatus.CANCELLED, TorrentStatus.FAILED),
            "remove": True,
        }.get(action, False)

    def _update_actions(self) -> None:
        transfer = self.selected_transfer
        self._select_button.setEnabled(self._can_select(transfer))
        for action, button in self._action_buttons.items():
            button.setEnabled(self._can_request(action, transfer))

    def _can_select(self, transfer):
        return (not self._disposed and not self._selecting and not self._dispatching
                and self.isEnabled() and transfer is not None
                and transfer.id not in self._pending_ids
                and transfer.status is TorrentStatus.QUEUED and transfer.metadata is not None)

    def open_selection(self):
        transfer = self.selected_transfer
        if not self._can_select(transfer):
            return
        self._selecting = True
        self._update_actions()
        dialog = None
        try:
            dialog = TorrentSelectionDialog(transfer, self)
            accepted = dialog.exec()
        finally:
            self._selecting = False
            if dialog is not None:
                dialog.deleteLater()
            self._update_actions()
        current = self.selected_transfer
        if accepted and dialog.indices and current == transfer and self._can_select(current):
            self.selection_requested.emit(current.id, dialog.indices)

    def request_action(self, action: str) -> None:
        transfer = self.selected_transfer
        if not self._can_request(action, transfer):
            return
        if action in ("cancel", "remove"):
            answer = QMessageBox.question(
                self, f"{action} torrent",
                f"{action.capitalize()} the selected transfer? Downloaded files will be kept.",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if answer != QMessageBox.StandardButton.Yes:
                return
        current = self.selected_transfer
        if current is None or current.id != transfer.id or not self._can_request(action, current):
            return
        self.set_operation_error("")
        self._dispatching = True
        self._update_actions()
        try:
            self.action_requested.emit(action, current.id)
        finally:
            self._dispatching = False
            self._update_actions()

    def dispose(self) -> None:
        self._disposed = True
        self.setAcceptDrops(False)
        self._drop_overlay.deactivate()
        self._add_button.setEnabled(False)
        self._update_actions()
