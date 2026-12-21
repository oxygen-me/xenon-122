from dataclasses import replace
from pathlib import Path
import sqlite3

import pytest

from xenon.core.errors import FileOperationError, ValidationError
from xenon.core.library import LibraryEntry, entry_from_media, validate_library_entry
from xenon.core.library_persistence import LibraryStore
from xenon.core.media import MediaInfo, MediaFormat, VideoStream, AudioStream


@pytest.fixture
def entry():
    return LibraryEntry(Path(r"C:\Media\example.mp4"), 1024, 123, 2.5, "mp4", "h264", "aac", 1920, 1080)


def test_library_projection(entry):
    info = MediaInfo(MediaFormat(str(entry.path), format_name="mp4", duration=2.5), (
        VideoStream(0, "video", "h264", width=1920, height=1080), AudioStream(1, "audio", "aac")))
    assert entry_from_media(entry.path, info, size=1024, modified_ns=123) == entry


@pytest.mark.parametrize("changes", [dict(size=-1), dict(modified_ns=True), dict(duration=float("nan")),
    dict(duration=float("inf")), dict(width=0), dict(missing=1), dict(path=Path("relative.mp4")),
    dict(path=Path(r"C:\Media\..\example.mp4")), dict(path=Path(r"C:\Media\NUL.mp4"))])
def test_invalid_entry(entry, changes):
    with pytest.raises(ValidationError):
        validate_library_entry(replace(entry, **changes))


def test_library_roundtrip(tmp_path, entry):
    path = tmp_path / "library.sqlite3"
    store = LibraryStore(path)
    assert store.load() == ()
    store.save(entry)
    assert LibraryStore(path).load() == (entry,)
    assert store.get(entry.path) == entry


def test_case_insensitive_update(tmp_path, entry):
    store = LibraryStore(tmp_path / "library.sqlite3")
    store.save(entry)
    updated = replace(entry, path=Path(str(entry.path).upper()), missing=True)
    store.save(updated)
    assert store.load() == (updated,)
    assert store.get(entry.path) == updated


def test_remove_record(tmp_path, entry):
    store = LibraryStore(tmp_path / "library.sqlite3")
    store.save(entry)
    assert store.remove(entry.path)
    assert not store.remove(entry.path)
    assert store.get(entry.path) is None


def test_future_schema_preserved(tmp_path):
    path = tmp_path / "library.sqlite3"
    with sqlite3.connect(path) as connection:
        connection.execute("PRAGMA user_version = 99")
    connection.close()
    with pytest.raises(ValidationError, match="version"):
        LibraryStore(path).load()
    with sqlite3.connect(path) as connection:
        assert connection.execute("PRAGMA user_version").fetchone()[0] == 99
    connection.close()


def test_corrupt_database(tmp_path):
    path = tmp_path / "library.sqlite3"
    path.write_bytes(b"not sqlite")
    with pytest.raises(FileOperationError):
        LibraryStore(path).load()
    assert path.read_bytes() == b"not sqlite"


def test_literal_sql_text(tmp_path, entry):
    store = LibraryStore(tmp_path / "library.sqlite3")
    entry = replace(entry, format_name="'; DROP TABLE entries; --")
    store.save(entry)
    assert store.load() == (entry,)


def test_bulk_removal_rolls_back_on_database_failure(tmp_path, entry):
    path = tmp_path / 'library.sqlite3'
    store = LibraryStore(path)
    other = replace(entry, path=entry.path.with_name('other.mp4'))
    store.save(entry)
    store.save(other)
    with sqlite3.connect(path) as connection:
        connection.execute("""CREATE TRIGGER reject_other BEFORE DELETE ON entries
            WHEN OLD.path LIKE '%other.mp4' BEGIN
            SELECT RAISE(ABORT, 'blocked'); END""")
    connection.close()
    with pytest.raises(FileOperationError):
        store.remove_many((entry.path, other.path))
    assert store.get(entry.path) == entry
    assert store.get(other.path) == other
