"""Collapsible application navigation sidebar."""

from PySide6.QtCore import QSize, Signal, Qt
from PySide6.QtWidgets import (
    QButtonGroup,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from xenon.gui.components.navigation_item import NavigationItem
from xenon.gui.icons import get_icon
from xenon.gui.navigation import PageId
from xenon.gui.styles.tokens import Dimensions, Spacing


class Sidebar(QWidget):
    """Persistent application navigation."""

    page_requested = Signal(object)
    collapsed_changed = Signal(bool)

    def __init__(
        self,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)

        self._collapsed = False

        self._items: dict[PageId, NavigationItem] = {}

        self._button_group = QButtonGroup(self)
        self._button_group.setExclusive(True)

        self.setObjectName("sidebar")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)

        self._build_ui()
        self._update_presentation()

    @property
    def collapsed(self) -> bool:
        return self._collapsed

    @property
    def current_page(self) -> PageId | None:
        for page_id, item in self._items.items():
            if item.isChecked():
                return page_id

        return None

    def _build_ui(self) -> None:
        self._layout = QVBoxLayout(self)

        self._layout.setContentsMargins(
            Spacing.SM,
            Spacing.SM,
            Spacing.SM,
            Spacing.SM,
        )

        self._layout.setSpacing(Spacing.XS)

        self._toggle_button = QToolButton(self)

        self._toggle_button.setObjectName(
            "sidebarToggle"
        )

        self._toggle_button.setFixedSize(
            Dimensions.SIDEBAR_TOGGLE_SIZE,
            Dimensions.NAVIGATION_ITEM_HEIGHT,
        )

        self._toggle_button.setIconSize(
            QSize(
                Dimensions.ICON_MEDIUM,
                Dimensions.ICON_MEDIUM,
            )
        )

        self._toggle_button.clicked.connect(
            self.toggle_collapsed
        )

        self._layout.addWidget(self._toggle_button)
        self._layout.addSpacing(Spacing.SM)

        for page_id in (
            PageId.HOME,
            PageId.DOWNLOAD,
            PageId.TORRENT,
            PageId.CONVERT,
            PageId.INSPECT,
            PageId.LIBRARY,
            PageId.TASKS,
        ):
            self._add_item(page_id)

        self._layout.addStretch()

        self._add_item(PageId.SETTINGS)

        self._button_group.buttonClicked.connect(
            self._on_item_clicked
        )

    def _add_item(self, page_id: PageId) -> None:
        item = NavigationItem(page_id, self)
        item.setEnabled(False)

        self._items[page_id] = item

        self._button_group.addButton(item)
        self._layout.addWidget(item)

    def _on_item_clicked(
        self,
        button: NavigationItem,
    ) -> None:
        self.page_requested.emit(button.page_id)

    def set_current_page(self, page_id: PageId) -> None:
        self._items[page_id].setChecked(True)

    def toggle_collapsed(self) -> None:
        self.set_collapsed(not self._collapsed)

    def set_collapsed(self, collapsed: bool) -> None:
        if self._collapsed == collapsed:
            return

        self._collapsed = collapsed

        self._update_presentation()

        self.collapsed_changed.emit(collapsed)

    def set_page_available(
            self,
            page_id: PageId,
            available: bool,
    ) -> None:
        self._items[page_id].setEnabled(available)

    def _update_presentation(self) -> None:
        width = (
            Dimensions.SIDEBAR_COLLAPSED
            if self._collapsed
            else Dimensions.SIDEBAR_EXPANDED
        )

        self.setFixedWidth(width)

        icon_name = (
            "expand" if self._collapsed else "collapse"
        )

        self._toggle_button.setIcon(
            get_icon(icon_name)
        )

        tooltip = f"{icon_name} sidebar"

        self._toggle_button.setToolTip(tooltip)
        self._toggle_button.setAccessibleName(tooltip)

        for item in self._items.values():
            item.set_collapsed(self._collapsed)