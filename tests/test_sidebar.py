"""Tests for sidebar navigation."""

import pytest

from xenon.gui.components.sidebar import Sidebar
from xenon.gui.navigation import PageId
from xenon.gui.styles.tokens import Dimensions


@pytest.fixture
def sidebar(qt_app):
    widget = Sidebar()

    yield widget

    widget.close()
    widget.deleteLater()


def test_initially_expanded(sidebar):
    assert not sidebar.collapsed

    assert (
        sidebar.width()
        == Dimensions.SIDEBAR_EXPANDED
    )


def test_initially_no_selected_page(sidebar):
    assert sidebar.current_page is None


def test_initially_unavailable_pages(sidebar):
    assert all(
        not item.isEnabled()
        for item in sidebar._items.values()
    )


def test_collapse(sidebar):
    sidebar.set_collapsed(True)

    assert sidebar.collapsed

    assert (
        sidebar.width()
        == Dimensions.SIDEBAR_COLLAPSED
    )


def test_expand(sidebar):
    sidebar.set_collapsed(True)
    sidebar.set_collapsed(False)

    assert not sidebar.collapsed

    assert (
        sidebar.width()
        == Dimensions.SIDEBAR_EXPANDED
    )


def test_toggle_collapsed(sidebar):
    sidebar.toggle_collapsed()

    assert sidebar.collapsed

    sidebar.toggle_collapsed()

    assert not sidebar.collapsed


def test_collapsed_changed_signal(sidebar):
    received = []

    sidebar.collapsed_changed.connect(
        received.append
    )

    sidebar.set_collapsed(True)
    sidebar.set_collapsed(False)

    assert received == [True, False]


def test_repeated_collapse_does_not_emit(sidebar):
    sidebar.set_collapsed(True)

    received = []

    sidebar.collapsed_changed.connect(
        received.append
    )

    sidebar.set_collapsed(True)

    assert received == []


def test_enable_page(sidebar):
    sidebar.set_page_available(
        PageId.INSPECT,
        True,
    )

    assert sidebar._items[PageId.INSPECT].isEnabled()


def test_page_selection(sidebar):
    sidebar.set_page_available(PageId.HOME, True)
    sidebar.set_current_page(PageId.HOME)

    assert sidebar.current_page == PageId.HOME


def test_exclusive_selection(sidebar):
    sidebar.set_page_available(PageId.HOME, True)
    sidebar.set_page_available(PageId.INSPECT, True)

    sidebar.set_current_page(PageId.HOME)
    sidebar.set_current_page(PageId.INSPECT)

    assert sidebar.current_page == PageId.INSPECT

    assert not sidebar._items[PageId.HOME].isChecked()


def test_page_requested_signal(sidebar):
    received = []

    sidebar.page_requested.connect(received.append)

    sidebar.set_page_available(PageId.INSPECT, True)
    sidebar._items[PageId.INSPECT].click()

    assert received == [PageId.INSPECT]


def test_disabled_page_cannot_be_requested(sidebar):
    received = []

    sidebar.page_requested.connect(received.append)

    sidebar._items[PageId.INSPECT].click()

    assert received == []


def test_collapse_preserves_selection(sidebar):
    sidebar.set_page_available(PageId.HOME, True)
    sidebar.set_current_page(PageId.HOME)

    sidebar.set_collapsed(True)

    assert sidebar.current_page == PageId.HOME


def test_collapsed_labels_are_hidden(sidebar):
    sidebar.set_collapsed(True)

    assert all(
        item._text_label.isHidden()
        for item in sidebar._items.values()
    )


def test_expanded_labels_are_visible(sidebar):
    sidebar.set_collapsed(True)
    sidebar.set_collapsed(False)

    assert all(
        not item._text_label.isHidden()
        for item in sidebar._items.values()
    )