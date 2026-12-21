"""Media conversion workspace."""

from pathlib import Path
from dataclasses import replace

from PySide6.QtCore import (
    Qt,
    Signal,
    QSignalBlocker,
    QProcess,
    QUrl,
)
from PySide6.QtGui import (
    QDesktopServices,
    QDragEnterEvent,
    QDragLeaveEvent,
    QDragMoveEvent,
    QDropEvent,
)
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from xenon.core.conversion import (
    ConversionRequest,
    ConversionResult,
    StreamMode,
)
from xenon.core.conversion_validation import (
    validate_conversion_request,
)
from xenon.core.conversion_compatibility import (
    ContainerCompatibility,
    can_copy_streams,
    filter_compatible_encoders,
    get_container_compatibility,
    recommend_stream_configuration,
    supports_stream,
    validate_conversion_compatibility,
)
from xenon.core.errors import ValidationError
from xenon.core.local_paths import validate_local_path
from xenon.gui.components.drop_overlay import DropOverlay
from xenon.gui.conversion_presentation import (
    CONTAINER_OPTIONS,
    ContainerOption,
    get_available_containers,
    get_available_encoders,
    suggest_output_path,
    format_source_media,
    format_source_streams,
    format_conversion_result,
)
from xenon.gui.components.stream_options import (
    AudioOptionsPanel,
    SubtitleOptionsPanel,
    VideoOptionsPanel,
)
from xenon.gui.styles.tokens import Dimensions, Spacing

from xenon.core.event_types import (
    FFmpegCapabilitiesChanged,
    TaskFinished,
    TaskProgressChanged,
    TaskStateChanged,
)
from xenon.core.events import EventBus
from xenon.core.ffmpeg_capabilities import (
    CodecType,
    FFmpegCapabilities,
)
from xenon.core.tool_availability import (
    ToolAvailabilityStatus,
)
from xenon.services.ffmpeg_capabilities import (
    FFmpegCapabilityService,
)

from xenon.core.tasks import TaskManager, TaskStatus
from xenon.services.conversion import ConversionService

from xenon.core.media import MediaInfo
from xenon.core.conversion_media_validation import (
    validate_conversion_media,
)
from xenon.services.media_probe import MediaProbeService


