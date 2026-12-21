"""Searchable local media inventory records."""

from dataclasses import dataclass
from math import isfinite
from enum import Enum
from pathlib import Path, PureWindowsPath

from xenon.core.errors import ValidationError
from xenon.core.local_paths import validate_local_path
from xenon.core.media import MediaInfo


@dataclass(frozen=True)
class LibraryEntry:
    path: Path
    size: int
    modified_ns: int
    duration: float | None = None
    format_name: str | None = None
    video_codec: str | None = None
    audio_codec: str | None = None
    width: int | None = None
    height: int | None = None
    missing: bool = False


def library_path_key(path: Path) -> str:
    if not isinstance(path, Path):
        raise ValidationError("Invalid library path.")
    validate_local_path(path)
    windows = PureWindowsPath(path)
    if not windows.is_absolute() or ".." in windows.parts or not windows.name:
        raise ValidationError("Expected an absolute local file path.")
    return str(windows).lower()


def validate_library_entry(entry: LibraryEntry) -> None:
    if not isinstance(entry, LibraryEntry):
        raise ValidationError("Invalid library entry.")
    library_path_key(entry.path)
    for value in (entry.size, entry.modified_ns):
        if type(value) is not int or not 0 <= value <= 2**63 - 1:
            raise ValidationError("Invalid library file attributes.")
    for value in (entry.width, entry.height):
        if value is not None and (type(value) is not int or not 0 < value <= 2**63 - 1):
            raise ValidationError("Invalid media dimensions.")
    if entry.duration is not None and (
        type(entry.duration) not in (int, float)
        or not 0 <= entry.duration <= 2**63 - 1 or not isfinite(entry.duration)
    ):
        raise ValidationError("Invalid media duration.")
    for value in (entry.format_name, entry.video_codec, entry.audio_codec):
        if value is not None and not isinstance(value, str):
            raise ValidationError("Invalid media description.")
    if type(entry.missing) is not bool:
        raise ValidationError("Invalid missing-file status.")


def entry_from_media(path: Path, info: MediaInfo, *, size: int, modified_ns: int) -> LibraryEntry:
    """Project inspection metadata into the searchable inventory."""
    video = next(iter(info.video_streams), None)
    audio = next(iter(info.audio_streams), None)
    entry = LibraryEntry(
        path=path, size=size, modified_ns=modified_ns,
        duration=info.format.duration, format_name=info.format.format_name,
        video_codec=video.codec_name if video else None,
        audio_codec=audio.codec_name if audio else None,
        width=video.width if video else None, height=video.height if video else None,
    )
    validate_library_entry(entry)
    return entry


class LibraryMediaType(Enum):
    ALL = "all"
    VIDEO = "video"
    AUDIO = "audio"
    UNKNOWN = "unknown"


class LibraryAvailability(Enum):
    ALL = "all"
    AVAILABLE = "available"
    MISSING = "missing"


class LibrarySort(Enum):
    NAME = "name"
    PATH = "path"
    SIZE = "size"
    DURATION = "duration"
    MODIFIED = "modified"


@dataclass(frozen=True)
class LibraryQuery:
    search: str = ""
    media_type: LibraryMediaType = LibraryMediaType.ALL
    availability: LibraryAvailability = LibraryAvailability.ALL
    sort: LibrarySort = LibrarySort.NAME
    descending: bool = False


@dataclass(frozen=True)
class LibraryStatistics:
    total: int
    missing: int
    total_bytes: int

    @property
    def available(self) -> int:
        return self.total - self.missing


def validate_library_query(query: LibraryQuery) -> None:
    if not isinstance(query, LibraryQuery) or not (
        isinstance(query.search, str)
        and isinstance(query.media_type, LibraryMediaType)
        and isinstance(query.availability, LibraryAvailability)
        and isinstance(query.sort, LibrarySort)
        and type(query.descending) is bool
    ):
        raise ValidationError("Invalid library query.")
