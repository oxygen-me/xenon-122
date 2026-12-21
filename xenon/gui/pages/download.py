"""Remote media download workspace."""

from PySide6.QtCore import Qt, Signal, QSignalBlocker
from PySide6.QtWidgets import (
    QHBoxLayout,
    QComboBox,
    QLabel,
    QLineEdit,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
    QAbstractItemView,
    QFormLayout,
    QHeaderView,
    QSizePolicy,
    QTableWidget,
    QTableWidgetItem,
)

from xenon.core.conversion_compatibility import CONTAINER_COMPATIBILITY
from xenon.core.download import DownloadMode
from xenon.core.download_selection import (
    DownloadSelection,
    resolve_download_selection,
)
from xenon.core.download_validation import (
    validate_download_url,
)
from xenon.core.errors import ValidationError
from xenon.core.events import EventBus
from xenon.core.remote_media import (
    RemoteFormat,
    RemoteFormatType,
    RemoteMediaInfo,
)
from xenon.core.tasks import TaskManager
from xenon.gui.remote_extraction import (
    RemoteExtractionController,
)
from xenon.gui.styles.tokens import Dimensions, Spacing
from xenon.services.remote_extraction import (
    RemoteExtractionService,
)


class DownloadPage(QWidget):
    """Configure remote media downloads."""

    url_changed = Signal(str)
    media_changed = Signal(object)

    def __init__(
        self,
        event_bus: EventBus,
        task_manager: TaskManager,
        extraction_service: RemoteExtractionService,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)

        self._disposed = False
        self._selection: DownloadSelection | None = None

        self._extraction = RemoteExtractionController(
            event_bus=event_bus,
            task_manager=task_manager,
            extraction_service=extraction_service,
            parent=self,
        )

        self._media_info: RemoteMediaInfo | None = None

        self.setObjectName("downloadPage")

        self._build_ui()
        self._connect_signals()
        self._refresh_extraction_state()

    @property
    def url(self) -> str:
        return self._url_field.text()

    @property
    def media_info(self) -> RemoteMediaInfo | None:
        return self._media_info

    @property
    def is_extracting(self) -> bool:
        return self._extraction.is_extracting

    @property
    def media_ready(self) -> bool:
        return (
            not self.is_extracting
            and self._media_info is not None
        )

    def _build_ui(self) -> None:
        outer_layout = QVBoxLayout(self)
        outer_layout.setContentsMargins(0, 0, 0, 0)
        outer_layout.setSpacing(0)

        self._scroll_area = QScrollArea(self)

        self._scroll_area.setObjectName(
            "downloadScrollArea"
        )

        self._scroll_area.setWidgetResizable(True)

        self._scroll_area.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff
        )

        content = QWidget()
        layout = QVBoxLayout(content)

        layout.setContentsMargins(
            Spacing.XL,
            Spacing.XL,
            Spacing.XL,
            Spacing.XL,
        )

        layout.setSpacing(Spacing.LG)

        heading = QLabel("download")
        heading.setProperty("textRole", "heading")

        description = QLabel(
            "Extract remote media information and "
            "download selected media formats."
        )

        description.setProperty(
            "textRole",
            "secondary",
        )

        description.setWordWrap(True)

        layout.addWidget(heading)
        layout.addWidget(description)
        layout.addWidget(self._build_source_section())

        self._media_section = self._build_media_section()
        self._formats_section = self._build_formats_section()

        layout.addWidget(self._media_section)
        layout.addWidget(self._formats_section)

        self._media_section.hide()
        self._formats_section.hide()

        self._selection_section = self._build_selection_section()
        layout.addWidget(self._selection_section)
        self._selection_section.hide()

        layout.addStretch()

        self._scroll_area.setWidget(content)

        outer_layout.addWidget(self._scroll_area)

    def _create_section(
        self,
        title: str,
    ) -> tuple[QWidget, QVBoxLayout]:
        section = QWidget()

        section.setObjectName("downloadSection")

        section.setAttribute(
            Qt.WidgetAttribute.WA_StyledBackground,
            True,
        )

        layout = QVBoxLayout(section)

        layout.setContentsMargins(
            Spacing.LG,
            Spacing.LG,
            Spacing.LG,
            Spacing.LG,
        )

        layout.setSpacing(Spacing.MD)

        heading = QLabel(title)
        heading.setProperty("textRole", "subheading")

        layout.addWidget(heading)

        return section, layout

    def _build_source_section(self) -> QWidget:
        section, layout = self._create_section("source")

        url_label = QLabel("media URL")

        url_label.setProperty(
            "textRole",
            "secondary",
        )

        self._url_field = QLineEdit()

        self._url_field.setPlaceholderText(
            "Enter a media URL..."
        )

        self._url_field.setAccessibleName(
            "Remote media URL"
        )

        self._url_field.setClearButtonEnabled(True)

        url_label.setBuddy(self._url_field)

        self._extract_button = QPushButton("extract")
        self._cancel_extraction_button = QPushButton(
            "cancel"
        )

        for control in (
            self._url_field,
            self._extract_button,
            self._cancel_extraction_button,
        ):
            control.setFixedHeight(
                Dimensions.CONTROL_HEIGHT
            )

        row = QHBoxLayout()
        row.setSpacing(Spacing.SM)

        row.addWidget(self._url_field, 1)
        row.addWidget(self._extract_button)
        row.addWidget(self._cancel_extraction_button)

        self._extraction_status = QLabel()
        self._extraction_status.setObjectName(
            "downloadExtractionStatus"
        )

        self._extraction_status.setProperty(
            "textRole",
            "secondary",
        )

        self._extraction_status.setTextFormat(
            Qt.TextFormat.PlainText
        )

        self._extraction_status.setWordWrap(True)

        self._extraction_status.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse
        )

        self._extraction_progress = QProgressBar()

        self._extraction_progress.setRange(0, 0)
        self._extraction_progress.setTextVisible(False)

        self._extraction_progress.setAccessibleName(
            "Remote media extraction progress"
        )

        self._extraction_progress.hide()

        layout.addWidget(url_label)
        layout.addLayout(row)
        layout.addWidget(self._extraction_status)
        layout.addWidget(self._extraction_progress)

        return section

    def _connect_signals(self) -> None:
        self._url_field.textChanged.connect(
            self._on_url_changed
        )

        self._url_field.returnPressed.connect(
            self.start_extraction
        )

        self._extract_button.clicked.connect(
            self.start_extraction
        )

        self._cancel_extraction_button.clicked.connect(
            self.cancel_extraction
        )

        self._extraction.changed.connect(
            self._refresh_extraction_state
        )

    def set_url(self, url: str) -> None:
        """Set the source URL without starting extraction."""

        if self._disposed:
            return

        self._url_field.setText(url)

    def _on_url_changed(self, url: str) -> None:
        if self._disposed:
            return

        self._extraction.clear()

        self.url_changed.emit(url)

    def _url_error(self) -> str | None:
        try:
            validate_download_url(self.url)

        except ValidationError as error:
            return str(error)

        return None

    def start_extraction(self) -> None:
        """Extract information for the current source URL."""

        if self._disposed or self.is_extracting:
            return

        error = self._url_error()

        if error is not None:
            self._set_extraction_status(
                error,
                error=True,
            )

            return

        self._extraction.start(self.url)

    def cancel_extraction(self) -> None:
        """Cancel the current extraction operation."""

        if self._disposed:
            return

        self._extraction.cancel()

    def _refresh_extraction_state(self) -> None:
        if self._disposed:
            return

        previous = self._media_info

        self._media_info = self._extraction.media_info

        if self._extraction.is_cancelling:
            self._set_extraction_status(
                "cancelling extraction..."
            )

        elif self.is_extracting:
            self._set_extraction_status(
                "extracting remote media..."
            )

        elif self._extraction.error is not None:
            error = self._extraction.error

            self._set_extraction_status(
                error,
                error=error != "Extraction cancelled.",
            )

        elif self._media_info is not None:
            count = len(self._media_info.formats)

            self._set_extraction_status(
                f"extraction complete: {count} "
                f"{'format' if count == 1 else 'formats'} available"
            )

        elif not self.url:
            self._set_extraction_status(
                "enter a media URL to begin"
            )

        elif (error := self._url_error()) is not None:
            self._set_extraction_status(
                error,
                error=True,
            )

        else:
            self._set_extraction_status(
                "ready to extract"
            )

        self._update_controls()

        if previous is not self._media_info:
            self._refresh_media_presentation()

            self.media_changed.emit(self._media_info)

    def _update_controls(self) -> None:
        busy = self.is_extracting

        self._url_field.setEnabled(
            not self._disposed
        )

        self._extract_button.setEnabled(
            not self._disposed
            and not busy
            and self._url_error() is None
        )

        self._cancel_extraction_button.setEnabled(
            not self._disposed
            and busy
            and not self._extraction.is_cancelling
        )

        self._extraction_progress.setVisible(
            not self._disposed and busy
        )

    def _set_extraction_status(
        self,
        message: str,
        *,
        error: bool = False,
    ) -> None:
        self._extraction_status.setText(message)

        self._extraction_status.setProperty(
            "error",
            error,
        )

        style = self._extraction_status.style()

        style.unpolish(self._extraction_status)
        style.polish(self._extraction_status)

        self._extraction_status.update()

    def dispose(self) -> None:
        """Release the extraction lifecycle controller."""

        if self._disposed:
            return

        self._disposed = True

        self._extraction.changed.disconnect(
            self._refresh_extraction_state
        )

        self._extraction.dispose()

        self._media_info = None

        self._refresh_media_presentation()
        self._update_controls()

    def _build_media_section(self) -> QWidget:
        section, layout = self._create_section(
            "media information"
        )

        form = QFormLayout()

        form.setHorizontalSpacing(Spacing.LG)
        form.setVerticalSpacing(Spacing.SM)

        form.setFieldGrowthPolicy(
            QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow
        )

        self._metadata_fields: dict[str, QLabel] = {}

        fields = (
            ("title", "title"),
            ("uploader", "uploader"),
            ("duration", "duration"),
            ("extractor", "extractor"),
            ("media_id", "media ID"),
            ("live_status", "live status"),
            ("format_count", "available formats"),
        )

        for key, name in fields:
            label = QLabel(name)

            label.setProperty(
                "textRole",
                "secondary",
            )

            value = QLabel("unknown")

            value.setTextFormat(
                Qt.TextFormat.PlainText
            )

            value.setTextInteractionFlags(
                Qt.TextInteractionFlag.TextSelectableByMouse
            )

            value.setWordWrap(True)

            value.setSizePolicy(
                QSizePolicy.Policy.Ignored,
                QSizePolicy.Policy.Preferred,
            )

            self._metadata_fields[key] = value

            form.addRow(label, value)

        layout.addLayout(form)

        return section

    @staticmethod
    def _format_duration(
        duration: float | None,
    ) -> str:
        if duration is None:
            return "unknown"

        seconds = int(duration)

        hours, remainder = divmod(seconds, 3600)
        minutes, seconds = divmod(remainder, 60)

        return (
            f"{hours:02d}:"
            f"{minutes:02d}:"
            f"{seconds:02d}"
        )

    @staticmethod
    def _format_live_status(
        media: RemoteMediaInfo,
    ) -> str:
        if media.live_status is not None:
            return media.live_status.replace("_", " ")

        if media.is_live is True:
            return "live"

        if media.is_live is False:
            return "not live"

        return "unknown"

    def _populate_metadata(
        self,
        media: RemoteMediaInfo,
    ) -> None:
        values = {
            "title": media.title,
            "uploader": media.uploader or "unknown",
            "duration": self._format_duration(
                media.duration
            ),
            "extractor": (
                media.extractor
                or media.extractor_key
                or "unknown"
            ),
            "media_id": media.media_id,
            "live_status": self._format_live_status(
                media
            ),
            "format_count": str(len(media.formats)),
        }

        for key, value in values.items():
            self._metadata_fields[key].setText(value)

    def _build_formats_section(self) -> QWidget:
        section, layout = self._create_section(
            "available formats"
        )

        self._format_summary = QLabel()

        self._format_summary.setProperty(
            "textRole",
            "secondary",
        )

        self._format_summary.setWordWrap(True)

        self._formats_table = QTableWidget()

        self._formats_table.setObjectName(
            "remoteFormatsTable"
        )

        self._formats_table.setAccessibleName(
            "Available remote media formats"
        )

        headers = (
            "ID",
            "type",
            "extension",
            "video codec",
            "audio codec",
            "resolution",
            "FPS",
            "audio bitrate",
            "channels",
            "size",
            "DRM",
        )

        self._formats_table.setColumnCount(
            len(headers)
        )

        self._formats_table.setHorizontalHeaderLabels(
            headers
        )

        self._formats_table.setEditTriggers(
            QAbstractItemView.EditTrigger.NoEditTriggers
        )

        self._formats_table.setSelectionMode(
            QAbstractItemView.SelectionMode.SingleSelection
        )

        self._formats_table.setSelectionBehavior(
            QAbstractItemView.SelectionBehavior.SelectRows
        )

        self._formats_table.setAlternatingRowColors(True)
        self._formats_table.setSortingEnabled(False)
        self._formats_table.setWordWrap(False)

        self._formats_table.verticalHeader().hide()

        self._formats_table.verticalHeader().setDefaultSectionSize(
            Dimensions.CONTROL_HEIGHT
        )

        header = self._formats_table.horizontalHeader()

        header.setSectionResizeMode(
            QHeaderView.ResizeMode.Interactive
        )

        header.setDefaultSectionSize(120)
        header.setStretchLastSection(False)

        self._formats_table.setMinimumHeight(280)

        layout.addWidget(self._format_summary)
        layout.addWidget(self._formats_table)

        return section

    @staticmethod
    def _format_stream_type(
        format_info: RemoteFormat,
    ) -> str:
        return {
            RemoteFormatType.VIDEO_AUDIO: "video + audio",
            RemoteFormatType.VIDEO_ONLY: "video only",
            RemoteFormatType.AUDIO_ONLY: "audio only",
            RemoteFormatType.UNKNOWN: "unknown",
        }[format_info.format_type]

    @staticmethod
    def _format_codec(codec: str | None) -> str:
        if codec is None:
            return "unknown"

        if codec == "none":
            return "—"

        return codec

    @staticmethod
    def _format_resolution(
        format_info: RemoteFormat,
    ) -> str:
        if format_info.format_type == RemoteFormatType.AUDIO_ONLY:
            return "—"

        if (
            format_info.width is None
            or format_info.height is None
        ):
            return "unknown"

        return (
            f"{format_info.width}"
            f" × {format_info.height}"
        )

    @staticmethod
    def _format_size(
        format_info: RemoteFormat,
    ) -> str:
        size = format_info.estimated_size

        if size is None:
            return "unknown"

        value = float(size)

        units = (
            "B",
            "KiB",
            "MiB",
            "GiB",
            "TiB",
        )

        unit = units[0]

        for unit in units:
            if value < 1024 or unit == units[-1]:
                break

            value /= 1024

        if unit == "B":
            text = f"{size} B"

        else:
            text = f"{value:.2f} {unit}"

        if format_info.is_size_estimated:
            return f"~{text}"

        return text

    @staticmethod
    def _format_drm(
        format_info: RemoteFormat,
    ) -> str:
        if format_info.has_drm is True:
            return "reported"

        if format_info.has_drm is False:
            return "not reported"

        return "unknown"

    def _format_inventory_row(
        self,
        format_info: RemoteFormat,
    ) -> tuple[str, ...]:
        fps = format_info.frame_rate
        bitrate = format_info.audio_bit_rate
        channels = format_info.audio_channels

        video_absent = (
            format_info.video_codec == "none"
        )

        audio_absent = (
            format_info.audio_codec == "none"
        )

        return (
            format_info.format_id,
            self._format_stream_type(format_info),
            format_info.extension or "unknown",
            self._format_codec(
                format_info.video_codec
            ),
            self._format_codec(
                format_info.audio_codec
            ),
            self._format_resolution(format_info),
            (
                f"{fps:g}"
                if fps is not None
                else "—" if video_absent
                else "unknown"
            ),
            (
                f"{bitrate:g} kb/s"
                if bitrate is not None
                else "—" if audio_absent
                else "unknown"
            ),
            (
                str(channels)
                if channels is not None
                else "—" if audio_absent
                else "unknown"
            ),
            self._format_size(format_info),
            self._format_drm(format_info),
        )

    def _populate_formats(
        self,
        media: RemoteMediaInfo,
    ) -> None:
        table = self._formats_table

        table.setUpdatesEnabled(False)

        try:
            table.clearContents()

            table.setRowCount(
                len(media.formats)
            )

            for row, format_info in enumerate(
                media.formats
            ):
                values = self._format_inventory_row(
                    format_info
                )

                for column, value in enumerate(values):
                    item = QTableWidgetItem(value)

                    item.setData(
                        Qt.ItemDataRole.UserRole,
                        format_info.format_id,
                    )

                    table.setItem(row, column, item)

            table.clearSelection()
            table.setCurrentItem(None)

        finally:
            table.setUpdatesEnabled(True)

        self._format_summary.setText(
            f"{len(media.combined_formats)} combined"
            f" · {len(media.video_only_formats)} video only"
            f" · {len(media.audio_only_formats)} audio only"
            f" · {len(media.unknown_formats)} unknown"
        )

    def _refresh_media_presentation(self) -> None:
        media = self._media_info

        if media is None:
            for field in self._metadata_fields.values():
                field.setText("unknown")

            self._formats_table.clearContents()
            self._formats_table.setRowCount(0)

            self._format_summary.clear()

            self._media_section.hide()
            self._formats_section.hide()
            self._reset_selection()
            self._selection_section.hide()

            return

        self._populate_metadata(media)
        self._populate_formats(media)

        self._media_section.show()
        self._formats_section.show()
        self._reset_selection()
        self._selection_section.show()

    @property
    def selection(self) -> DownloadSelection | None:
        return self._selection

    def _build_selection_section(self) -> QWidget:
        section, layout = self._create_section("download configuration")
        form = QFormLayout()
        form.setHorizontalSpacing(Spacing.LG)
        form.setVerticalSpacing(Spacing.SM)
        self._mode_combo = QComboBox()
        for label, mode in (
            ("video + audio", DownloadMode.VIDEO_AUDIO),
            ("video only", DownloadMode.VIDEO_ONLY),
            ("audio only", DownloadMode.AUDIO_ONLY),
        ):
            self._mode_combo.addItem(label, mode)
        self._container_combo = QComboBox()
        self._method_combo = QComboBox()
        for label, value in (("automatic", "auto"), ("manual", "manual")):
            self._method_combo.addItem(label, value)
        self._composition_combo = QComboBox()
        self._composition_combo.addItem("combined", "combined")
        self._composition_combo.addItem("separate streams", "pair")
        self._primary_combo = QComboBox()
        self._audio_combo = QComboBox()
        for label, control in (
            ("mode", self._mode_combo),
            ("container", self._container_combo),
            ("selection", self._method_combo),
            ("stream configuration", self._composition_combo),
            ("format / video", self._primary_combo),
            ("audio format", self._audio_combo),
        ):
            control.setAccessibleName(label)
            control.setFixedHeight(Dimensions.CONTROL_HEIGHT)
            form.addRow(label, control)
        layout.addLayout(form)
        self._selection_summary = QLabel()
        self._selection_summary.setTextFormat(Qt.TextFormat.PlainText)
        self._selection_summary.setWordWrap(True)
        layout.addWidget(self._selection_summary)
        self._mode_combo.currentIndexChanged.connect(self._rebuild_containers)
        self._container_combo.currentIndexChanged.connect(self._refresh_selection)
        self._method_combo.currentIndexChanged.connect(self._rebuild_manual_formats)
        self._composition_combo.currentIndexChanged.connect(self._rebuild_manual_formats)
        self._primary_combo.currentIndexChanged.connect(self._refresh_selection)
        self._audio_combo.currentIndexChanged.connect(self._refresh_selection)
        return section

    def _reset_selection(self) -> None:
        with QSignalBlocker(self._mode_combo), QSignalBlocker(self._method_combo), QSignalBlocker(self._composition_combo):
            self._mode_combo.setCurrentIndex(0)
            self._method_combo.setCurrentIndex(0)
            self._composition_combo.setCurrentIndex(0)
        self._rebuild_containers()

    def _rebuild_containers(self) -> None:
        mode = self._mode_combo.currentData()
        previous = self._container_combo.currentData()
        with QSignalBlocker(self._container_combo):
            self._container_combo.clear()
            for extension, profile in CONTAINER_COMPATIBILITY.items():
                if mode != DownloadMode.AUDIO_ONLY and not profile.video.codecs:
                    continue
                if mode != DownloadMode.VIDEO_ONLY and not profile.audio.codecs:
                    continue
                self._container_combo.addItem(extension, extension)
            preferred = previous if previous is not None else ".mp4"
            index = self._container_combo.findData(preferred)
            if index >= 0:
                self._container_combo.setCurrentIndex(index)
        self._rebuild_manual_formats()

    def _rebuild_manual_formats(self) -> None:
        mode = self._mode_combo.currentData()
        manual = self._method_combo.currentData() == "manual"
        combined_mode = mode == DownloadMode.VIDEO_AUDIO
        pair = combined_mode and self._composition_combo.currentData() == "pair"
        primary_type = (
            RemoteFormatType.AUDIO_ONLY if mode == DownloadMode.AUDIO_ONLY
            else RemoteFormatType.VIDEO_ONLY if pair or mode == DownloadMode.VIDEO_ONLY
            else RemoteFormatType.VIDEO_AUDIO
        )
        media = self._media_info
        formats = media.formats if media is not None else ()
        for combo, kind in ((self._primary_combo, primary_type), (self._audio_combo, RemoteFormatType.AUDIO_ONLY)):
            with QSignalBlocker(combo):
                combo.clear()
                combo.addItem("select a format", None)
                for item in formats:
                    if item.format_type == kind:
                        combo.addItem(f"{item.format_id} · {item.extension or 'unknown'} · {self._format_resolution(item)} · {self._format_size(item)}", item.format_id)
        self._composition_combo.setEnabled(manual and combined_mode)
        self._primary_combo.setEnabled(manual)
        self._audio_combo.setEnabled(manual and pair)
        self._refresh_selection()

    def _refresh_selection(self) -> None:
        self._selection = None
        self._selection_summary.clear()
        media = self._media_info
        if self._disposed or media is None:
            return
        mode = self._mode_combo.currentData()
        extension = self._container_combo.currentData()
        ids = ()
        try:
            if self._method_combo.currentData() == "manual":
                primary = self._primary_combo.currentData()
                if primary is None:
                    raise ValidationError("Select a format.")
                ids = (primary,)
                if mode == DownloadMode.VIDEO_AUDIO and self._composition_combo.currentData() == "pair":
                    audio = self._audio_combo.currentData()
                    if audio is None:
                        raise ValidationError("Select an audio format.")
                    ids += (audio,)
            selection = resolve_download_selection(
                self.url, media, extension=extension, mode=mode, format_ids=ids,
            )
        except ValidationError as error:
            self._selection_summary.setText(str(error))
            return
        self._selection = selection
        processing = "merge" if selection.requires_merge else "remux" if selection.requires_remux else "direct download"
        size = selection.estimated_size
        size_text = "unknown" if size is None else self._format_size(RemoteFormat(format_id="summary", **({"approximate_file_size": size} if selection.is_size_estimated else {"file_size": size})))
        self._selection_summary.setText(
            f"formats: {', '.join(selection.format_ids)} · size: {size_text} · {processing}"
        )
