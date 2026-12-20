"""FFmpeg installation availability panel."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from xenon.core.event_types import (
    FFmpegAvailabilityChanged,
)
from xenon.core.events import EventBus
from xenon.gui.styles.tokens import Dimensions, Spacing
from xenon.gui.tool_presentation import (
    format_availability_description,
    format_availability_status,
)
from xenon.services.ffmpeg_availability import (
    FFmpegAvailabilityService,
)


class FFmpegStatusPanel(QWidget):
    """Displays the current FFmpeg installation status."""

    def __init__(
        self,
        event_bus: EventBus,
        availability_service: FFmpegAvailabilityService,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)

        self._availability_service = availability_service

        self.setObjectName("ffmpegStatusPanel")

        self.setAttribute(
            Qt.WidgetAttribute.WA_StyledBackground,
            True,
        )

        self._build_ui()

        self._subscription = event_bus.subscribe(
            FFmpegAvailabilityChanged,
            self._on_availability_changed,
        )

        self.refresh()

    def _build_ui(self) -> None:
        heading = QLabel("ffmpeg")

        heading.setProperty(
            "textRole", "subheading"
        )

        self._status_label = QLabel()

        self._status_label.setObjectName(
            "ffmpegAvailabilityStatus"
        )

        self._refresh_button = QPushButton("refresh")

        self._refresh_button.setFixedHeight(
            Dimensions.CONTROL_HEIGHT
        )

        self._refresh_button.clicked.connect(
            self._request_refresh
        )

        header = QHBoxLayout()

        header.setSpacing(Spacing.MD)

        header.addWidget(heading)
        header.addStretch()
        header.addWidget(self._status_label)
        header.addWidget(self._refresh_button)

        self._description_label = QLabel()

        self._description_label.setProperty(
            "textRole", "secondary"
        )

        self._description_label.setWordWrap(True)

        self._description_label.setTextFormat(
            Qt.TextFormat.PlainText
        )

        self._source_label = QLabel()

        self._source_label.setProperty(
            "textRole", "muted"
        )

        self._path_label = QLabel()

        self._path_label.setProperty(
            "textRole", "muted"
        )

        self._path_label.setWordWrap(True)

        self._path_label.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse
        )

        for label in (
            self._source_label,
            self._path_label,
        ):
            label.setTextFormat(
                Qt.TextFormat.PlainText
            )

        layout = QVBoxLayout(self)

        layout.setContentsMargins(
            Spacing.LG,
            Spacing.LG,
            Spacing.LG,
            Spacing.LG,
        )

        layout.setSpacing(Spacing.SM)

        layout.addLayout(header)
        layout.addWidget(self._description_label)
        layout.addWidget(self._source_label)
        layout.addWidget(self._path_label)

    def _request_refresh(self) -> None:
        self._availability_service.refresh()

    def refresh(self) -> None:
        availability = (
            self._availability_service.availability
        )

        self._status_label.setText(
            format_availability_status(availability)
        )

        self._status_label.setProperty(
            "availabilityStatus",
            availability.status.name.lower(),
        )

        style = self._status_label.style()

        style.unpolish(self._status_label)
        style.polish(self._status_label)

        self._status_label.update()

        self._description_label.setText(
            format_availability_description(
                availability
            )
        )

        self._refresh_button.setEnabled(
            not availability.is_checking
        )

        installation = availability.installation

        if availability.is_available and installation:
            self._source_label.setText(
                f"source: {installation.source}"
            )

            self._path_label.setText(
                str(installation.directory)
            )

            self._source_label.show()
            self._path_label.show()

        else:
            self._source_label.clear()
            self._path_label.clear()

            self._source_label.hide()
            self._path_label.hide()

    def _on_availability_changed(
        self,
        event: FFmpegAvailabilityChanged,
    ) -> None:
        self.refresh()

    def dispose(self) -> None:
        """Release the availability subscription."""

        self._subscription.cancel()