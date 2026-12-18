"""your mom's wifi router."""

from PySide6.QtCore import QObject, Signal


class EventBus(QObject):
    """signals for requests the cross application boundaries."""