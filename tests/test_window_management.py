"""Tests for window resize region detection."""

import pytest

from PySide6.QtCore import QPoint, Qt

from xenon.gui.platform.windows import get_resize_edges


@pytest.mark.parametrize(
    ("x", "y", "expected"),
    [
        (0, 300, Qt.Edge.LeftEdge),
        (799, 300, Qt.Edge.RightEdge),
        (400, 0, Qt.Edge.TopEdge),
        (400, 599, Qt.Edge.BottomEdge),
        (0, 0, Qt.Edge.TopEdge | Qt.Edge.LeftEdge),
        (799, 0, Qt.Edge.TopEdge | Qt.Edge.RightEdge),
        (0, 599, Qt.Edge.BottomEdge | Qt.Edge.LeftEdge),
        (799, 599, Qt.Edge.BottomEdge | Qt.Edge.RightEdge),
    ],
)
def test_resize_edges(
    x: int,
    y: int,
    expected: Qt.Edge,
) -> None:
    assert get_resize_edges(
        position=QPoint(x, y),
        width=800,
        height=600,
        margin=6,
    ) == expected


@pytest.mark.parametrize(
    ("x", "y"),
    [
        (400, 300),
        (6, 300),
        (793, 300),
        (400, 6),
        (400, 593),
    ],
)
def test_non_resize_regions(x: int, y: int) -> None:
    assert get_resize_edges(
        position=QPoint(x, y),
        width=800,
        height=600,
        margin=6,
    ) == Qt.Edge(0)


@pytest.mark.parametrize(
    ("x", "y"),
    [
        (-1, 300),
        (800, 300),
        (400, -1),
        (400, 600),
    ],
)
def test_positions_outside_window(x: int, y: int) -> None:
    assert get_resize_edges(
        position=QPoint(x, y),
        width=800,
        height=600,
        margin=6,
    ) == Qt.Edge(0)