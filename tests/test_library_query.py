from pathlib import Path
from unittest.mock import Mock

import pytest

from xenon.core.errors import ValidationError
from xenon.core.library import (
    LibraryAvailability, LibraryEntry, LibraryMediaType, LibraryQuery, LibrarySort,
)
from xenon.core.library_persistence import LibraryStore
from xenon.services.library import LibraryService


@pytest.fixture
def inventory(tmp_path):
    store = LibraryStore(tmp_path / 'library.sqlite3')
    video = LibraryEntry(Path(r'C:\Z\Alpha%.mp4'), 30, 3, 4, video_codec='H264')
    audio = LibraryEntry(Path(r'C:\A\Beta.mp3'), 20, 2, 2, audio_codec='mp3', missing=True)
    unknown = LibraryEntry(Path(r'C:\B\Gamma.bin'), 10, 1)
    for entry in (video, audio, unknown):
        store.save(entry)
    return store, video, audio, unknown


def test_literal_search(inventory):
    store, video, _, _ = inventory
    assert store.query(LibraryQuery(search='%')) == (video,)
    assert store.query(LibraryQuery(search='h264')) == (video,)
    assert store.query(LibraryQuery(search="' OR 1=1 --")) == ()


@pytest.mark.parametrize('kind,index', [(LibraryMediaType.VIDEO, 1),
    (LibraryMediaType.AUDIO, 2), (LibraryMediaType.UNKNOWN, 3)])
def test_media_type(inventory, kind, index):
    assert inventory[0].query(LibraryQuery(media_type=kind)) == (inventory[index],)


def test_availability(inventory):
    store, video, audio, unknown = inventory
    assert store.query(LibraryQuery(availability=LibraryAvailability.MISSING)) == (audio,)
    assert store.query(LibraryQuery(availability=LibraryAvailability.AVAILABLE)) == (video, unknown)


@pytest.mark.parametrize('sort,expected', [(LibrarySort.NAME, (1,2,3)),
    (LibrarySort.PATH, (2,3,1)), (LibrarySort.SIZE, (3,2,1)),
    (LibrarySort.MODIFIED, (3,2,1)), (LibrarySort.DURATION, (2,1,3))])
def test_sort(inventory, sort, expected):
    assert inventory[0].query(LibraryQuery(sort=sort)) == tuple(inventory[i] for i in expected)


def test_descending_duration(inventory):
    store, video, audio, unknown = inventory
    assert store.query(LibraryQuery(sort=LibrarySort.DURATION, descending=True)) == (video, audio, unknown)


def test_statistics(inventory):
    stats = inventory[0].statistics()
    assert (stats.total, stats.available, stats.missing, stats.total_bytes) == (3,2,1,60)


def test_bulk_remove(inventory):
    store, video, audio, unknown = inventory
    with pytest.raises(ValidationError):
        store.remove_many((video.path, Path('relative')))
    assert store.statistics().total == 3
    assert store.remove_many((video.path, video.path, audio.path)) == 2
    assert store.load() == (unknown,)


def test_service_removal_lock(inventory):
    store, video, _, _ = inventory
    service = LibraryService(store, Mock(), Mock())
    with service._lock:
        with pytest.raises(ValidationError, match='active'):
            service.remove((video.path,))
    assert service.remove((video.path,)) == 1


def test_invalid_query(inventory):
    with pytest.raises(ValidationError):
        inventory[0].query(LibraryQuery(sort='size'))
