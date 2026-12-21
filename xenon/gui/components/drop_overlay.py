"""Reusable file drop feedback overlay."""

from PySide6.QtCore import QEvent, QObject, Qt
from PySide6.QtWidgets import (
    QLabel,
    QVBoxLayout,
    QWidget,
)

from xenon.gui.icons import get_icon
from xenon.gui.styles.tokens import (
    Colors,
    Dimensions,
    Spacing,
)


class DropOverlay(QWidget):
    """Displays visual feedback during a file drag."""

    def __init__(
        self,
        parent: QWidget,
        *,
        title: str,
        description: str,
        hint: str = "",
        icon_name: str = "add",
    ) -> None:
        super().__init__(parent)

        self._host = parent

        self.setObjectName("dropOverlay")

        self.setAttribute(
            Qt.WidgetAttribute.WA_StyledBackground,
            True,
        )

        self.setAttribute(
            Qt.WidgetAttribute.WA_TransparentForMouseEvents,
            True,
        )

        self.setAcceptDrops(False)

        self._build_ui(
            title,
            description,
            hint,
            icon_name,
        )

        self._host.installEventFilter(self)

        self.setGeometry(self._host.rect())

        self.hide()

    def _build_ui(
        self,
        title: str,
        description: str,
        hint: str,
        icon_name: str,
    ) -> None:
        self._panel = QWidget(self)
        self._panel.setObjectName("dropOverlayPanel")

        self._panel.setAttribute(
            Qt.WidgetAttribute.WA_StyledBackground,
            True,
        )

        self._panel.setFixedSize(
            Dimensions.DROP_PANEL_WIDTH,
            Dimensions.DROP_PANEL_HEIGHT,
        )

        icon_size = Dimensions.DROP_OVERLAY_ICON

        icon_label = QLabel(self._panel)

        icon_label.setPixmap(
            get_icon(
                icon_name,
                color=Colors.TEXT_PRIMARY,
                size=icon_size,
            ).pixmap(icon_size, icon_size)
        )

        icon_label.setAlignment(
            Qt.AlignmentFlag.AlignCenter
        )

        title_label = QLabel(title)
        title_label.setProperty("textRole", "heading")

        description_label = QLabel(description)

        description_label.setProperty(
            "textRole", "secondary"
        )

        hint_label = QLabel(hint)
        hint_label.setProperty("textRole", "muted")

        for label in (
            title_label,
            description_label,
            hint_label,
        ):
            label.setAlignment(
                Qt.AlignmentFlag.AlignCenter
            )

            label.setWordWrap(True)

            label.setTextFormat(
                Qt.TextFormat.PlainText
            )

        panel_layout = QVBoxLayout(self._panel)

        panel_layout.setContentsMargins(
            Spacing.XL,
            Spacing.LG,
            Spacing.XL,
            Spacing.LG,
        )

        panel_layout.setSpacing(Spacing.SM)

        panel_layout.addStretch()
        panel_layout.addWidget(icon_label)
        panel_layout.addWidget(title_label)
        panel_layout.addWidget(description_label)

        if hint:
            panel_layout.addSpacing(Spacing.XS)
            panel_layout.addWidget(hint_label)
        else:
            hint_label.hide()

        panel_layout.addStretch()

        layout = QVBoxLayout(self)

        layout.setContentsMargins(0, 0, 0, 0)

        layout.addWidget(
            self._panel,
            alignment=Qt.AlignmentFlag.AlignCenter,
        )

    def activate(self) -> None:
        self.setGeometry(self._host.rect())
        self.raise_()
        self.show()

    def deactivate(self) -> None:
        self.hide()

    def eventFilter(
            self,
            watched: QObject,
            event: QEvent,
    ) -> bool:
        host = getattr(self, "_host", None)

        if host is not None and watched is host:
            if event.type() == QEvent.Type.Resize:
                self.setGeometry(host.rect())

            elif event.type() == QEvent.Type.Hide:
                self.deactivate()

        return super().eventFilter(watched, event)