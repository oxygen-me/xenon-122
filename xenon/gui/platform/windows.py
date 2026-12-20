"""Windows-specific window management."""

import ctypes

from ctypes import wintypes

from PySide6.QtCore import QPoint, Qt
from PySide6.QtWidgets import QWidget

GWL_STYLE = -16

WS_THICKFRAME = 0x00040000
WS_MINIMIZEBOX = 0x00020000
WS_MAXIMIZEBOX = 0x00010000
WS_SYSMENU = 0x00080000

SWP_NOSIZE = 0x0001
SWP_NOMOVE = 0x0002
SWP_NOZORDER = 0x0004
SWP_NOACTIVATE = 0x0010
SWP_FRAMECHANGED = 0x0020


_user32 = ctypes.WinDLL("user32", use_last_error=True)

_get_window_long = _user32.GetWindowLongW
_get_window_long.argtypes = (
    wintypes.HWND,
    ctypes.c_int,
)
_get_window_long.restype = wintypes.LONG

_set_window_long = _user32.SetWindowLongW
_set_window_long.argtypes = (
    wintypes.HWND,
    ctypes.c_int,
    wintypes.LONG,
)
_set_window_long.restype = wintypes.LONG

_set_window_pos = _user32.SetWindowPos
_set_window_pos.argtypes = (
    wintypes.HWND,
    wintypes.HWND,
    ctypes.c_int,
    ctypes.c_int,
    ctypes.c_int,
    ctypes.c_int,
    wintypes.UINT,
)
_set_window_pos.restype = wintypes.BOOL


def start_window_move(window: QWidget) -> bool:
    """Begin a native system-managed window move."""

    handle = window.windowHandle()

    if handle is None:
        return False

    return handle.startSystemMove()


def start_window_resize(
    window: QWidget,
    edges: Qt.Edge,
) -> bool:
    """Begin a native system-managed window resize."""

    handle = window.windowHandle()

    if handle is None or window.isMaximized():
        return False

    return handle.startSystemResize(edges)


def get_resize_edges(
    position: QPoint,
    width: int,
    height: int,
    margin: int,
) -> Qt.Edge:
    """Determine resize edges from a window-local position."""

    edges = Qt.Edge(0)

    x = position.x()
    y = position.y()

    if not (0 <= x < width and 0 <= y < height):
        return edges

    if x < margin:
        edges |= Qt.Edge.LeftEdge
    elif x >= width - margin:
        edges |= Qt.Edge.RightEdge

    if y < margin:
        edges |= Qt.Edge.TopEdge
    elif y >= height - margin:
        edges |= Qt.Edge.BottomEdge

    return edges


def toggle_maximized(window: QWidget) -> None:
    """Toggle between maximized and normal window states."""

    if window.isMaximized():
        window.showNormal()
    else:
        window.showMaximized()

def enable_native_window_styles(window: QWidget) -> None:
    """Restore native window management styles."""

    hwnd = int(window.winId())

    ctypes.set_last_error(0)

    style = _get_window_long(hwnd, GWL_STYLE)

    if style == 0 and ctypes.get_last_error():
        raise ctypes.WinError(ctypes.get_last_error())

    updated_style = (
        style
        | WS_THICKFRAME
        | WS_MINIMIZEBOX
        | WS_MAXIMIZEBOX
        | WS_SYSMENU
    )

    if updated_style == style:
        return

    ctypes.set_last_error(0)

    previous_style = _set_window_long(
        hwnd,
        GWL_STYLE,
        updated_style,
    )

    if previous_style == 0 and ctypes.get_last_error():
        raise ctypes.WinError(ctypes.get_last_error())

    success = _set_window_pos(
        hwnd,
        None,
        0,
        0,
        0,
        0,
        SWP_NOMOVE
        | SWP_NOSIZE
        | SWP_NOZORDER
        | SWP_NOACTIVATE
        | SWP_FRAMECHANGED,
    )

    if not success:
        raise ctypes.WinError(ctypes.get_last_error())