"""Tests for property tree serialization."""

import pytest

from PySide6.QtWidgets import (
    QTreeWidget,
    QTreeWidgetItem,
)

from xenon.gui.tree_text import (
    serialize_item,
    serialize_tree,
)


@pytest.fixture
def tree(qt_app):
    widget = QTreeWidget()
    widget.setColumnCount(2)

    yield widget

    widget.close()
    widget.deleteLater()


def test_serialize_property(tree):
    item = QTreeWidgetItem(
        tree,
        ["codec", "hevc"],
    )

    assert serialize_item(item) == "codec: hevc"


def test_serialize_section(tree):
    section = QTreeWidgetItem(
        tree,
        ["video", ""],
    )

    QTreeWidgetItem(
        section,
        ["codec", "hevc"],
    )

    assert serialize_item(section) == (
        "video\n"
        "    codec: hevc"
    )


def test_nested_section(tree):
    section = QTreeWidgetItem(
        tree,
        ["container", ""],
    )

    metadata = QTreeWidgetItem(
        section,
        ["metadata", ""],
    )

    QTreeWidgetItem(
        metadata,
        ["title", "Example"],
    )

    assert serialize_item(section) == (
        "container\n"
        "    metadata\n"
        "        title: Example"
    )


def test_empty_tree(tree):
    assert serialize_tree(tree) == ""


def test_multiple_sections(tree):
    video = QTreeWidgetItem(
        tree,
        ["video", ""],
    )

    audio = QTreeWidgetItem(
        tree,
        ["audio", ""],
    )

    QTreeWidgetItem(video, ["codec", "hevc"])
    QTreeWidgetItem(audio, ["codec", "aac"])

    assert serialize_tree(tree) == (
        "video\n"
        "    codec: hevc\n\n"
        "audio\n"
        "    codec: aac"
    )


def test_collapsed_items_are_serialized(tree):
    section = QTreeWidgetItem(
        tree,
        ["metadata", ""],
    )

    QTreeWidgetItem(
        section,
        ["title", "Example"],
    )

    section.setExpanded(False)

    assert serialize_tree(tree) == (
        "metadata\n"
        "    title: Example"
    )


def test_unicode_values(tree):
    item = QTreeWidgetItem(
        tree,
        ["resolution", "1920 × 1080"],
    )

    assert serialize_item(item) == (
        "resolution: 1920 × 1080"
    )


def test_missing_value(tree):
    item = QTreeWidgetItem(
        tree,
        ["duration", "—"],
    )

    assert serialize_item(item) == "duration: —"