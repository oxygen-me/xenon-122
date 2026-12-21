"""Transactional SQLite storage for local media inventory."""

import sqlite3
from contextlib import contextmanager, closing
from pathlib import Path, PureWindowsPath

from xenon.core.errors import FileOperationError, ValidationError
from xenon.core.library import (
    LibraryAvailability, LibraryEntry, LibraryMediaType, LibraryQuery,
    LibrarySort, LibraryStatistics, library_path_key, validate_library_entry,
    validate_library_query,
)

SCHEMA_VERSION = 1
_COLUMNS = "path, size, modified_ns, duration, format_name, video_codec, audio_codec, width, height, missing"


class LibraryStore:
    """Open a short-lived connection per operation; share no connection across threads."""

    def __init__(self, path: Path) -> None:
        if not isinstance(path, Path):
            raise ValidationError("Invalid library database path.")
        self._path = path

    @contextmanager
    def _connection(self):
        try:
            self._path.parent.mkdir(parents=True, exist_ok=True)
            with closing(sqlite3.connect(self._path, timeout=5)) as connection:
                with connection:
                    connection.execute("BEGIN IMMEDIATE")
                    version = connection.execute("PRAGMA user_version").fetchone()[0]
                    if version == 0:
                        if connection.execute("SELECT name FROM sqlite_master WHERE name NOT LIKE 'sqlite_%'").fetchone():
                            raise ValidationError("Unrecognized library database.")
                        connection.execute("""CREATE TABLE entries (
                            path_key TEXT PRIMARY KEY NOT NULL,
                            path TEXT NOT NULL, size INTEGER NOT NULL CHECK(size >= 0),
                            modified_ns INTEGER NOT NULL CHECK(modified_ns >= 0),
                            duration REAL, format_name TEXT, video_codec TEXT, audio_codec TEXT,
                            width INTEGER, height INTEGER, missing INTEGER NOT NULL CHECK(missing IN (0, 1))
                        )""")
                        connection.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
                    elif version != SCHEMA_VERSION:
                        raise ValidationError("Unsupported library database version.")
                    yield connection
        except (OSError, sqlite3.Error, UnicodeError) as error:
            raise FileOperationError("Unable to access library storage.") from error

    def save(self, entry: LibraryEntry) -> None:
        validate_library_entry(entry)
        with self._connection() as connection:
            connection.execute(f"""INSERT INTO entries (path_key, {_COLUMNS})
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(path_key) DO UPDATE SET
                path=excluded.path, size=excluded.size, modified_ns=excluded.modified_ns,
                duration=excluded.duration, format_name=excluded.format_name,
                video_codec=excluded.video_codec, audio_codec=excluded.audio_codec,
                width=excluded.width, height=excluded.height, missing=excluded.missing""",
                (library_path_key(entry.path), str(entry.path), entry.size, entry.modified_ns,
                 entry.duration, entry.format_name, entry.video_codec, entry.audio_codec,
                 entry.width, entry.height, int(entry.missing)))

    @staticmethod
    def _decode(row) -> LibraryEntry:
        key, path, size, modified, duration, fmt, video, audio, width, height, missing = row
        if not isinstance(path, str) or type(missing) is not int or missing not in (0, 1):
            raise ValidationError("Invalid persisted library entry.")
        entry = LibraryEntry(Path(path), size, modified, duration, fmt, video, audio, width, height, bool(missing))
        validate_library_entry(entry)
        if library_path_key(entry.path) != key:
            raise ValidationError("Invalid persisted library path key.")
        return entry

    def load(self) -> tuple[LibraryEntry, ...]:
        with self._connection() as connection:
            return tuple(self._decode(row) for row in connection.execute(
                f"SELECT path_key, {_COLUMNS} FROM entries ORDER BY path_key"))

    def get(self, path: Path) -> LibraryEntry | None:
        key = library_path_key(path)
        with self._connection() as connection:
            row = connection.execute(f"SELECT path_key, {_COLUMNS} FROM entries WHERE path_key = ?", (key,)).fetchone()
            return self._decode(row) if row is not None else None

    def remove(self, path: Path) -> bool:
        key = library_path_key(path)
        with self._connection() as connection:
            return connection.execute("DELETE FROM entries WHERE path_key = ?", (key,)).rowcount == 1


    def query(self, query: LibraryQuery = LibraryQuery()) -> tuple[LibraryEntry, ...]:
        validate_library_query(query)
        conditions = []
        parameters = []
        if query.search:
            fields = ("path", "format_name", "video_codec", "audio_codec")
            conditions.append("(" + " OR ".join(
                f"instr(fold(coalesce({field}, '')), ?) > 0" for field in fields
            ) + ")")
            parameters.extend([query.search.casefold()] * len(fields))
        video = "(coalesce(video_codec, '') != '' OR width IS NOT NULL OR height IS NOT NULL)"
        audio = "(coalesce(audio_codec, '') != '')"
        if query.media_type is LibraryMediaType.VIDEO:
            conditions.append(video)
        elif query.media_type is LibraryMediaType.AUDIO:
            conditions.append(f"NOT {video} AND {audio}")
        elif query.media_type is LibraryMediaType.UNKNOWN:
            conditions.append(f"NOT {video} AND NOT {audio}")
        if query.availability is not LibraryAvailability.ALL:
            conditions.append("missing = ?")
            parameters.append(int(query.availability is LibraryAvailability.MISSING))
        order = {
            LibrarySort.NAME: "filename(path)", LibrarySort.PATH: "fold(path)",
            LibrarySort.SIZE: "size", LibrarySort.DURATION: "duration",
            LibrarySort.MODIFIED: "modified_ns",
        }[query.sort]
        direction = "DESC" if query.descending else "ASC"
        where = " WHERE " + " AND ".join(conditions) if conditions else ""
        with self._connection() as connection:
            connection.create_function("fold", 1, str.casefold, deterministic=True)
            connection.create_function("filename", 1,
                lambda path: PureWindowsPath(path).name.casefold(), deterministic=True)
            rows = connection.execute(
                f"SELECT path_key, {_COLUMNS} FROM entries{where} "
                f"ORDER BY ({order}) IS NULL, {order} {direction}, path_key", parameters)
            return tuple(self._decode(row) for row in rows)

    def statistics(self) -> LibraryStatistics:
        with self._connection() as connection:
            total, missing = connection.execute(
                "SELECT count(*), coalesce(sum(missing), 0) FROM entries"
            ).fetchone()
            # Python integers avoid SQLite's signed 64-bit aggregate overflow.
            total_bytes = sum(row[0] for row in connection.execute("SELECT size FROM entries"))
            return LibraryStatistics(total, missing, total_bytes)

    def remove_many(self, paths: tuple[Path, ...]) -> int:
        if not isinstance(paths, tuple):
            raise ValidationError("Expected a tuple of library paths.")
        keys = tuple(dict.fromkeys(library_path_key(path) for path in paths))
        if not keys:
            return 0
        with self._connection() as connection:
            return connection.executemany(
                "DELETE FROM entries WHERE path_key = ?", ((key,) for key in keys)
            ).rowcount
