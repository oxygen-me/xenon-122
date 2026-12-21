"""Custom application title bar."""

from PySide6.QtCore import QEvent, QObject, QSize, Qt
from PySide6.QtGui import QMouseEvent
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QToolButton,
    QWidget,
)

from xenon.gui.icons import get_icon
from xenon.gui.platform.windows import (
    start_window_move,
    toggle_maximized,
)
from xenon.gui.styles.tokens import Dimensions, Spacing
from xenon.metadata import APPLICATION_NAME


class TitleBar(QWidget):
    """Custom title bar with native window movement."""

    def __init__(self, window: QWidget) -> None:
        super().__init__(window)

        self._window = window

        self.setObjectName("titleBar")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setFixedHeight(Dimensions.TITLE_BAR_HEIGHT)

        self._build_ui()

        self._window.installEventFilter(self)
        self._update_window_state()

    def _build_ui(self) -> None:
        self._title = QLabel(APPLICATION_NAME)
        self._title.setObjectName("windowTitle")

        self._title.setAttribute(
            Qt.WidgetAttribute.WA_TransparentForMouseEvents
        )

        self._minimize_button = self._create_button(
            "minimize",
            "minimize",
        )

        self._maximize_button = self._create_button(
            "maximize",
            "maximize",
        )

        self._close_button = self._create_button(
            "close",
            "close",
        )

        self._close_button.setObjectName("windowCloseButton")

        self._minimize_button.clicked.connect(
            self._window.showMinimized
        )

        self._maximize_button.clicked.connect(
            self._toggle_maximized
        )

        self._close_button.clicked.connect(
            self._window.close
        )

        layout = QHBoxLayout(self)

        layout.setContentsMargins(
            Spacing.LG,
            0,
            0,
            0,
        )

        layout.setSpacing(0)

        layout.addWidget(self._title)
        layout.addStretch()

        layout.addWidget(self._minimize_button)
        layout.addWidget(self._maximize_button)
        layout.addWidget(self._close_button)

    def _create_button(
        self,
        icon_name: str,
        tooltip: str,
    ) -> QToolButton:
        button = QToolButton(self)

        button.setProperty("windowControl", True)

        button.setFixedSize(
            Dimensions.WINDOW_CONTROL_WIDTH,
            Dimensions.TITLE_BAR_HEIGHT,
        )

        button.setFocusPolicy(Qt.FocusPolicy.ClickFocus)

        icon_size = Dimensions.WINDOW_CONTROL_ICON

        button.setIcon(
            get_icon(icon_name, size=icon_size)
        )

        button.setIconSize(
            QSize(icon_size, icon_size)
        )

        button.setToolTip(tooltip)
        button.setAccessibleName(tooltip)

        return button

    def _toggle_maximized(self) -> None:
        toggle_maximized(self._window)

    def _update_window_state(self) -> None:
        maximized = self._window.isMaximized()

        icon_name = "restore" if maximized else "maximize"

        self._maximize_button.setIcon(
            get_icon(
                icon_name,
                size=Dimensions.WINDOW_CONTROL_ICON,
            )
        )

        self._maximize_button.setToolTip(icon_name)
        self._maximize_button.setAccessibleName(icon_name)

    def eventFilter(
            self,
            watched: QObject,
            event: QEvent,
    ) -> bool:
        window = getattr(self, "_window", None)

        if (
                window is not None
                and watched is window
                and event.type()
                == QEvent.Type.WindowStateChange
        ):
            self._update_window_state()

        return super().eventFilter(watched, event)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            if start_window_move(self._window):
                event.accept()
                return

        super().mousePressEvent(event)

    def mouseDoubleClickEvent(
        self,
        event: QMouseEvent,
    ) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._toggle_maximized()
            event.accept()
            return

        super().mouseDoubleClickEvent(event)