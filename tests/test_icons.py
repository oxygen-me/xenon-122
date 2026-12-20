"""Tests for bundled GUI icon assets."""

import pytest

from PySide6.QtCore import QByteArray
from PySide6.QtSvg import QSvgRenderer

from xenon.gui.icons import _load_svg, get_icon


@pytest.mark.parametrize(
    "name",
    [
        "add",
        "close",
        "collapse",
        "convert",
        "download",
        "expand",
        "home",
        "inspect",
        "library",
        "maximize",
        "minimize",
        "more",
        "restore",
        "search",
        "settings",
        "tasks",
    ],
)
def test_bundled_icon_is_valid(name: str) -> None:
    svg = _load_svg(name)

    renderer = QSvgRenderer(
        QByteArray(svg.encode("utf-8"))
    )

    assert renderer.isValid()
    assert "currentColor" in svg


def test_missing_icon() -> None:
    with pytest.raises(FileNotFoundError):
        _load_svg("nonexistent-icon")


@pytest.mark.parametrize(
    "name",
    [
        "",
        "../settings",
        "settings.svg",
        "folder/settings",
        "folder\\settings",
    ],
)
def test_invalid_icon_name(name: str) -> None:
    with pytest.raises(ValueError):
        _load_svg(name)


@pytest.mark.parametrize("size", [0, -1])
def test_invalid_icon_size(size: int) -> None:
    with pytest.raises(ValueError):
        get_icon("settings", size=size)