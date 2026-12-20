"""Plain-text serialization of property trees."""

from PySide6.QtWidgets import (
    QTreeWidget,
    QTreeWidgetItem,
)


def serialize_item(
    item: QTreeWidgetItem,
    depth: int = 0,
) -> str:
    """Serialize an item and its descendants."""

    indentation = "    " * depth

    name = item.text(0)
    value = item.text(1)

    if item.childCount() > 0:
        line = f"{indentation}{name}"
    else:
        line = f"{indentation}{name}: {value}"

    lines = [line]

    for index in range(item.childCount()):
        lines.append(
            serialize_item(
                item.child(index),
                depth + 1,
            )
        )

    return "\n".join(lines)


def serialize_tree(tree: QTreeWidget) -> str:
    """Serialize every top-level section."""

    return "\n\n".join(
        serialize_item(tree.topLevelItem(index))
        for index in range(tree.topLevelItemCount())
    )