from types import SimpleNamespace
from unittest.mock import Mock

from xenon.core.torrent import TorrentStatus
from xenon.core.torrent_lifecycle import TorrentPersistenceService
from xenon.core.torrent_persistence import TorrentStore


def test_checkpoint_lifecycle():
    engine = Mock()
    store = Mock()
    transfer = SimpleNamespace(id="a" * 32, status=TorrentStatus.DOWNLOADING)
    engine.get_all_transfers.return_value = (transfer,)
    engine.take_checkpoint.return_value = b"resume"
    engine.pending_removal_ids.return_value = frozenset()
    service = TorrentPersistenceService(engine, store)
    service.poll()
    engine.request_checkpoint.assert_called_once_with(transfer.id)
    service.poll()
    store.save_resume.assert_called_once_with(transfer.id, b"resume")


def test_shutdown_waits_for_checkpoint():
    engine = Mock()
    store = Mock()
    engine.get_all_transfers.return_value = (SimpleNamespace(id="a" * 32, status=TorrentStatus.PAUSED),)
    engine.take_checkpoint.side_effect = [None, b"resume"]
    engine.pending_removal_ids.return_value = frozenset()
    service = TorrentPersistenceService(engine, store)
    assert not service.prepare_shutdown()
    assert service.prepare_shutdown()
    engine.request_checkpoint.assert_called_once()
    store.save.assert_called_once()


def test_prune_resume(tmp_path):
    store = TorrentStore(tmp_path / "registry.json")
    store.save_resume("a" * 32, b"keep")
    store.save_resume("b" * 32, b"remove")
    store.prune_resume(("a" * 32,))
    assert store.load_resume("a" * 32) == b"keep"
    assert store.load_resume("b" * 32) is None


def test_failed_registry_load_blocks_overwrite():
    import pytest
    from xenon.core.errors import ValidationError, TorrentTransferError

    engine, store = Mock(), Mock()
    engine.get_all_transfers.return_value = ()
    store.load.side_effect = ValidationError("corrupt registry")
    engine.pending_removal_ids.return_value = frozenset()
    service = TorrentPersistenceService(engine, store)
    with pytest.raises(ValidationError):
        service.restore()
    with pytest.raises(TorrentTransferError):
        service.poll()
    store.save.assert_not_called()


def test_resume_write_retried():
    from xenon.core.errors import FileOperationError

    engine, store = Mock(), Mock()
    transfer = SimpleNamespace(id="a" * 32, status=TorrentStatus.DOWNLOADING)
    engine.get_all_transfers.return_value = (transfer,)
    engine.take_checkpoint.return_value = b"resume"
    store.save_resume.side_effect = [FileOperationError("disk error"), None]
    engine.pending_removal_ids.return_value = frozenset()
    service = TorrentPersistenceService(engine, store)
    service.poll()
    service.poll()
    assert service.take_errors()
    service.poll()
    assert store.save_resume.call_count == 2
    store.save_resume.assert_called_with(transfer.id, b"resume")
    engine.take_checkpoint.assert_called_once_with(transfer.id)


def test_late_checkpoint(monkeypatch):
    engine, store = Mock(), Mock()
    transfer = SimpleNamespace(id="a" * 32, status=TorrentStatus.DOWNLOADING)
    engine.get_all_transfers.return_value = (transfer,)
    engine.take_checkpoint.return_value = None
    clock = Mock(return_value=0.0)
    monkeypatch.setattr("xenon.core.torrent_lifecycle.monotonic", clock)
    engine.pending_removal_ids.return_value = frozenset()
    service = TorrentPersistenceService(engine, store, timeout=1.0)
    service.poll()
    clock.return_value = 2.0
    service.poll()
    assert "timed out" in service.take_errors()[0]
    service.poll()
    assert service.take_errors() == ()
    engine.take_checkpoint.return_value = b"late"
    service.poll()
    store.save_resume.assert_called_once_with(transfer.id, b"late")


def test_shutdown_idempotent():
    engine, store = Mock(), Mock()
    engine.get_all_transfers.return_value = ()
    engine.pending_removal_ids.return_value = frozenset()
    service = TorrentPersistenceService(engine, store)
    assert service.prepare_shutdown()
    assert service.prepare_shutdown()
    store.save.assert_called_once_with(())


def test_prune_failure_reported():
    from xenon.core.errors import FileOperationError

    engine, store = Mock(), Mock()
    engine.get_all_transfers.return_value = ()
    store.prune_resume.side_effect = FileOperationError("cleanup failed")
    engine.pending_removal_ids.return_value = frozenset()
    service = TorrentPersistenceService(engine, store)
    service.poll()
    store.save.assert_called_once_with(())
    assert service.take_errors() == ("cleanup failed",)


def test_registry_write_failure_retried():
    import pytest
    from xenon.core.errors import FileOperationError

    engine, store = Mock(), Mock()
    engine.get_all_transfers.return_value = ()
    store.save.side_effect = [FileOperationError("disk error"), None]
    engine.pending_removal_ids.return_value = frozenset()
    service = TorrentPersistenceService(engine, store)
    with pytest.raises(FileOperationError):
        service.poll()
    store.prune_resume.assert_not_called()
    service.poll()
    assert store.save.call_count == 2
    store.prune_resume.assert_called_once_with(())



def test_shutdown_abandons_late_checkpoint(monkeypatch):
    engine, store = Mock(), Mock()
    engine.get_all_transfers.return_value = (SimpleNamespace(id="a" * 32, status=TorrentStatus.PAUSED),)
    engine.pending_removal_ids.return_value = frozenset()
    engine.take_checkpoint.return_value = None
    clock = Mock(return_value=0.0)
    monkeypatch.setattr("xenon.core.torrent_lifecycle.monotonic", clock)
    service = TorrentPersistenceService(engine, store, timeout=1.0)
    assert not service.prepare_shutdown()
    clock.return_value = 2.0
    assert service.prepare_shutdown()
    engine.abandon_checkpoints.assert_called_once()
    assert service.take_errors()


def test_registration_saves_metadata_before_registry():
    from unittest.mock import call

    engine, store = Mock(), Mock()
    transfer = SimpleNamespace(
        id="a" * 32,
        status=TorrentStatus.QUEUED,
    )

    engine.export_metadata.return_value = b"metadata"
    engine.get_all_transfers.return_value = (transfer,)

    service = TorrentPersistenceService(engine, store)
    service.save_registration(transfer.id)

    engine.export_metadata.assert_called_once_with(transfer.id)

    assert store.method_calls == [
        call.save_resume(transfer.id, b"metadata"),
        call.save((transfer,)),
        call.prune_resume((transfer.id,)),
    ]
