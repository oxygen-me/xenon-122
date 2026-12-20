"""Shared visual design tokens for xenon-122."""

from typing import Final


class Colors:
    BACKGROUND: Final = "#121212"
    SIDEBAR: Final = "#191919"
    SURFACE: Final = "#202020"

    CONTROL: Final = "#292929"
    HOVER: Final = "#333333"
    SELECTED: Final = "#3D3D3D"
    PRESSED: Final = "#484848"

    BORDER: Final = "#363636"
    FOCUS: Final = "#909090"

    TEXT_PRIMARY: Final = "#E8E8E8"
    TEXT_SECONDARY: Final = "#AAAAAA"
    TEXT_MUTED: Final = "#858585"
    TEXT_DISABLED: Final = "#606060"

    SUCCESS: Final = "#65A879"
    WARNING: Final = "#C4A45D"
    ERROR: Final = "#C96A6A"

    SELECTION: Final = "#505050"
    SELECTION_TEXT: Final = "#FFFFFF"

    CLOSE_HOVER: Final = "#C42B1C"
    CLOSE_PRESSED: Final = "#A32317"

    OVERLAY: Final = "rgba(0, 0, 0, 185)"


class Typography:
    FAMILY: Final = "Segoe UI"
    MONOSPACE_FAMILY: Final = "Consolas"

    SMALL: Final = 11
    BODY: Final = 13
    SUBHEADING: Final = 16
    HEADING: Final = 22
    TITLE: Final = 28


class Spacing:
    XS: Final = 4
    SM: Final = 8
    MD: Final = 12
    LG: Final = 16
    XL: Final = 24
    XXL: Final = 32


class Radius:
    CONTROL: Final = 4
    PANEL: Final = 6


class Dimensions:
    WINDOW_WIDTH: Final = 1280
    WINDOW_HEIGHT: Final = 800

    WINDOW_MIN_WIDTH: Final = 900
    WINDOW_MIN_HEIGHT: Final = 600

    SIDEBAR_EXPANDED: Final = 208
    SIDEBAR_COLLAPSED: Final = 56

    TITLE_BAR_HEIGHT: Final = 40
    STATUS_BAR_HEIGHT: Final = 28

    NAVIGATION_ITEM_HEIGHT: Final = 36
    CONTROL_HEIGHT: Final = 32

    ICON_SMALL: Final = 14
    ICON_MEDIUM: Final = 18
    ICON_LARGE: Final = 24

    SCROLLBAR_WIDTH: Final = 10
    WINDOW_RESIZE_MARGIN: Final = 6

    WINDOW_CONTROL_WIDTH: Final = 46
    WINDOW_CONTROL_ICON: Final = 14

    NAVIGATION_ICON_SPACING: Final = 10
    SIDEBAR_TOGGLE_SIZE: Final = 40

    DROP_PANEL_WIDTH: Final = 360
    DROP_PANEL_HEIGHT: Final = 200
    DROP_OVERLAY_ICON: Final = 48