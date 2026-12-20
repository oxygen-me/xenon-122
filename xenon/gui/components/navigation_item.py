"""Sidebar navigation control."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QWidget,
)

from xenon.gui.icons import get_icon
from xenon.gui.navigation import PageId
from xenon.gui.styles.tokens import (
    Colors,
    Dimensions,
    Spacing,
)


class NavigationItem(QPushButton):
    """Checkable sidebar navigation item."""

    def __init__(
        self,
        page_id: PageId,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)

        self.page_id = page_id

        self.setProperty("navigationItem", True)
        self.setAccessibleName(page_id.value)
        self.setCheckable(True)

        self.setFixedHeight(
            Dimensions.NAVIGATION_ITEM_HEIGHT
        )

        self.setSizePolicy(
            QSizePolicy.Policy.Expanding,
            QSizePolicy.Policy.Fixed,
        )

        self._build_ui()

        self.toggled.connect(self._update_presentation)

        self._update_presentation(False)
        self.set_collapsed(False)

    def _build_ui(self) -> None:
        size = Dimensions.ICON_MEDIUM

        self._icon_label = QLabel(self)
        self._icon_label.setFixedSize(size, size)

        self._text_label = QLabel(
            self.page_id.value,
            self,
        )

        self._text_label.setObjectName(
            "navigationLabel"
        )

        for label in (
            self._icon_label,
            self._text_label,
        ):
            label.setAttribute(
                Qt.WidgetAttribute.WA_TransparentForMouseEvents,
                True,
            )

        self._content_layout = QHBoxLayout(self)

        self._content_layout.setContentsMargins(
            Spacing.MD,
            0,
            Spacing.MD,
            0,
        )

        self._content_layout.setSpacing(
            Dimensions.NAVIGATION_ICON_SPACING
        )

        self._content_layout.addWidget(
            self._icon_label
        )

        self._content_layout.addWidget(
            self._text_label,
            1,
        )

    def set_collapsed(self, collapsed: bool) -> None:
        self._text_label.setVisible(not collapsed)

        margin = 0 if collapsed else Spacing.MD

        self._content_layout.setContentsMargins(
            margin,
            0,
            margin,
            0,
        )

        self._content_layout.setAlignment(
            Qt.AlignmentFlag.AlignCenter
            if collapsed
            else Qt.AlignmentFlag.AlignLeft
        )

        self.setToolTip(
            self.page_id.value if collapsed else ""
        )

    def _update_presentation(self, selected: bool) -> None:
        if not self.isEnabled():
            color = Colors.TEXT_DISABLED
        elif selected:
            color = Colors.TEXT_PRIMARY
        else:
            color = Colors.TEXT_SECONDARY

        size = Dimensions.ICON_MEDIUM

        icon = get_icon(
            self.page_id.value,
            color=color,
            size=size,
        )

        self._icon_label.setPixmap(
            icon.pixmap(size, size)
        )

        self._text_label.setStyleSheet(
            f"color: {color};"
        )

    def changeEvent(self, event) -> None:
        super().changeEvent(event)

        from PySide6.QtCore import QEvent

        if (
            event.type() == QEvent.Type.EnabledChange
            and hasattr(self, "_icon_label")
        ):
            self._update_presentation(self.isChecked())