class ConvertPage(QWidget):
    """Configure media conversion requests."""

    input_changed = Signal(object)
    output_changed = Signal(object)
    container_changed = Signal(object)
    configuration_changed = Signal()

    def __init__(
            self,
            parent: QWidget | None = None,
            *,
            event_bus: EventBus | None = None,
            capability_service: FFmpegCapabilityService | None = None,
            task_manager: TaskManager | None = None,
            conversion_service: ConversionService | None = None,
            media_probe_service: MediaProbeService | None = None,
    ) -> None:
        super().__init__(parent)

        if media_probe_service is not None and (
            task_manager is None or event_bus is None
        ):
            raise ValueError(
                "Media inspection requires a task manager "
                "and event bus."
            )

        if capability_service is not None and event_bus is None:
            raise ValueError(
                "Capability discovery requires an event bus."
            )

        if (task_manager is None) != (conversion_service is None):
            raise ValueError(
                "The task manager and conversion service "
                "must be supplied together."
            )

        if conversion_service is not None and event_bus is None:
            raise ValueError(
                "Conversion execution requires an event bus."
            )

        self._event_bus = event_bus
        self._capability_service = capability_service
        self._task_manager = task_manager
        self._conversion_service = conversion_service

        self._capability_subscription = None
        self._task_subscriptions = ()
        self._disposed = False

        self._input_path: Path | None = None
        self._output_path: Path | None = None
        self._output_is_custom = False

        self._active_task_id: str | None = None
        self._conversion_result: ConversionResult | None = None
        self._result_configuration: tuple | None = None

        self._starting_conversion = False
        self._applying_capabilities = False
        self._capabilities_pending = False

        self.setAcceptDrops(True)

        self._media_probe_service = media_probe_service

        self._media_info: MediaInfo | None = None
        self._probe_task_id: str | None = None
        self._probe_starting = False
        self._probe_error: str | None = None

        self._available_encoders: dict[
            CodecType, tuple[str, ...]
        ] = {}

        self._forced_discards: dict[
            CodecType,
            tuple[StreamMode, str | None],
        ] = {}

        self._build_ui()

        self._drop_overlay = DropOverlay(
            self,
            title="drop media file",
            description=(
                "Drop a media file to configure its conversion."
            ),
        )

        self._connect_signals()

        if event_bus is not None:
            if capability_service is not None:
                self._capability_subscription = (
                    event_bus.subscribe(
                        FFmpegCapabilitiesChanged,
                        self._on_capabilities_changed,
                    )
                )

            if task_manager is not None:
                self._task_subscriptions = (
                    event_bus.subscribe(
                        TaskFinished,
                        self._on_task_finished,
                    ),
                    event_bus.subscribe(
                        TaskStateChanged,
                        self._on_task_state_changed,
                    ),
                    event_bus.subscribe(
                        TaskProgressChanged,
                        self._on_task_progress_changed,
                    ),
                )

        self._update_controls()
        self._refresh_capability_state()

    @property
    def compatibility_enabled(self) -> bool:
        return (
            self._media_probe_service is not None
            and self._capability_service is not None
        )

    @property
    def compatibility_profile(
        self,
    ) -> ContainerCompatibility | None:
        if not self.compatibility_enabled:
            return None

        if self._container_combo.currentIndex() < 0:
            return None

        container = self.container

        return get_container_compatibility(
            container.extension,
            container.muxer,
        )

    @property
    def is_converting(self) -> bool:
        return self._active_task_id is not None

    @property
    def is_busy(self) -> bool:
        return (
            self._starting_conversion
            or self.is_converting
        )

    @property
    def conversion_result(self) -> ConversionResult | None:
        return self._conversion_result

    @property
    def input_path(self) -> Path | None:
        return self._input_path

    @property
    def output_path(self) -> Path | None:
        return self._output_path

    @property
    def container(self) -> ContainerOption:
        option = self._container_combo.currentData()

        if not isinstance(option, ContainerOption):
            raise ValidationError(
                "Select an available output container."
            )

        return option

    @property
    def output_is_custom(self) -> bool:
        return self._output_is_custom

    @property
    def media_info(self) -> MediaInfo | None:
        return self._media_info

    @property
    def is_inspecting(self) -> bool:
        return (
            self._probe_starting
            or self._probe_task_id is not None
        )

    @property
    def media_ready(self) -> bool:
        return (
            self._media_probe_service is None
            or self._media_info is not None
        )

    def _build_ui(self) -> None:
        outer_layout = QVBoxLayout(self)
        outer_layout.setContentsMargins(0, 0, 0, 0)
        outer_layout.setSpacing(0)

        self._scroll_area = QScrollArea(self)
        self._scroll_area.setObjectName(
            "convertScrollArea"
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

        heading = QLabel("convert")
        heading.setProperty("textRole", "heading")

        description = QLabel(
            "Convert media between formats and "
            "configure output streams."
        )

        description.setProperty(
            "textRole",
            "secondary",
        )

        description.setWordWrap(True)

        layout.addWidget(heading)
        layout.addWidget(description)
        layout.addWidget(self._build_capability_section())
        layout.addWidget(self._build_input_section())
        layout.addWidget(self._build_output_section())
        layout.addWidget(self._build_video_section())
        layout.addWidget(self._build_audio_section())
        layout.addWidget(self._build_subtitle_section())
        layout.addWidget(self._build_metadata_section())
        layout.addWidget(self._build_execution_section())

        self._message_label = QLabel()

        self._message_label.setProperty(
            "textRole",
            "secondary",
        )

        self._message_label.setTextFormat(
            Qt.TextFormat.PlainText
        )

        self._message_label.setWordWrap(True)

        self._message_label.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse
        )

        self._message_label.hide()

        layout.addWidget(self._message_label)
        layout.addStretch()

        self._scroll_area.setWidget(content)

        outer_layout.addWidget(self._scroll_area)

    def _create_section(
        self,
        title: str,
    ) -> tuple[QWidget, QVBoxLayout]:
        section = QWidget()

        section.setObjectName("conversionSection")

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

    def _build_input_section(self) -> QWidget:
        section, layout = self._create_section("input")

        row = QHBoxLayout()
        row.setSpacing(Spacing.SM)

        self._input_field = QLineEdit()
        self._input_field.setReadOnly(True)

        self._input_field.setPlaceholderText(
            "Select a media file..."
        )

        self._input_field.setAccessibleName(
            "Input media file"
        )

        self._input_browse_button = QPushButton("browse")

        self._input_browse_button.setFixedHeight(
            Dimensions.CONTROL_HEIGHT
        )

        self._input_browse_button.setAccessibleName(
            "Browse for input media"
        )

        row.addWidget(self._input_field, 1)
        row.addWidget(self._input_browse_button)

        layout.addLayout(row)

        hint = QLabel(
            "Drag and drop a media file anywhere on this page."
        )

        hint.setProperty("textRole", "muted")
        hint.setWordWrap(True)

        layout.addWidget(hint)

        self._probe_status = QLabel(
            "Select a file to inspect its media streams."
        )

        self._probe_status.setProperty(
            "textRole", "secondary"
        )

        self._probe_status.setTextFormat(
            Qt.TextFormat.PlainText
        )

        self._probe_status.setWordWrap(True)

        self._probe_status.setVisible(
            self._media_probe_service is not None
        )

        layout.addWidget(self._probe_status)

        self._probe_progress = QProgressBar()
        self._probe_progress.setRange(0, 0)
        self._probe_progress.setTextVisible(False)

        self._probe_progress.setAccessibleName(
            "Input inspection progress"
        )

        self._probe_progress.hide()

        layout.addWidget(self._probe_progress)

        self._retry_probe_button = QPushButton(
            "retry inspection"
        )

        self._retry_probe_button.setFixedHeight(
            Dimensions.CONTROL_HEIGHT
        )

        self._retry_probe_button.clicked.connect(
            self._start_probe
        )

        self._retry_probe_button.hide()

        layout.addWidget(
            self._retry_probe_button,
            alignment=Qt.AlignmentFlag.AlignRight,
        )

        return section

    def _build_output_section(self) -> QWidget:
        section, layout = self._create_section("output")

        container_label = QLabel("container")

        container_label.setProperty(
            "textRole",
            "secondary",
        )

        self._container_combo = QComboBox()

        self._container_combo.setAccessibleName(
            "Output container"
        )

        for option in CONTAINER_OPTIONS:
            self._container_combo.addItem(
                f"{option.name} ({option.extension})",
                option,
            )

        container_label.setBuddy(self._container_combo)

        layout.addWidget(container_label)
        layout.addWidget(self._container_combo)

        destination_label = QLabel("destination")

        destination_label.setProperty(
            "textRole",
            "secondary",
        )

        row = QHBoxLayout()
        row.setSpacing(Spacing.SM)

        self._output_field = QLineEdit()
        self._output_field.setReadOnly(True)

        self._output_field.setPlaceholderText(
            "Select an output destination..."
        )

        self._output_field.setAccessibleName(
            "Output destination"
        )

        destination_label.setBuddy(self._output_field)

        self._output_browse_button = QPushButton("browse")

        self._output_browse_button.setFixedHeight(
            Dimensions.CONTROL_HEIGHT
        )

        self._output_browse_button.setAccessibleName(
            "Browse for output destination"
        )

        row.addWidget(self._output_field, 1)
        row.addWidget(self._output_browse_button)

        layout.addWidget(destination_label)
        layout.addLayout(row)

        self._reset_output_button = QPushButton(
            "use suggested destination"
        )

        self._reset_output_button.setFixedHeight(
            Dimensions.CONTROL_HEIGHT
        )

        reset_row = QHBoxLayout()

        reset_row.addStretch()
        reset_row.addWidget(self._reset_output_button)

        layout.addLayout(reset_row)

        return section

    def _connect_signals(self) -> None:
        self._input_browse_button.clicked.connect(
            self._browse_input
        )

        self._output_browse_button.clicked.connect(
            self._browse_output
        )

        self._container_combo.currentIndexChanged.connect(
            self._on_container_changed
        )

        self._reset_output_button.clicked.connect(
            self.reset_output_path
        )

        self._video_panel.options_changed.connect(
            self._on_configuration_changed
        )

        self._audio_panel.options_changed.connect(
            self._on_configuration_changed
        )

        self._subtitle_panel.options_changed.connect(
            self._on_configuration_changed
        )

        self._preserve_metadata.toggled.connect(
            self._on_configuration_changed
        )

        self._capability_refresh_button.clicked.connect(
            self._refresh_capabilities
        )

        self._convert_button.clicked.connect(
            self.start_conversion
        )

        self._cancel_button.clicked.connect(
            self.cancel_conversion
        )

    def select_file(self, path: Path) -> None:
        """Select and inspect an input media file."""

        if self.is_busy or self._probe_starting:
            return

        validate_local_path(path)

        try:
            path = path.expanduser()

            validate_local_path(path)

            path = path.resolve(strict=True)

        except (OSError, RuntimeError, ValueError) as error:
            raise ValidationError(
                f"Unable to resolve input file: {path}"
            ) from error

        validate_local_path(path)

        if not path.is_file():
            raise ValidationError(
                f"Input is not a regular file: {path}"
            )

        output_path = None

        if (
                self.capabilities_ready
                and self._container_combo.currentIndex() >= 0
        ):
            output_path = suggest_output_path(
                path,
                self.container,
            )

        self._invalidate_probe()

        self._input_path = path
        self._output_path = output_path
        self._output_is_custom = False

        self._reset_source_configuration()

        self._input_field.setText(str(path))
        self._input_field.setToolTip(str(path))

        self._clear_result()
        self._refresh_output_field()
        self._clear_message()

        if self._media_probe_service is not None:
            self._start_probe()

        else:
            self._update_controls()

        self.input_changed.emit(path)
        self.output_changed.emit(output_path)

        self.configuration_changed.emit()

    def set_output_path(self, path: Path) -> None:
        """Set a user-selected output destination."""

        if self.is_busy:
            return

        if self._input_path is None:
            raise ValidationError(
                "Select an input file first."
            )

        validate_local_path(path)

        try:
            path = path.expanduser()

            validate_local_path(path)

            if not path.name:
                raise ValidationError(
                    "An output filename is required."
                )

            parent = path.parent.resolve(strict=True)

        except (OSError, RuntimeError, ValueError) as error:
            raise ValidationError(
                f"Unable to resolve output path: {path}"
            ) from error

        validate_local_path(parent)

        if not parent.is_dir():
            raise ValidationError(
                "The output directory does not exist."
            )

        path = parent / path.name

        if path.suffix.lower() != self.container.extension:
            path = path.with_suffix(
                self.container.extension
            )

        validate_local_path(path)

        if path == self._input_path:
            raise ValidationError(
                "The output cannot replace the input file."
            )

        if path.is_symlink():
            raise ValidationError(
                "Output symbolic links are not supported."
            )

        if path.exists():
            if not path.is_file():
                raise ValidationError(
                    "The output must be a regular file."
                )

            if path.samefile(self._input_path):
                raise ValidationError(
                    "The output cannot replace the input file."
                )

        self._apply_output_path(
            path,
            custom=True,
        )

    def reset_output_path(self) -> None:
        """Restore the automatically suggested destination."""

        if self.is_busy:
            return

        if self._input_path is None:
            return

        if not self.capabilities_ready:
            return

        if self._container_combo.currentIndex() < 0:
            return

        path = suggest_output_path(
            self._input_path,
            self.container,
        )

        self._apply_output_path(
            path,
            custom=False,
        )

    def _on_container_changed(
            self,
            index: int,
    ) -> None:
        previous_applying = self._applying_capabilities

        self._applying_capabilities = True

        try:
            if index < 0:
                self._apply_output_path(
                    None,
                    custom=False,
                )

                self.container_changed.emit(None)

            else:
                self._apply_compatibility()

                if self._input_path is not None:
                    if (
                            self._output_is_custom
                            and self._output_path is not None
                    ):
                        try:
                            self.set_output_path(
                                self._output_path
                            )

                        except (
                                ValidationError,
                                OSError,
                        ) as error:
                            self.reset_output_path()

                            self._set_message(
                                str(error),
                                error=True,
                            )

                    else:
                        self.reset_output_path()

                self.container_changed.emit(
                    self.container
                )

        finally:
            self._applying_capabilities = (
                previous_applying
            )

        self._on_configuration_changed()

    def _refresh_output_field(self) -> None:
        value = (
            str(self._output_path)
            if self._output_path is not None
            else ""
        )

        self._output_field.setText(value)
        self._output_field.setToolTip(value)

    def _update_controls(self) -> None:
        busy = self.is_busy

        has_input = self._input_path is not None

        ready = (
                self.capabilities_ready
                and not busy
        )

        streams_ready = (
                ready and self.media_ready
        )

        has_containers = (
                self._container_combo.count() > 0
        )

        has_container = (
                self._container_combo.currentIndex() >= 0
        )

        can_select_input = (
                not busy and not self._probe_starting
        )

        self.setAcceptDrops(can_select_input)

        if not can_select_input:
            self._drop_overlay.deactivate()

        self._input_browse_button.setEnabled(
            can_select_input
        )

        self._container_combo.setEnabled(
            ready and has_containers
        )

        self._output_browse_button.setEnabled(
            ready and has_input and has_container
        )

        self._reset_output_button.setEnabled(
            ready
            and has_input
            and has_container
            and self._output_is_custom
        )

        profile = self.compatibility_profile

        for codec_type, panel, streams in (
                self._stream_categories()
        ):
            source_supported = (
                    self._media_info is None
                    or bool(streams)
            )

            container_supported = (
                    not self.compatibility_enabled
                    or (
                            profile is not None
                            and supports_stream(
                        profile,
                        codec_type,
                    )
                    )
            )

            panel.setEnabled(
                streams_ready
                and source_supported
                and container_supported
            )

        self._preserve_metadata.setEnabled(
            not busy
        )

        self._retry_probe_button.setEnabled(
            not busy
            and not self.is_inspecting
            and has_input
            and self._probe_error is not None
        )

        self._capability_refresh_button.setEnabled(
            not busy
            and self._capability_service is not None
            and not (
                self._capability_service
                .availability.is_checking
            )
        )

        error = self._configuration_error()

        self._configuration_status.setText(
            error or ""
        )

        self._configuration_status.setVisible(
            error is not None
        )

        self._convert_button.setEnabled(
            self._can_start_conversion(error)
        )

        task = (
            self._task_manager.get(
                self._active_task_id
            )
            if (
                    self._task_manager is not None
                    and self._active_task_id is not None
            )
            else None
        )

        self._cancel_button.setEnabled(
            task is not None
            and task.status == TaskStatus.RUNNING
        )

        self._update_progress()
        self._refresh_result_actions()

    def _browse_input(self) -> None:
        if self.is_busy:
            return

        directory = (
            str(self._input_path.parent)
            if self._input_path is not None
            else ""
        )

        filename, _ = QFileDialog.getOpenFileName(
            self,
            "select input media",
            directory,
            "All files (*)",
        )

        if not filename:
            return

        try:
            self.select_file(Path(filename))

        except (ValidationError, OSError) as error:
            self._set_message(
                str(error),
                error=True,
            )

    def _browse_output(self) -> None:
        if (
                self.is_busy
                or self._input_path is None
                or not self.capabilities_ready
                or self._container_combo.currentIndex() < 0
        ):
            return

        suggested = (
            str(self._output_path)
            if self._output_path is not None
            else ""
        )

        option = self.container

        filename, _ = QFileDialog.getSaveFileName(
            self,
            "select output destination",
            suggested,
            f"{option.name} (*{option.extension})",
            options=(
                QFileDialog.Option.DontConfirmOverwrite
            ),
        )

        if not filename:
            return

        try:
            self.set_output_path(Path(filename))

        except (ValidationError, OSError) as error:
            self._set_message(
                str(error),
                error=True,
            )

    def _set_message(
            self,
            message: str,
            *,
            error: bool = False,
    ) -> None:
        self._message_label.setText(message)

        self._message_label.setProperty(
            "error",
            error,
        )

        style = self._message_label.style()

        style.unpolish(self._message_label)
        style.polish(self._message_label)

        self._message_label.update()
        self._message_label.show()

    def _clear_message(self) -> None:
        self._message_label.clear()

        self._message_label.setProperty(
            "error",
            False,
        )

        self._message_label.hide()

    @staticmethod
    def _get_dropped_file(
        event: QDragEnterEvent | QDragMoveEvent | QDropEvent,
    ) -> Path | None:
        mime_data = event.mimeData()

        if not mime_data.hasUrls():
            return None

        urls = mime_data.urls()

        if len(urls) != 1:
            return None

        url = urls[0]

        if not url.isLocalFile():
            return None

        path = Path(url.toLocalFile())

        try:
            validate_local_path(path)

            if not path.is_file():
                return None

        except (ValidationError, OSError):
            return None

        return path

    def dragEnterEvent(
            self,
            event: QDragEnterEvent,
    ) -> None:
        if (
                self.is_busy
                or self._get_dropped_file(event) is None
        ):
            self._drop_overlay.deactivate()
            event.ignore()
            return

        self._drop_overlay.activate()

        event.acceptProposedAction()

    def dragMoveEvent(
            self,
            event: QDragMoveEvent,
    ) -> None:
        if (
                self.is_busy
                or self._get_dropped_file(event) is None
        ):
            self._drop_overlay.deactivate()
            event.ignore()
            return

        event.acceptProposedAction()

    def dragLeaveEvent(
            self,
            event: QDragLeaveEvent,
    ) -> None:
        self._drop_overlay.deactivate()

        event.accept()

    def dropEvent(
            self,
            event: QDropEvent,
    ) -> None:
        self._drop_overlay.deactivate()

        if self.is_busy:
            event.ignore()
            return

        path = self._get_dropped_file(event)

        if path is None:
            event.ignore()
            return

        try:
            self.select_file(path)

        except (ValidationError, OSError) as error:
            self._set_message(
                str(error),
                error=True,
            )

            event.ignore()
            return

        event.acceptProposedAction()

    def _build_video_section(self) -> QWidget:
        section, layout = self._create_section("video")

        self._video_source_label = (
            self._create_source_label()
        )

        self._video_panel = VideoOptionsPanel(section)

        layout.addWidget(self._video_source_label)
        layout.addWidget(self._video_panel)

        return section

    def _build_audio_section(self) -> QWidget:
        section, layout = self._create_section("audio")

        self._audio_source_label = (
            self._create_source_label()
        )

        self._audio_panel = AudioOptionsPanel(section)

        layout.addWidget(self._audio_source_label)
        layout.addWidget(self._audio_panel)

        return section

    def _build_subtitle_section(self) -> QWidget:
        section, layout = self._create_section(
            "subtitles"
        )

        self._subtitle_source_label = (
            self._create_source_label()
        )

        self._subtitle_panel = SubtitleOptionsPanel(
            section
        )

        layout.addWidget(self._subtitle_source_label)
        layout.addWidget(self._subtitle_panel)

        return section

    def _build_metadata_section(self) -> QWidget:
        section, layout = self._create_section(
            "metadata"
        )

        self._preserve_metadata = QCheckBox(
            "preserve source metadata"
        )

        self._preserve_metadata.setChecked(True)

        layout.addWidget(self._preserve_metadata)

        description = QLabel(
            "Retain source metadata where supported "
            "by the output format."
        )

        description.setProperty(
            "textRole",
            "muted",
        )

        description.setWordWrap(True)

        layout.addWidget(description)

        return section

    def _on_configuration_changed(
            self,
            *_args,
    ) -> None:
        if self._applying_capabilities:
            return

        if not self.is_busy:
            self._invalidate_changed_result()

        self._update_controls()

        self.configuration_changed.emit()

    def build_request(
            self,
            *,
            overwrite: bool = False,
    ) -> ConversionRequest:
        """Construct and validate the configured request."""

        if not self.capabilities_ready:
            raise ValidationError(
                "FFmpeg capabilities are unavailable."
            )

        if self._input_path is None:
            raise ValidationError(
                "Select an input file first."
            )

        if not self.media_ready:
            raise ValidationError(
                "Input media inspection must complete first."
            )

        container = self.container

        if self._output_path is None:
            raise ValidationError(
                "Select an output destination first."
            )

        if self.compatibility_enabled:
            for codec_type, panel, _ in (
                    self._stream_categories()
            ):
                if panel.mode != StreamMode.ENCODE:
                    continue

                if panel.encoder is None:
                    raise ValidationError(
                        f"No compatible {codec_type.value} "
                        "encoder is selected."
                    )

                if (
                        panel.encoder
                        not in panel.available_encoders
                ):
                    raise ValidationError(
                        f"Encoder '{panel.encoder}' "
                        "is unavailable."
                    )

        request = ConversionRequest(
            input_path=self._input_path,
            output_path=self._output_path,
            container=container.muxer,
            video=self._video_panel.options(),
            audio=self._audio_panel.options(),
            subtitles=self._subtitle_panel.options(),
            preserve_metadata=(
                self._preserve_metadata.isChecked()
            ),
            overwrite=overwrite,
        )

        validate_conversion_request(request)

        if self._media_info is not None:
            validate_conversion_media(
                request,
                self._media_info,
            )

        if self.compatibility_enabled:
            validate_conversion_compatibility(
                request,
                self._media_info,
            )

        return request

    def _build_capability_section(self) -> QWidget:
        section, layout = self._create_section(
            "conversion capabilities"
        )

        row = QHBoxLayout()
        row.setSpacing(Spacing.SM)

        self._capability_status = QLabel()

        self._capability_status.setProperty(
            "textRole",
            "secondary",
        )

        self._capability_status.setTextFormat(
            Qt.TextFormat.PlainText
        )

        self._capability_status.setWordWrap(True)

        self._capability_refresh_button = QPushButton(
            "refresh"
        )

        self._capability_refresh_button.setFixedHeight(
            Dimensions.CONTROL_HEIGHT
        )

        row.addWidget(self._capability_status, 1)
        row.addWidget(self._capability_refresh_button)

        layout.addLayout(row)

        section.setVisible(
            self._capability_service is not None
        )

        return section

    @property
    def capabilities_ready(self) -> bool:
        if self._capability_service is None:
            return True

        return (
            self._capability_service
            .availability.is_available
        )

    def _refresh_capabilities(self) -> None:
        if self.is_busy:
            return

        if self._capability_service is not None:
            self._capability_service.refresh()

    def _on_capabilities_changed(
            self,
            event: FFmpegCapabilitiesChanged,
    ) -> None:
        if self.is_busy:
            self._capabilities_pending = True
            return

        self._refresh_capability_state()

    def _refresh_capability_state(self) -> None:
        if self._capability_service is None:
            return

        if self.is_busy:
            self._capabilities_pending = True
            return

        previous = self._configuration_snapshot()

        availability = (
            self._capability_service.availability
        )

        status = availability.status

        if status == ToolAvailabilityStatus.UNCHECKED:
            message = (
                "FFmpeg capabilities have not been checked."
            )

        elif status == ToolAvailabilityStatus.CHECKING:
            message = (
                "Discovering installed FFmpeg capabilities..."
            )

        elif status == ToolAvailabilityStatus.UNAVAILABLE:
            message = (
                "FFmpeg is unavailable. Install or configure "
                "FFmpeg, then refresh."
            )

        elif status == ToolAvailabilityStatus.ERROR:
            message = (
                    availability.error
                    or "Unable to discover FFmpeg capabilities."
            )

        elif availability.capabilities is not None:
            capabilities = availability.capabilities

            container_count = len(
                get_available_containers(capabilities)
            )

            encoder_count = len(
                capabilities.encoders
            )

            message = (
                f"{container_count} supported containers, "
                f"{encoder_count} installed encoders."
            )

            self._apply_capabilities(capabilities)

        else:
            message = (
                "FFmpeg capabilities are unavailable."
            )

        self._capability_status.setText(message)

        current = self._configuration_snapshot()

        if (
                current != previous
                and self._conversion_result is not None
        ):
            self._clear_result()
            self._clear_message()

        self._update_controls()

        self.configuration_changed.emit()

    def _apply_capabilities(
            self,
            capabilities: FFmpegCapabilities,
    ) -> None:
        self._applying_capabilities = True

        try:
            self._available_encoders = {
                codec_type: get_available_encoders(
                    capabilities,
                    codec_type,
                )
                for codec_type in (
                    CodecType.VIDEO,
                    CodecType.AUDIO,
                    CodecType.SUBTITLE,
                )
            }

            if not self.compatibility_enabled:
                for codec_type, panel, _ in (
                        self._stream_categories()
                ):
                    panel.set_encoders(
                        self._available_encoders[
                            codec_type
                        ]
                    )

            self._replace_containers(
                get_available_containers(
                    capabilities
                )
            )

            self._apply_compatibility()

            if (
                    self._input_path is not None
                    and self._output_path is None
                    and self._container_combo.currentIndex() >= 0
            ):
                self.reset_output_path()

        finally:
            self._applying_capabilities = False

    def _replace_containers(
            self,
            options: tuple[ContainerOption, ...],
    ) -> None:
        existing = tuple(
            self._container_combo.itemData(index)
            for index in range(
                self._container_combo.count()
            )
        )

        if options == existing:
            return

        previous = self._container_combo.currentData()

        with QSignalBlocker(self._container_combo):
            self._container_combo.clear()

            for option in options:
                self._container_combo.addItem(
                    f"{option.name} ({option.extension})",
                    option,
                )

            index = self._container_combo.findData(
                previous
            )

            if index >= 0:
                self._container_combo.setCurrentIndex(index)

            elif previous is not None:
                self._container_combo.setCurrentIndex(-1)

        current = self._container_combo.currentData()

        if current != previous:
            self._on_container_changed(
                self._container_combo.currentIndex()
            )

    def dispose(self) -> None:
        """Release subscriptions and pending inspection state."""

        if self._disposed:
            return

        self._disposed = True

        if self._capability_subscription is not None:
            self._capability_subscription.cancel()
            self._capability_subscription = None

        for subscription in self._task_subscriptions:
            subscription.cancel()

        self._task_subscriptions = ()

        self._capabilities_pending = False

        self._invalidate_probe()

    def _build_execution_section(self) -> QWidget:
        section, layout = self._create_section(
            "conversion"
        )

        self._configuration_status = QLabel()

        self._configuration_status.setProperty(
            "textRole", "secondary"
        )

        self._configuration_status.setTextFormat(
            Qt.TextFormat.PlainText
        )

        self._configuration_status.setWordWrap(True)

        self._configuration_status.setAccessibleName(
            "Conversion configuration status"
        )

        self._configuration_status.hide()

        layout.addWidget(self._configuration_status)

        self._convert_button = QPushButton("convert")
        self._cancel_button = QPushButton("cancel")

        for button in (
            self._convert_button,
            self._cancel_button,
        ):
            button.setFixedHeight(
                Dimensions.CONTROL_HEIGHT
            )

        self._convert_button.setAccessibleName(
            "Start conversion"
        )

        self._cancel_button.setAccessibleName(
            "Cancel conversion"
        )

        actions = QHBoxLayout()
        actions.setSpacing(Spacing.SM)

        actions.addStretch()
        actions.addWidget(self._convert_button)
        actions.addWidget(self._cancel_button)

        layout.addLayout(actions)

        self._progress_bar = QProgressBar()

        self._progress_bar.setRange(0, 0)
        self._progress_bar.setTextVisible(False)

        self._progress_bar.setAccessibleName(
            "Conversion progress"
        )

        self._progress_bar.hide()

        layout.addWidget(self._progress_bar)

        self._result_label = QLabel()

        self._result_label.setProperty(
            "textRole", "secondary"
        )

        self._result_label.setTextFormat(
            Qt.TextFormat.PlainText
        )

        self._result_label.setWordWrap(True)

        self._result_label.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse
        )

        self._result_label.hide()

        layout.addWidget(self._result_label)

        self._result_actions = QWidget()

        result_layout = QHBoxLayout(
            self._result_actions
        )

        result_layout.setContentsMargins(0, 0, 0, 0)
        result_layout.setSpacing(Spacing.SM)

        self._open_output_button = QPushButton(
            "open file"
        )

        self._reveal_output_button = QPushButton(
            "show in explorer"
        )

        self._copy_output_button = QPushButton(
            "copy path"
        )

        for button, accessible_name, callback in (
            (
                self._open_output_button,
                "Open converted file",
                self._open_output,
            ),
            (
                self._reveal_output_button,
                "Show converted file in Explorer",
                self._reveal_output,
            ),
            (
                self._copy_output_button,
                "Copy converted file path",
                self._copy_output_path,
            ),
        ):
            button.setFixedHeight(
                Dimensions.CONTROL_HEIGHT
            )

            button.setAccessibleName(
                accessible_name
            )

            button.clicked.connect(callback)
            button.setEnabled(False)

            result_layout.addWidget(button)

        result_layout.addStretch()

        self._result_actions.hide()

        layout.addWidget(self._result_actions)

        section.setVisible(
            self._conversion_service is not None
        )

        return section

    def _can_start_conversion(
            self,
            configuration_error: str | None,
    ) -> bool:
        return (
                self._conversion_service is not None
                and self._task_manager is not None
                and not self.is_busy
                and self._input_path is not None
                and self.capabilities_ready
                and self.media_ready
                and configuration_error is None
        )

    def _confirm_overwrite(self, path: Path) -> bool:
        dialog = QMessageBox(self)

        dialog.setIcon(
            QMessageBox.Icon.Warning
        )

        dialog.setWindowTitle(
            "replace existing file"
        )

        dialog.setTextFormat(
            Qt.TextFormat.PlainText
        )

        dialog.setText(
            "The output file already exists."
        )

        dialog.setInformativeText(
            f"{path}\n\n"
            "Replace this file with the converted output?"
        )

        dialog.setStandardButtons(
            QMessageBox.StandardButton.Yes
            | QMessageBox.StandardButton.No
        )

        dialog.setDefaultButton(
            QMessageBox.StandardButton.No
        )

        dialog.setEscapeButton(
            QMessageBox.StandardButton.No
        )

        return (
            dialog.exec()
            == QMessageBox.StandardButton.Yes
        )

    def start_conversion(self) -> None:
        """Validate and submit the configured conversion."""

        if self.is_busy:
            return

        if (
            self._conversion_service is None
            or self._task_manager is None
        ):
            return

        self._starting_conversion = True

        self._update_controls()

        try:
            request = self.build_request()

            destination = request.output_path

            if destination.is_symlink():
                raise ValidationError(
                    "Output symbolic links are not supported."
                )

            if destination.exists():
                if not destination.is_file():
                    raise ValidationError(
                        "The output must be a regular file."
                    )

                if destination.samefile(
                    request.input_path
                ):
                    raise ValidationError(
                        "The output cannot replace the input file."
                    )

                if not self._confirm_overwrite(destination):
                    return

                request = replace(
                    request,
                    overwrite=True,
                )

            if not self.capabilities_ready:
                raise ValidationError(
                    "FFmpeg capabilities are unavailable."
                )

            self._clear_result()
            self._clear_message()

            task = self._conversion_service.submit(
                request
            )

            self._active_task_id = task.id

            self._set_message(
                "converting media..."
            )

            self._update_progress()

        except Exception as error:
            self._set_message(
                f"could not start conversion: {error}",
                error=True,
            )

        finally:
            self._starting_conversion = False

            if (
                not self.is_converting
                and self._capabilities_pending
            ):
                self._capabilities_pending = False
                self._refresh_capability_state()

            self._update_controls()

    def cancel_conversion(self) -> None:
        """Request cancellation of the active conversion."""

        if (
            self._active_task_id is None
            or self._task_manager is None
        ):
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

    def _update_progress(self) -> None:
        task = (
            self._task_manager.get(
                self._active_task_id
            )
            if (
                self._task_manager is not None
                and self._active_task_id is not None
            )
            else None
        )

        if task is None:
            self._progress_bar.hide()
            return

        if task.progress is None:
            self._progress_bar.setRange(0, 0)
            self._progress_bar.setTextVisible(False)

        else:
            self._progress_bar.setRange(0, 1_000)

            self._progress_bar.setValue(
                round(task.progress * 10)
            )

            self._progress_bar.setFormat(
                f"{task.progress:.1f}%"
            )

            self._progress_bar.setTextVisible(True)

        self._progress_bar.show()

    def _on_task_progress_changed(
        self,
        event: TaskProgressChanged,
    ) -> None:
        if event.task_id != self._active_task_id:
            return

        self._update_progress()

    def _on_task_state_changed(
        self,
        event: TaskStateChanged,
    ) -> None:
        if event.task_id != self._active_task_id:
            return

        if self._task_manager is None:
            return

        task = self._task_manager.get(
            event.task_id
        )

        if task is None:
            return

        if task.status == TaskStatus.CANCELLING:
            self._set_message(
                "cancelling conversion..."
            )

        self._update_controls()

    def _on_task_finished(
            self,
            event: TaskFinished,
    ) -> None:
        if event.task_id == self._probe_task_id:
            self._finish_probe(event)
            return

        if event.task_id != self._active_task_id:
            return

        if self._task_manager is None:
            return

        task = self._task_manager.get(
            event.task_id
        )

        self._active_task_id = None

        self._clear_result()

        if task is None:
            self._set_message(
                "conversion result is unavailable",
                error=True,
            )

        elif task.status == TaskStatus.COMPLETED:
            if isinstance(
                    task.result,
                    ConversionResult,
            ):
                self._show_result(task.result)

                self._set_message(
                    "conversion complete"
                )

            else:
                self._set_message(
                    "conversion returned an invalid result",
                    error=True,
                )

        elif task.status == TaskStatus.CANCELLED:
            self._set_message(
                "conversion cancelled"
            )

        elif task.status == TaskStatus.FAILED:
            self._set_message(
                task.error or "conversion failed",
                error=True,
            )

        else:
            self._set_message(
                "unexpected conversion state",
                error=True,
            )

        if self._capabilities_pending:
            self._capabilities_pending = False
            self._refresh_capability_state()

        else:
            self._update_controls()

    def _show_result(
            self,
            result: ConversionResult,
    ) -> None:
        self._conversion_result = result

        self._result_configuration = (
            self._configuration_snapshot()
        )

        self._result_label.setText(
            format_conversion_result(result)
        )

        self._result_label.show()

        self._refresh_result_actions()

    def _clear_result(self) -> None:
        self._conversion_result = None
        self._result_configuration = None

        self._result_label.clear()
        self._result_label.hide()

        self._refresh_result_actions()

    def _create_source_label(self) -> QLabel:
        label = QLabel("Source not inspected.")

        label.setProperty(
            "textRole", "secondary"
        )

        label.setTextFormat(
            Qt.TextFormat.PlainText
        )

        label.setWordWrap(True)

        label.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse
        )

        label.setVisible(
            self._media_probe_service is not None
        )

        return label

    def _invalidate_probe(self) -> None:
        task_id = self._probe_task_id

        self._probe_task_id = None
        self._media_info = None
        self._probe_error = None

        if (
            task_id is not None
            and self._task_manager is not None
        ):
            task = self._task_manager.get(task_id)

            if (
                task is not None
                and task.status == TaskStatus.RUNNING
            ):
                self._task_manager.request_cancellation(
                    task_id
                )

        self._refresh_source_summary()

    def _start_probe(self) -> None:
        if (
            self.is_busy
            or self.is_inspecting
            or self._input_path is None
            or self._media_probe_service is None
        ):
            return

        self._media_info = None
        self._probe_error = None
        self._probe_starting = True

        self._refresh_source_summary()
        self._update_controls()

        try:
            task = self._media_probe_service.submit(
                self._input_path
            )

            self._probe_task_id = task.id

        except Exception as error:
            self._probe_error = (
                str(error)
                or type(error).__name__
            )

        finally:
            self._probe_starting = False

            self._refresh_source_summary()
            self._update_controls()

    def _finish_probe(self, event: TaskFinished) -> None:
        if (
            event.task_id != self._probe_task_id
            or self._task_manager is None
        ):
            return

        task = self._task_manager.get(event.task_id)

        self._probe_task_id = None
        self._media_info = None
        self._probe_error = None

        if task is None:
            self._probe_error = (
                "Inspection result is unavailable."
            )

        elif task.status == TaskStatus.COMPLETED:
            if isinstance(task.result, MediaInfo):
                self._media_info = task.result
                self._apply_source_defaults()

            else:
                self._probe_error = (
                    "Inspection returned an invalid result."
                )

        elif task.status == TaskStatus.CANCELLED:
            self._probe_error = "Inspection cancelled."

        elif task.status == TaskStatus.FAILED:
            self._probe_error = (
                task.error or "Inspection failed."
            )

        else:
            self._probe_error = (
                "Unexpected inspection state."
            )

        self._refresh_source_summary()
        self._on_configuration_changed()

    def _apply_source_defaults(self) -> None:
        if self._media_info is None:
            return

        self._forced_discards.clear()

        categories = (
            (
                self._video_panel,
                self._media_info.video_streams,
            ),
            (
                self._audio_panel,
                self._media_info.audio_streams,
            ),
            (
                self._subtitle_panel,
                self._media_info.subtitle_streams,
            ),
        )

        for panel, streams in categories:
            with QSignalBlocker(panel):
                panel.set_mode(
                    StreamMode.COPY
                    if streams
                    else StreamMode.DISCARD
                )

        self._apply_compatibility(
            reset_modes=True,
        )

    def _refresh_source_summary(self) -> None:
        if self._media_probe_service is None:
            return

        media = self._media_info

        categories = (
            (
                self._video_source_label,
                media.video_streams if media else (),
            ),
            (
                self._audio_source_label,
                media.audio_streams if media else (),
            ),
            (
                self._subtitle_source_label,
                media.subtitle_streams if media else (),
            ),
        )

        for label, streams in categories:
            label.setText(
                format_source_streams(streams)
                if media is not None
                else "Source not inspected."
            )

        if self.is_inspecting:
            message = "Inspecting input media..."

        elif self._probe_error is not None:
            message = self._probe_error

        elif media is not None:
            message = format_source_media(media)

        else:
            message = (
                "Select a file to inspect its media streams."
            )

        self._probe_status.setText(message)

        self._probe_progress.setVisible(
            self.is_inspecting
        )

        self._retry_probe_button.setVisible(
            self._probe_error is not None
        )

    def _stream_categories(self):
        media = self._media_info

        return (
            (
                CodecType.VIDEO,
                self._video_panel,
                media.video_streams if media else (),
            ),
            (
                CodecType.AUDIO,
                self._audio_panel,
                media.audio_streams if media else (),
            ),
            (
                CodecType.SUBTITLE,
                self._subtitle_panel,
                media.subtitle_streams if media else (),
            ),
        )

    def _apply_compatibility(
            self,
            *,
            reset_modes: bool = False,
    ) -> None:
        profile = self.compatibility_profile

        if profile is None:
            return

        if not self.capabilities_ready:
            return

        previous_applying = self._applying_capabilities

        self._applying_capabilities = True

        try:
            if reset_modes:
                self._forced_discards.clear()

            for codec_type, panel, streams in (
                    self._stream_categories()
            ):
                available = self._available_encoders.get(
                    codec_type,
                    (),
                )

                compatible = filter_compatible_encoders(
                    profile,
                    codec_type,
                    available,
                )

                previous_mode = panel.mode
                previous_encoder = panel.selected_encoder

                with QSignalBlocker(panel):
                    panel.set_encoders(compatible)

                    if self._media_info is None:
                        continue

                    if not streams:
                        self._forced_discards.pop(
                            codec_type,
                            None,
                        )

                        panel.set_mode(StreamMode.DISCARD)

                        continue

                    codecs = tuple(
                        stream.codec_name
                        for stream in streams
                    )

                    if not supports_stream(
                            profile,
                            codec_type,
                    ):
                        if previous_mode != StreamMode.DISCARD:
                            self._forced_discards.setdefault(
                                codec_type,
                                (
                                    previous_mode,
                                    previous_encoder,
                                ),
                            )

                        panel.set_mode(StreamMode.DISCARD)

                        continue

                    restored = self._forced_discards.pop(
                        codec_type,
                        None,
                    )

                    if restored is not None:
                        (
                            previous_mode,
                            previous_encoder,
                        ) = restored

                    if not reset_modes:
                        if previous_mode == StreamMode.DISCARD:
                            panel.set_mode(StreamMode.DISCARD)

                            continue

                        if (
                                previous_mode == StreamMode.COPY
                                and can_copy_streams(
                            profile,
                            codec_type,
                            codecs,
                        )
                        ):
                            panel.set_mode(StreamMode.COPY)

                            continue

                        if previous_mode == StreamMode.ENCODE:
                            panel.set_mode(StreamMode.ENCODE)

                            if previous_encoder in compatible:
                                panel.set_encoder(
                                    previous_encoder
                                )

                            elif compatible:
                                panel.set_encoder(
                                    compatible[0]
                                )

                            else:
                                panel.clear_encoder()

                            continue

                    recommendation = (
                        recommend_stream_configuration(
                            profile,
                            codec_type,
                            codecs,
                            available,
                        )
                    )

                    panel.set_mode(
                        recommendation.mode
                    )

                    if recommendation.mode == StreamMode.ENCODE:
                        if recommendation.encoder is None:
                            panel.clear_encoder()

                        else:
                            panel.set_encoder(
                                recommendation.encoder
                            )

        finally:
            self._applying_capabilities = (
                previous_applying
            )

    def _configuration_error(self) -> str | None:
        if self.is_busy:
            return None

        if self._input_path is None:
            return None

        if not self.capabilities_ready:
            return None

        if not self.media_ready:
            return None

        try:
            self.build_request()

        except ValidationError as error:
            return str(error)

        return None

    def _refresh_result_actions(self) -> None:
        result = self._conversion_result

        has_result = result is not None

        available = False

        if has_result and not self.is_busy:
            try:
                path = result.output_path

                available = (
                    path.is_file()
                    and not path.is_symlink()
                )

            except OSError:
                available = False

        self._open_output_button.setEnabled(
            available
        )

        self._reveal_output_button.setEnabled(
            available
        )

        self._copy_output_button.setEnabled(
            has_result and not self.is_busy
        )

        self._result_actions.setVisible(
            has_result
        )

    def _get_result_output(
        self,
    ) -> Path | None:
        if self.is_busy:
            return None

        result = self._conversion_result

        if result is None:
            return None

        path = result.output_path

        try:
            validate_local_path(path)

            if (
                not path.is_file()
                or path.is_symlink()
            ):
                raise ValidationError(
                    "The converted output file "
                    "is no longer available."
                )

        except (ValidationError, OSError) as error:
            self._refresh_result_actions()

            self._set_message(
                str(error),
                error=True,
            )

            return None

        return path

    def _open_output(self) -> None:
        path = self._get_result_output()

        if path is None:
            return

        try:
            opened = QDesktopServices.openUrl(
                QUrl.fromLocalFile(str(path))
            )

            if not opened:
                raise OSError(
                    "Unable to open the converted file."
                )

        except OSError as error:
            self._set_message(
                str(error),
                error=True,
            )

            return

        self._set_message(
            "output file open requested"
        )

    def _reveal_output(self) -> None:
        path = self._get_result_output()

        if path is None:
            return

        try:
            started, _ = QProcess.startDetached(
                "explorer.exe",
                [
                    "/select,",
                    str(path),
                ],
            )

            if not started:
                raise OSError(
                    "Unable to launch File Explorer."
                )

        except OSError as error:
            self._set_message(
                str(error),
                error=True,
            )

            return

        self._set_message(
            "output location open requested"
        )

    def _copy_output_path(self) -> None:
        if self.is_busy:
            return

        result = self._conversion_result

        if result is None:
            return

        QApplication.clipboard().setText(
            str(result.output_path)
        )

        self._set_message(
            "output path copied"
        )

    def _configuration_snapshot(self) -> tuple:
        """Capture the effective conversion configuration."""

        return (
            self._input_path,
            self._output_path,
            self._container_combo.currentData(),
            self._video_panel.options(),
            self._audio_panel.options(),
            self._subtitle_panel.options(),
            self._preserve_metadata.isChecked(),
        )

    def _reset_source_configuration(self) -> None:
        """Reset stream configuration for a new input."""

        self._forced_discards.clear()

        for _, panel, _ in self._stream_categories():
            with QSignalBlocker(panel):
                panel.set_mode(StreamMode.COPY)
                panel.reset_parameters()

                if panel.available_encoders:
                    panel.set_encoder(
                        panel.available_encoders[0]
                    )

                else:
                    panel.clear_encoder()

    def _invalidate_changed_result(self) -> None:
        """Clear results that no longer match configuration."""

        if self._conversion_result is None:
            return

        if (
            self._configuration_snapshot()
            == self._result_configuration
        ):
            return

        self._clear_result()
        self._clear_message()


    def _apply_output_path(
        self,
        path: Path | None,
        *,
        custom: bool,
    ) -> None:
        previous_path = self._output_path
        previous_custom = self._output_is_custom

        if (
            path == previous_path
            and custom == previous_custom
        ):
            return

        self._output_path = path
        self._output_is_custom = custom

        self._refresh_output_field()

        if path != previous_path:
            self._clear_result()
            self._clear_message()

            self.output_changed.emit(path)

        self._on_configuration_changed()