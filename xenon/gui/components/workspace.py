"""Central application workspace."""

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QStackedWidget, QWidget

from xenon.gui.navigation import PageId


class Workspace(QStackedWidget):
    """Hosts and manages application pages."""

    page_changed = Signal(object)

    def __init__(
        self,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)

        self._pages: dict[PageId, QWidget] = {}

        self.setObjectName("workspace")

        self.currentChanged.connect(
            self._on_current_changed
        )

    @property
    def current_page(self) -> PageId | None:
        current = self.currentWidget()

        for page_id, widget in self._pages.items():
            if widget is current:
                return page_id

        return None

    @property
    def registered_pages(self) -> tuple[PageId, ...]:
        return tuple(self._pages)

    def register_page(
        self,
        page_id: PageId,
        widget: QWidget,
    ) -> None:
        if page_id in self._pages:
            raise ValueError(
                f"Page already registered: {page_id}"
            )

        if widget in self._pages.values():
            raise ValueError(
                "Widget is already registered."
            )

        self._pages[page_id] = widget

        self.addWidget(widget)

    def has_page(self, page_id: PageId) -> bool:
        return page_id in self._pages

    def get_page(self, page_id: PageId) -> QWidget:
        return self._pages[page_id]

    def navigate(self, page_id: PageId) -> None:
        self.setCurrentWidget(
            self.get_page(page_id)
        )

    def _on_current_changed(self, index: int) -> None:
        page_id = self.current_page

        if page_id is not None:
            self.page_changed.emit(page_id)