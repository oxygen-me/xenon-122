"""Configure a torrent before registration."""

from pathlib import Path
from typing import Callable

from PySide6.QtCore import Qt, QStandardPaths
from PySide6.QtWidgets import (
    QDialog, QDialogButtonBox, QFileDialog, QHBoxLayout, QLabel,
    QLineEdit, QPushButton, QTreeWidget, QTreeWidgetItem, QVBoxLayout,
)

from xenon.core.errors import XenonError, ValidationError
from xenon.core.torrent import (
    TorrentMetadata, TorrentRequest, TorrentSource, TorrentSourceType,
)
from xenon.core.torrent_validation import validate_torrent_request, validate_magnet_uri
from xenon.core.torrent_destination import resolve_torrent_destination
from xenon.gui.styles.tokens import Spacing


class TorrentImportDialog(QDialog):
    """Collect a request; the caller owns registration and native operations."""

    def __init__(self, inspect: Callable[[Path], TorrentMetadata], parent=None,
                 *, allow_magnets: bool = False, initial_source: Path | str | None = None):
        super().__init__(parent)
        self._inspect = inspect
        self._allow_magnets = allow_magnets
        self._metadata = None
        self.request = None
        self.setWindowTitle("add torrent")
        self.resize(640, 480)
        layout = QVBoxLayout(self)
        layout.setSpacing(Spacing.MD)
        self._source = QLineEdit()
        self._source.setPlaceholderText(".torrent file or magnet link" if allow_magnets else ".torrent file")
        browse = QPushButton("browse")
        browse.clicked.connect(self._browse_source)
        preview = QPushButton("inspect")
        preview.clicked.connect(self.inspect_source)
        row = QHBoxLayout()
        row.addWidget(self._source, 1)
        row.addWidget(browse)
        row.addWidget(preview)
        layout.addLayout(row)
        self._files = QTreeWidget()
        self._files.setHeaderLabels(["file", "bytes"])
        self._files.setRootIsDecorated(False)
        layout.addWidget(self._files, 1)
        self._size = QLabel("0 bytes selected")
        layout.addWidget(self._size)
        self._destination = QLineEdit(QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DownloadLocation))
        destination_browse = QPushButton("browse")
        destination_browse.clicked.connect(self._browse_destination)
        row = QHBoxLayout()
        row.addWidget(self._destination, 1)
        row.addWidget(destination_browse)
        layout.addWidget(QLabel("destination"))
        layout.addLayout(row)
        self._feedback = QLabel()
        self._feedback.setTextFormat(Qt.TextFormat.PlainText)
        self._feedback.setWordWrap(True)
        layout.addWidget(self._feedback)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText("register")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        self._source.textChanged.connect(self._clear_preview)
        self._files.itemChanged.connect(self._update_size)
        if initial_source is not None:
            self._source.setText(str(initial_source))
            self.inspect_source()

    def _browse_source(self):
        path, _ = QFileDialog.getOpenFileName(self, "select torrent", "", "Torrent files (*.torrent)")
        if path:
            self._source.setText(path)
            self.inspect_source()

    def _browse_destination(self):
        path = QFileDialog.getExistingDirectory(self, "select destination", self._destination.text())
        if path:
            self._destination.setText(path)

    def _clear_preview(self):
        self._metadata = None
        self._files.clear()
        self._size.setText("0 bytes selected")
        self._feedback.clear()

    def _get_source(self):
        value = self._source.text().strip()
        if not value:
            raise ValidationError("Select a torrent source.")
        if value.lower().startswith("magnet:"):
            if not self._allow_magnets:
                raise ValidationError("Magnet links are not enabled.")
            return TorrentSource(TorrentSourceType.MAGNET, value)
        return TorrentSource(TorrentSourceType.FILE, Path(value))

    def inspect_source(self):
        self._clear_preview()
        try:
            source = self._get_source()
            if source.source_type is TorrentSourceType.MAGNET:
                validate_magnet_uri(source.value)
                self._feedback.setText("Register to fetch metadata, then select files before starting.")
                return
            self._metadata = self._inspect(source.value)
        except XenonError as error:
            self._feedback.setText(str(error))
            return
        for file in self._metadata.selectable_files:
            item = QTreeWidgetItem([str(file.path), str(file.size)])
            item.setData(0, Qt.ItemDataRole.UserRole, file.index)
            item.setCheckState(0, Qt.CheckState.Checked)
            self._files.addTopLevelItem(item)
        self._update_size()

    def _selected_indices(self):
        return tuple(item.data(0, Qt.ItemDataRole.UserRole)
                     for i in range(self._files.topLevelItemCount())
                     if (item := self._files.topLevelItem(i)).checkState(0) == Qt.CheckState.Checked)

    def _update_size(self):
        indices = set(self._selected_indices())
        size = sum(f.size for f in self._metadata.selectable_files if f.index in indices) if self._metadata else 0
        self._size.setText(f"{size:,} bytes selected")

    def accept(self):
        try:
            source = self._get_source()
            if source.source_type is TorrentSourceType.FILE and self._metadata is None:
                raise ValidationError("Inspect the torrent before registering.")
            if not self._destination.text().strip():
                raise ValidationError("Select a destination.")
            request = TorrentRequest(source, Path(self._destination.text()),
                                     self._selected_indices() if self._metadata else None)
            validate_torrent_request(request)
            destination = resolve_torrent_destination(request.destination)
            self.request = TorrentRequest(source, destination, request.selected_file_indices)
        except XenonError as error:
            self._feedback.setText(str(error))
            return
        super().accept()


class TorrentSelectionDialog(QDialog):
    """Edit the selection of a queued transfer without activating it."""

    def __init__(self, transfer, parent=None):
        super().__init__(parent)
        self.setWindowTitle("select torrent files")
        self.resize(640, 480)
        self.indices = None
        self._metadata = transfer.metadata
        layout = QVBoxLayout(self)
        self._files = QTreeWidget()
        self._files.setHeaderLabels(["file", "bytes"])
        self._files.setRootIsDecorated(False)
        layout.addWidget(self._files)
        self._size = QLabel()
        layout.addWidget(self._size)
        selected = transfer.request.selected_file_indices
        for file in self._metadata.selectable_files:
            item = QTreeWidgetItem([str(file.path), str(file.size)])
            item.setData(0, Qt.ItemDataRole.UserRole, file.index)
            item.setCheckState(0, Qt.CheckState.Checked if selected is None or file.index in selected else Qt.CheckState.Unchecked)
            self._files.addTopLevelItem(item)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        self._confirm = buttons.button(QDialogButtonBox.StandardButton.Ok)
        self._confirm.setText("confirm selection")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        self._files.itemChanged.connect(self._update_size)
        self._update_size()

    def _selected_indices(self):
        return tuple(item.data(0, Qt.ItemDataRole.UserRole)
                     for i in range(self._files.topLevelItemCount())
                     if (item := self._files.topLevelItem(i)).checkState(0) == Qt.CheckState.Checked)

    def _update_size(self):
        indices = self._selected_indices()
        self._size.setText(f"{sum(f.size for f in self._metadata.selectable_files if f.index in indices):,} bytes selected")
        self._confirm.setEnabled(bool(indices))

    def accept(self):
        indices = self._selected_indices()
        if indices:
            self.indices = indices
            super().accept()
