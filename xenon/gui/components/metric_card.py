"""Reusable summary metric card."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QLabel,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from xenon.gui.styles.tokens import Spacing


class MetricCard(QWidget):
    """Displays a labeled summary value."""

    def __init__(
        self,
        label: str,
        value: str = "0",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)

        self.setObjectName("metricCard")

        self.setAttribute(
            Qt.WidgetAttribute.WA_StyledBackground,
            True,
        )

        self.setSizePolicy(
            QSizePolicy.Policy.Expanding,
            QSizePolicy.Policy.Fixed,
        )

        self._label = QLabel(label)

        self._label.setProperty(
            "textRole", "secondary"
        )

        self._value = QLabel(value)

        self._value.setProperty(
            "textRole", "title"
        )

        self._label.setTextFormat(
            Qt.TextFormat.PlainText
        )

        self._value.setTextFormat(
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

        layout.addWidget(self._label)
        layout.addWidget(self._value)

    @property
    def value(self) -> str:
        return self._value.text()

    def set_value(self, value: str) -> None:
        self._value.setText(value)