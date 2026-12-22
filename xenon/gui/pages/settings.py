"""Dependency settings workspace."""

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QFileDialog, QFrame, QMessageBox, QHBoxLayout, QLabel, QLineEdit, QPushButton,
    QScrollArea, QVBoxLayout, QWidget,
)

from xenon.core.errors import XenonError
from xenon.core.event_types import TaskFinished
from xenon.tools.installer import install
from xenon.core.event_types import FFmpegAvailabilityChanged, YtDlpAvailabilityChanged
from xenon.core.settings import ApplicationSettings
from xenon.gui.styles.tokens import Spacing


class SettingsPage(QWidget):
    def __init__(self, service, event_bus, ffmpeg, ytdlp, parent=None, *, task_manager=None, tools_root=None):
        super().__init__(parent)
        self._service = service
        self._ffmpeg = ffmpeg
        self._ytdlp = ytdlp
        self._disposed = False
        self._task_manager = task_manager
        self._tools_root = tools_root
        self._install_id = None
        self._installed = False
        self._install_buttons = []
        content = QWidget()
        layout = QVBoxLayout(content)
        layout.setContentsMargins(*([Spacing.XL] * 4))
        layout.setSpacing(Spacing.MD)
        heading = QLabel('settings')
        heading.setProperty('textRole', 'title')
        layout.addWidget(heading)
        layout.addWidget(self._label('Dependency path changes take effect after restarting. Empty paths use automatic discovery.'))
        self._ffmpeg_path, self._ffmpeg_status = self._section(layout, 'FFmpeg / FFprobe', self._browse_ffmpeg)
        self._ytdlp_path, self._ytdlp_status = self._section(layout, 'yt-dlp', self._browse_ytdlp)
        if task_manager is not None and tools_root is not None:
            for tool in ('ffmpeg', 'yt-dlp'):
                button = QPushButton('install managed ' + tool)
                button.clicked.connect(lambda checked=False, tool=tool: self._install(tool))
                layout.addWidget(button)
                self._install_buttons.append(button)
        self._active = self._label('')
        self._notice = self._label('')
        self._feedback = self._label('')
        layout.addWidget(self._active)
        layout.addWidget(self._notice)
        layout.addWidget(self._feedback)
        actions = QHBoxLayout()
        self._save_button = QPushButton('save')
        self._revert_button = QPushButton('revert edits')
        self._defaults_button = QPushButton('restore defaults')
        for button, callback in ((self._save_button, self.save), (self._revert_button, self.revert), (self._defaults_button, self.restore_defaults)):
            button.clicked.connect(callback)
            actions.addWidget(button)
        actions.addStretch()
        layout.addLayout(actions)
        layout.addStretch()
        scroll = QScrollArea(self)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setStyleSheet("QScrollArea { border: none; }")
        scroll.setWidgetResizable(True)
        scroll.setWidget(content)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(scroll)
        self._subscriptions = (
            event_bus.subscribe(TaskFinished, self._install_finished),
            event_bus.subscribe(FFmpegAvailabilityChanged, self._availability_changed),
            event_bus.subscribe(YtDlpAvailabilityChanged, self._availability_changed),
        )
        self.revert()
        self._availability_changed()

    def _install(self, tool):
        if self._disposed or not self.isEnabled() or self._install_id is not None:
            return
        if QMessageBox.question(self, 'Install dependency',
                f'Download and install {tool} from its official distribution?',
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No) != QMessageBox.StandardButton.Yes:
            return
        if self._disposed or not self.isEnabled():
            return
        task = self._task_manager.submit('Install ' + tool, install, self._tools_root, tool)
        self._install_id = task.id
        for button in self._install_buttons:
            button.setEnabled(False)
        self._feedback.setText('Installing dependency. See tasks for progress and cancellation.')

    def _install_finished(self, event):
        if self._disposed or event.task_id != self._install_id:
            return
        self._install_id = None
        for button in self._install_buttons:
            button.setEnabled(True)
        if event.status == 'COMPLETED':
            self._installed = True
            self._feedback.setText('Installation complete. Restart to use it.')
        else:
            self._feedback.setText(event.error or event.status)
        self._update_notice()

    @staticmethod
    def _label(text):
        label = QLabel(text)
        label.setTextFormat(Qt.TextFormat.PlainText)
        label.setWordWrap(True)
        label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        return label

    def _section(self, layout, title, browse):
        heading = QLabel(title)
        heading.setProperty('textRole', 'subheading')
        layout.addWidget(heading)
        status = self._label('')
        layout.addWidget(status)
        row = QHBoxLayout()
        field = QLineEdit()
        field.setAccessibleName(title + ' saved path')
        field.setPlaceholderText('automatic discovery')
        button = QPushButton('browse')
        button.clicked.connect(browse)
        row.addWidget(field, 1)
        row.addWidget(button)
        layout.addLayout(row)
        return field, status

    def _browse_ffmpeg(self):
        path = QFileDialog.getExistingDirectory(self, 'select FFmpeg directory', self._ffmpeg_path.text())
        if path:
            self._ffmpeg_path.setText(path)

    def _browse_ytdlp(self):
        path, _ = QFileDialog.getOpenFileName(self, 'select yt-dlp executable', self._ytdlp_path.text(), 'Executables (*.exe)')
        if path:
            self._ytdlp_path.setText(path)

    def _populate(self, settings):
        self._ffmpeg_path.setText(str(settings.ffmpeg_directory or ''))
        self._ytdlp_path.setText(str(settings.ytdlp_path or ''))

    def revert(self):
        self._populate(self._service.saved)
        self._feedback.clear()
        self._update_notice()

    def restore_defaults(self):
        self._populate(ApplicationSettings())
        self._feedback.setText('Defaults selected. Save to persist changes.')

    def save(self):
        if self._disposed or not self.isEnabled():
            return
        ffmpeg = self._ffmpeg_path.text()
        ytdlp = self._ytdlp_path.text()
        try:
            self._service.save(ApplicationSettings(Path(ffmpeg) if ffmpeg else None, Path(ytdlp) if ytdlp else None))
        except XenonError as error:
            self._feedback.setText(str(error))
            return
        self._populate(self._service.saved)
        self._feedback.setText('Settings saved.')
        self._update_notice()

    def _update_notice(self):
        active = self._service.active
        saved = self._service.saved
        self._active.setText(f'Active overrides: FFmpeg: {active.ffmpeg_directory or "automatic"}; yt-dlp: {active.ytdlp_path or "automatic"}\nSaved overrides: FFmpeg: {saved.ffmpeg_directory or "automatic"}; yt-dlp: {saved.ytdlp_path or "automatic"}')
        if self._service.startup_error:
            self._notice.setText('Configuration error: ' + self._service.startup_error + '. Defaults are active; the existing file is protected.')
        else:
            self._notice.setText('Restart required.' if self._service.restart_required or self._installed else 'No restart required.')

    def _availability_changed(self, event=None):
        if self._disposed:
            return
        for service, label, attribute in ((self._ffmpeg, self._ffmpeg_status, 'directory'), (self._ytdlp, self._ytdlp_status, 'executable_path')):
            snapshot = service.availability
            text = snapshot.status.name.lower()
            if snapshot.installation is not None:
                installation = snapshot.installation
                text += f' — {installation.source}: {getattr(installation, attribute)}'
            if snapshot.error:
                text += ': ' + snapshot.error
            label.setText(text)

    def dispose(self):
        self._disposed = True
        for subscription in self._subscriptions:
            subscription.cancel()
