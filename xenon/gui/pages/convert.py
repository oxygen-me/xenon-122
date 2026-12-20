"""Media conversion workspace."""

from pathlib import Path
from dataclasses import replace

from PySide6.QtCore import Qt, Signal, QSignalBlocker
from PySide6.QtGui import (
    QDragEnterEvent,
    QDragLeaveEvent,
    QDragMoveEvent,
    QDropEvent,
)
from PySide6.QtWidgets import (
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
)
from xenon.core.conversion_validation import (
    validate_conversion_request,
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
    ) -> None:
        super().__init__(parent)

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

        self._input_path: Path | None = None
        self._output_path: Path | None = None
        self._output_is_custom = False

        self._active_task_id: str | None = None
        self._conversion_result: ConversionResult | None = None

        self._starting_conversion = False
        self._applying_capabilities = False
        self._capabilities_pending = False

        self.setAcceptDrops(True)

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

        self.input_changed.connect(
            self._on_configuration_changed
        )

        self.output_changed.connect(
            self._on_configuration_changed
        )

        self.container_changed.connect(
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
        """Select an input and generate its suggested output."""

        if self.is_busy:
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

        self._input_path = path
        self._output_path = output_path
        self._output_is_custom = False

        self._input_field.setText(str(path))
        self._input_field.setToolTip(str(path))

        self._clear_result()
        self._refresh_output_field()
        self._clear_message()
        self._update_controls()

        self.input_changed.emit(path)
        self.output_changed.emit(output_path)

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

        self._output_path = path
        self._output_is_custom = True

        self._clear_result()
        self._refresh_output_field()
        self._clear_message()
        self._update_controls()

        self.output_changed.emit(path)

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

        self._output_path = suggest_output_path(
            self._input_path,
            self.container,
        )

        self._output_is_custom = False

        self._clear_result()
        self._refresh_output_field()
        self._clear_message()
        self._update_controls()

        self.output_changed.emit(self._output_path)

    def _on_container_changed(self, index: int) -> None:
        if index < 0:
            self._output_path = None
            self._output_is_custom = False

            self._refresh_output_field()
            self._update_controls()

            self.output_changed.emit(None)
            self.container_changed.emit(None)

            return

        if self._input_path is not None:
            if (
                    self._output_is_custom
                    and self._output_path is not None
            ):
                try:
                    self.set_output_path(
                        self._output_path
                    )

                except (ValidationError, OSError) as error:
                    self.reset_output_path()
                    self._set_message(str(error))

            else:
                self.reset_output_path()

        self._update_controls()
        self.container_changed.emit(self.container)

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

        has_containers = (
                self._container_combo.count() > 0
        )

        has_container = (
                self._container_combo.currentIndex() >= 0
        )

        self.setAcceptDrops(not busy)

        if busy:
            self._drop_overlay.deactivate()

        self._input_browse_button.setEnabled(
            not busy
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

        self._video_panel.setEnabled(ready)
        self._audio_panel.setEnabled(ready)
        self._subtitle_panel.setEnabled(ready)

        self._preserve_metadata.setEnabled(
            not busy
        )

        self._capability_refresh_button.setEnabled(
            not busy
            and self._capability_service is not None
            and not (
                self._capability_service
                .availability.is_checking
            )
        )

        self._convert_button.setEnabled(
            self._can_start_conversion()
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

        self._video_panel = VideoOptionsPanel(section)

        layout.addWidget(self._video_panel)

        return section

    def _build_audio_section(self) -> QWidget:
        section, layout = self._create_section("audio")

        self._audio_panel = AudioOptionsPanel(section)

        layout.addWidget(self._audio_panel)

        return section

    def _build_subtitle_section(self) -> QWidget:
        section, layout = self._create_section(
            "subtitles"
        )

        self._subtitle_panel = SubtitleOptionsPanel(
            section
        )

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
            if self._conversion_result is not None:
                self._clear_result()
                self._clear_message()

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

        container = self.container

        if self._output_path is None:
            raise ValidationError(
                "Select an output destination first."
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

        self._update_controls()

        self.configuration_changed.emit()

    def _apply_capabilities(
        self,
        capabilities: FFmpegCapabilities,
    ) -> None:
        self._applying_capabilities = True

        try:
            self._video_panel.set_encoders(
                get_available_encoders(
                    capabilities,
                    CodecType.VIDEO,
                )
            )

            self._audio_panel.set_encoders(
                get_available_encoders(
                    capabilities,
                    CodecType.AUDIO,
                )
            )

            self._subtitle_panel.set_encoders(
                get_available_encoders(
                    capabilities,
                    CodecType.SUBTITLE,
                )
            )

            self._replace_containers(
                get_available_containers(capabilities)
            )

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
                self._container_combo.setCurrentIndex(
                    index
                )

            elif previous is not None:
                self._container_combo.setCurrentIndex(-1)

        current = self._container_combo.currentData()

        if current != previous:
            if current is None:
                self._output_path = None
                self._output_is_custom = False

                self._refresh_output_field()
                self.output_changed.emit(None)
                self.container_changed.emit(None)

            else:
                self._on_container_changed(
                    self._container_combo.currentIndex()
                )

    def dispose(self) -> None:
        """Release application event subscriptions."""

        if self._capability_subscription is not None:
            self._capability_subscription.cancel()
            self._capability_subscription = None

        for subscription in self._task_subscriptions:
            subscription.cancel()

        self._task_subscriptions = ()

    def _build_execution_section(self) -> QWidget:
        section, layout = self._create_section(
            "conversion"
        )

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
            "textRole",
            "secondary",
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

        section.setVisible(
            self._conversion_service is not None
        )

        return section

    def _can_start_conversion(self) -> bool:
        if (
            self._conversion_service is None
            or self._task_manager is None
            or self.is_busy
        ):
            return False

        try:
            self.build_request()

        except ValidationError:
            return False

        return True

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
        if event.task_id != self._active_task_id:
            return

        if self._task_manager is None:
            return

        task = self._task_manager.get(
            event.task_id
        )

        self._active_task_id = None

        self._clear_result()

        if self._capabilities_pending:
            self._capabilities_pending = False
            self._refresh_capability_state()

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

        self._update_controls()

    def _show_result(
        self,
        result: ConversionResult,
    ) -> None:
        self._conversion_result = result

        self._result_label.setText(
            f"output: {result.output_path}\n"
            f"size: {result.output_size:,} bytes\n"
            f"elapsed: {result.elapsed_time:.2f} seconds"
        )

        self._result_label.show()

    def _clear_result(self) -> None:
        self._conversion_result = None

        self._result_label.clear()
        self._result_label.hide()