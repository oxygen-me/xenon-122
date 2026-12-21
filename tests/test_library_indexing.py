from threading import Event
from unittest.mock import Mock

import pytest

from xenon.core.errors import FileOperationError, MediaProbeError, OperationCancelledError
from xenon.core.library_persistence import LibraryStore
from xenon.core.media import MediaFormat, MediaInfo
from xenon.core.workers import TaskContext
from xenon.services.library import LibraryService


@pytest.fixture
def indexing(tmp_path):
    store = LibraryStore(tmp_path / 'library.sqlite3')
    probe = Mock()
    probe.probe.return_value = MediaInfo(MediaFormat('example', duration=1.0), ())
    manager = Mock()
    service = LibraryService(store, probe, manager)
    context = TaskContext(Event(), Mock())
    return service, store, probe, manager, context


def test_recursive_import(tmp_path, indexing):
    service, store, probe, _, context = indexing
    folder = tmp_path / 'media'
    folder.mkdir()
    nested = folder / 'nested'
    nested.mkdir()
    media = nested / 'example.MP4'
    media.write_bytes(b'media')
    (folder / 'notes.txt').write_text('notes')
    result = service._import(context, (folder, media))
    assert result.indexed == 1
    assert not result.failures
    assert store.get(media).size == 5
    assert probe.probe.call_count == 1


def test_explicit_unknown_extension(tmp_path, indexing):
    service, store, _, _, context = indexing
    path = tmp_path / 'media.custom'
    path.write_bytes(b'media')
    assert service._import(context, (path,)).indexed == 1
    assert store.get(path) is not None


def test_unchanged_and_modified(tmp_path, indexing):
    service, store, probe, _, context = indexing
    path = tmp_path / 'example.mp4'
    path.write_bytes(b'a')
    service._import(context, (path,))
    assert service._import(context, (path,)).skipped == 1
    path.write_bytes(b'changed')
    assert service._refresh(context).indexed == 1
    assert store.get(path).size == 7
    assert probe.probe.call_count == 2


def test_missing_and_returned(tmp_path, indexing):
    service, store, _, _, context = indexing
    path = tmp_path / 'example.mp4'
    path.write_bytes(b'a')
    service._import(context, (path,))
    path.unlink()
    assert service._refresh(context).missing == 1
    assert store.get(path).missing
    path.write_bytes(b'new')
    assert service._refresh(context).indexed == 1
    assert not store.get(path).missing


def test_failed_reindex_preserves_record(tmp_path, indexing):
    service, store, probe, _, context = indexing
    path = tmp_path / 'example.mp4'
    path.write_bytes(b'a')
    service._import(context, (path,))
    old = store.get(path)
    path.write_bytes(b'changed')
    probe.probe.side_effect = MediaProbeError('failed')
    assert len(service._refresh(context).failures) == 1
    assert store.get(path) == old


def test_cancel_before_import(tmp_path, indexing):
    service, store, probe, _, _ = indexing
    event = Event()
    event.set()
    with pytest.raises(OperationCancelledError):
        service._import(TaskContext(event, Mock()), (tmp_path,))
    assert store.load() == ()
    probe.probe.assert_not_called()


def test_submit(tmp_path, indexing):
    service, _, _, manager, _ = indexing
    assert service.submit_import((tmp_path,)) is manager.submit.return_value
    manager.submit.assert_called_once_with('Import media', service._import, (tmp_path,))


def test_changed_during_probe(tmp_path, indexing):
    service, store, probe, _, context = indexing
    path = tmp_path / 'example.mp4'
    path.write_bytes(b'a')
    def change(*args, **kwargs):
        path.write_bytes(b'changed')
        return MediaInfo(MediaFormat('example'), ())
    probe.probe.side_effect = change
    assert len(service._import(context, (path,)).failures) == 1
    assert store.get(path) is None


def test_cancel_during_second_probe(tmp_path, indexing):
    service, store, probe, _, _ = indexing
    first = tmp_path / 'first.mp4'
    second = tmp_path / 'second.mp4'
    first.touch()
    second.touch()
    event = Event()
    context = TaskContext(event, Mock())
    info = probe.probe.return_value

    def inspect(path, **kwargs):
        if path == second:
            event.set()
        return info

    probe.probe.side_effect = inspect
    with pytest.raises(OperationCancelledError):
        service._import(context, (first, second))
    assert store.get(first) is not None
    assert store.get(second) is None
    assert service._lock.acquire(blocking=False)
    service._lock.release()


def test_storage_failure_aborts_indexing(tmp_path, indexing, monkeypatch):
    service, store, probe, _, context = indexing
    first = tmp_path / 'first.mp4'
    second = tmp_path / 'second.mp4'
    first.touch()
    second.touch()
    monkeypatch.setattr(store, 'save', Mock(side_effect=FileOperationError('storage failed')))
    with pytest.raises(FileOperationError, match='storage failed'):
        service._import(context, (first, second))
    assert probe.probe.call_count == 1
    assert service._lock.acquire(blocking=False)
    service._lock.release()
