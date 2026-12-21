"""Application navigation destinations."""

from enum import StrEnum


class PageId(StrEnum):
    HOME = "home"
    DOWNLOAD = "download"
    CONVERT = "convert"
    INSPECT = "inspect"
    LIBRARY = "library"
    TASKS = "tasks"
    SETTINGS = "settings"
    TORRENT = "torrent"