"""Tests for the custom application title bar."""

from unittest.mock import Mock

import pytest

from PySide6.QtCore import QEvent, Qt
from PySide6.QtWidgets import QWidget

from xenon.gui.components import title_bar
from xenon.gui.components.title_bar import TitleBar
from xenon.gui.styles.tokens import Dimensions
from xenon.metadata import APPLICATION_NAME


@pytest.fixture
def bar(qt_app):
    window = QWidget()
    window.resize(800, 600)

    widget = TitleBar(window)

    yield widget, window

    window.close()
    window.deleteLater()


def test_title_bar_parent(bar):
    widget, window = bar

    assert widget.parentWidget() is window


def test_title_bar_object_name(bar):
    widget, _ = bar

    assert widget.objectName() == "titleBar"


def test_title_bar_height(bar):
    widget, _ = bar

    assert widget.height() == Dimensions.TITLE_BAR_HEIGHT


def test_application_title(bar):
    widget, _ = bar

    assert widget._title.text() == APPLICATION_NAME


def test_title_mouse_transparency(bar):
    widget, _ = bar

    assert widget._title.testAttribute(
        Qt.WidgetAttribute.WA_TransparentForMouseEvents
    )


@pytest.mark.parametrize(
    ("attribute", "name"),
    [
        ("_minimize_button", "minimize"),
        ("_maximize_button", "maximize"),
        ("_close_button", "close"),
    ],
)
def test_window_control_properties(
    bar,
    attribute,
    name,
):
    widget, _ = bar

    button = getattr(widget, attribute)

    assert button.property("windowControl") is True

    assert button.width() == (
        Dimensions.WINDOW_CONTROL_WIDTH
    )

    assert button.height() == (
        Dimensions.TITLE_BAR_HEIGHT
    )

    assert button.toolTip() == name
    assert button.accessibleName() == name

    assert button.focusPolicy() == (
        Qt.FocusPolicy.ClickFocus
    )


def test_close_button_object_name(bar):
    widget, _ = bar

    assert (
        widget._close_button.objectName()
        == "windowCloseButton"
    )


def test_minimize_button(bar, qt_app):
    widget, window = bar

    window.show()

    widget._minimize_button.click()

    qt_app.processEvents()

    assert window.isMinimized()


def test_close_button(bar, qt_app):
    widget, window = bar

    window.show()

    widget._close_button.click()

    qt_app.processEvents()

    assert window.isHidden()


def test_maximize_button_delegates(
    bar,
    monkeypatch,
):
    widget, window = bar

    toggle = Mock()

    monkeypatch.setattr(
        title_bar,
        "toggle_maximized",
        toggle,
    )

    widget._maximize_button.click()

    toggle.assert_called_once_with(window)


def test_maximized_window_updates_control(
    bar,
    qt_app,
):
    widget, window = bar

    window.showMaximized()

    qt_app.processEvents()

    assert widget._maximize_button.toolTip() == (
        "restore"
    )

    assert widget._maximize_button.accessibleName() == (
        "restore"
    )


def test_restored_window_updates_control(
    bar,
    qt_app,
):
    widget, window = bar

    window.showMaximized()

    qt_app.processEvents()

    window.showNormal()

    qt_app.processEvents()

    assert widget._maximize_button.toolTip() == (
        "maximize"
    )

    assert widget._maximize_button.accessibleName() == (
        "maximize"
    )


def test_initial_maximized_window(qt_app):
    window = QWidget()

    try:
        window.showMaximized()

        qt_app.processEvents()

        widget = TitleBar(window)

        assert widget._maximize_button.toolTip() == (
            "restore"
        )

        assert widget._maximize_button.accessibleName() == (
            "restore"
        )

    finally:
        window.close()
        window.deleteLater()


@pytest.mark.parametrize(
    "event_type",
    [
        QEvent.Type.WindowStateChange,
        QEvent.Type.Resize,
        QEvent.Type.Hide,
    ],
)
def test_event_filter_without_window(
    bar,
    monkeypatch,
    event_type,
):
    widget, window = bar

    with monkeypatch.context() as patch:
        patch.delattr(widget, "_window")

        result = widget.eventFilter(
            window,
            QEvent(event_type),
        )

        assert result is False


def test_event_filter_handles_window_state_change(
    bar,
    monkeypatch,
):
    widget, window = bar

    update = Mock()

    monkeypatch.setattr(
        widget,
        "_update_window_state",
        update,
    )

    result = widget.eventFilter(
        window,
        QEvent(QEvent.Type.WindowStateChange),
    )

    update.assert_called_once_with()

    assert result is False


def test_event_filter_ignores_other_events(
    bar,
    monkeypatch,
):
    widget, window = bar

    update = Mock()

    monkeypatch.setattr(
        widget,
        "_update_window_state",
        update,
    )

    result = widget.eventFilter(
        window,
        QEvent(QEvent.Type.Resize),
    )

    update.assert_not_called()

    assert result is False


def test_event_filter_ignores_unrelated_window(
    bar,
    monkeypatch,
):
    widget, _ = bar

    unrelated = QWidget()

    update = Mock()

    monkeypatch.setattr(
        widget,
        "_update_window_state",
        update,
    )

    try:
        result = widget.eventFilter(
            unrelated,
            QEvent(QEvent.Type.WindowStateChange),
        )

        update.assert_not_called()

        assert result is False

    finally:
        unrelated.deleteLater()


def test_left_mouse_press_delegates_window_move(
    bar,
    monkeypatch,
):
    widget, window = bar

    move = Mock(return_value=True)

    monkeypatch.setattr(
        title_bar,
        "start_window_move",
        move,
    )

    event = Mock()

    event.button.return_value = (
        Qt.MouseButton.LeftButton
    )

    widget.mousePressEvent(event)

    move.assert_called_once_with(window)
    event.accept.assert_called_once_with()


def test_left_double_click_delegates_maximize(
    bar,
    monkeypatch,
):
    widget, window = bar

    toggle = Mock()

    monkeypatch.setattr(
        title_bar,
        "toggle_maximized",
        toggle,
    )

    event = Mock()

    event.button.return_value = (
        Qt.MouseButton.LeftButton
    )

    widget.mouseDoubleClickEvent(event)

    toggle.assert_called_once_with(window)
    event.accept.assert_called_once_with()