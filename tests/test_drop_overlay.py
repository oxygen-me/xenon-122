"""Tests for file drop overlay presentation."""

import pytest

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QWidget

from xenon.gui.components.drop_overlay import DropOverlay


@pytest.fixture
def overlay(qt_app):
    host = QWidget()
    host.resize(800, 600)

    widget = DropOverlay(
        host,
        title="drop media file",
        description="release to select",
    )

    yield widget, host

    host.close()
    host.deleteLater()


def test_initially_hidden(overlay):
    widget, _ = overlay

    assert widget.isHidden()


def test_activate(overlay):
    widget, _ = overlay

    widget.activate()

    assert not widget.isHidden()


def test_deactivate(overlay):
    widget, _ = overlay

    widget.activate()
    widget.deactivate()

    assert widget.isHidden()


def test_covers_host(overlay):
    widget, host = overlay

    widget.activate()

    assert widget.geometry() == host.rect()


def test_activation_updates_geometry(overlay):
    widget, host = overlay

    host.resize(1000, 700)

    widget.activate()

    assert widget.geometry() == host.rect()


def test_tracks_host_resize(overlay, qt_app):
    widget, host = overlay

    host.show()
    widget.activate()

    host.resize(1000, 700)

    qt_app.processEvents()

    assert widget.geometry() == host.rect()


def test_mouse_transparency(overlay):
    widget, _ = overlay

    assert widget.testAttribute(
        Qt.WidgetAttribute.WA_TransparentForMouseEvents
    )


def test_overlay_does_not_accept_drops(overlay):
    widget, _ = overlay

    assert not widget.acceptDrops()


def test_host_hide_deactivates_overlay(overlay):
    widget, host = overlay

    host.show()
    widget.activate()

    host.hide()

    assert widget.isHidden()