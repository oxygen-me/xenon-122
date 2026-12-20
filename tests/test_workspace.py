"""Tests for application workspace navigation."""

import pytest

from PySide6.QtWidgets import QWidget

from xenon.gui.components.workspace import Workspace
from xenon.gui.navigation import PageId


@pytest.fixture
def workspace(qt_app):
    widget = Workspace()

    yield widget

    widget.close()
    widget.deleteLater()


def test_initial_workspace_is_empty(workspace):
    assert workspace.current_page is None
    assert workspace.registered_pages == ()


def test_register_page(workspace):
    page = QWidget()

    workspace.register_page(PageId.HOME, page)

    assert workspace.has_page(PageId.HOME)
    assert workspace.get_page(PageId.HOME) is page


def test_first_page_becomes_current(workspace):
    workspace.register_page(PageId.HOME, QWidget())

    assert workspace.current_page == PageId.HOME


def test_register_multiple_pages(workspace):
    workspace.register_page(PageId.HOME, QWidget())
    workspace.register_page(PageId.INSPECT, QWidget())

    assert workspace.registered_pages == (
        PageId.HOME,
        PageId.INSPECT,
    )


def test_duplicate_page_id(workspace):
    workspace.register_page(PageId.HOME, QWidget())

    with pytest.raises(ValueError):
        workspace.register_page(PageId.HOME, QWidget())


def test_duplicate_widget(workspace):
    page = QWidget()

    workspace.register_page(PageId.HOME, page)

    with pytest.raises(ValueError):
        workspace.register_page(PageId.INSPECT, page)


def test_navigate(workspace):
    home = QWidget()
    inspect = QWidget()

    workspace.register_page(PageId.HOME, home)
    workspace.register_page(PageId.INSPECT, inspect)

    workspace.navigate(PageId.INSPECT)

    assert workspace.current_page == PageId.INSPECT
    assert workspace.currentWidget() is inspect


def test_navigate_to_unregistered_page(workspace):
    with pytest.raises(KeyError):
        workspace.navigate(PageId.SETTINGS)


def test_page_changed_signal(workspace):
    workspace.register_page(PageId.HOME, QWidget())
    workspace.register_page(PageId.INSPECT, QWidget())

    received = []

    workspace.page_changed.connect(received.append)

    workspace.navigate(PageId.INSPECT)

    assert received == [PageId.INSPECT]


def test_repeated_navigation_does_not_emit(workspace):
    workspace.register_page(PageId.HOME, QWidget())

    received = []

    workspace.page_changed.connect(received.append)

    workspace.navigate(PageId.HOME)

    assert received == []


def test_navigation_preserves_page_instance(workspace):
    home = QWidget()

    workspace.register_page(PageId.HOME, home)
    workspace.register_page(PageId.INSPECT, QWidget())

    home.setProperty("exampleState", "preserved")

    workspace.navigate(PageId.INSPECT)
    workspace.navigate(PageId.HOME)

    assert workspace.currentWidget() is home
    assert home.property("exampleState") == "preserved"