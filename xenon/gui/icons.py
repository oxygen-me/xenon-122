"""SVG icon loading and rendering."""

from functools import lru_cache
from pathlib import Path

from PySide6.QtCore import QByteArray, Qt
from PySide6.QtGui import QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer

from xenon.gui.styles.tokens import Colors, Dimensions


ICON_DIRECTORY = (
    Path(__file__).resolve().parents[2]
    / "assets"
    / "icons"
    / "lucide"
)


@lru_cache(maxsize=256)
def _load_svg(name: str) -> str:
    if not name or any(
        character not in "abcdefghijklmnopqrstuvwxyz0123456789-"
        for character in name
    ):
        raise ValueError(f"Invalid icon name: {name!r}")

    path = ICON_DIRECTORY / f"{name}.svg"

    if not path.is_file():
        raise FileNotFoundError(f"Icon not found: {path}")

    return path.read_text(encoding="utf-8")


def _render_pixmap(
    svg: str,
    color: str,
    size: int,
    scale: int,
) -> QPixmap:
    data = QByteArray(
        svg.replace("currentColor", color).encode("utf-8")
    )

    renderer = QSvgRenderer(data)

    if not renderer.isValid():
        raise ValueError("Invalid SVG icon.")

    pixel_size = size * scale

    pixmap = QPixmap(pixel_size, pixel_size)
    pixmap.fill(Qt.GlobalColor.transparent)

    painter = QPainter(pixmap)

    try:
        painter.setRenderHint(
            QPainter.RenderHint.Antialiasing
        )
        renderer.render(painter)
    finally:
        painter.end()

    pixmap.setDevicePixelRatio(float(scale))

    return pixmap


@lru_cache(maxsize=256)
def _create_icon(
    name: str,
    color: str,
    size: int,
) -> QIcon:
    svg = _load_svg(name)
    icon = QIcon()

    modes = (
        (QIcon.Mode.Normal, color),
        (QIcon.Mode.Active, Colors.TEXT_PRIMARY),
        (QIcon.Mode.Selected, Colors.TEXT_PRIMARY),
        (QIcon.Mode.Disabled, Colors.TEXT_DISABLED),
    )

    for mode, mode_color in modes:
        for scale in (1, 2, 3):
            pixmap = _render_pixmap(
                svg,
                mode_color,
                size,
                scale,
            )

            icon.addPixmap(
                pixmap,
                mode,
                QIcon.State.Off,
            )

    return icon


def get_icon(
    name: str,
    color: str = Colors.TEXT_SECONDARY,
    size: int = Dimensions.ICON_MEDIUM,
) -> QIcon:
    """Return a monochrome icon with interaction states."""

    if size <= 0:
        raise ValueError("Icon size must be positive.")

    return QIcon(_create_icon(name, color, size))