"""Tests for native torrent session ownership."""

from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

import pytest

from dataclasses import replace
from pathlib import Path

import libtorrent as lt

from xenon.core.errors import (
    TorrentMetadataError,
    TorrentTransferError,
    ValidationError,
    TorrentSessionError
)
from xenon.core.torrent import (
    TorrentRequest,
    TorrentSource,
    TorrentSourceType,
    TorrentStatus,
)

from xenon.engines.torrent import TorrentEngine


@pytest.fixture
def engine():
    instance = TorrentEngine()

    yield instance

    instance.close()


def test_initial_state(engine):
    assert not engine.is_initialized
    assert not engine.is_closed


def test_native_initialization(engine):
    engine.initialize()

    assert engine.is_initialized
    assert not engine.is_closed


def test_initialization_is_idempotent(engine):
    with patch(
        "xenon.engines.torrent.lt.session"
    ) as constructor:
        engine.initialize()
        engine.initialize()

        constructor.assert_called_once()


def test_close_initialized_engine(engine):
    engine.initialize()
    engine.close()

    assert engine.is_closed
    assert not engine.is_initialized


def test_close_uninitialized_engine(engine):
    engine.close()

    assert engine.is_closed
    assert not engine.is_initialized


def test_close_is_idempotent(engine):
    engine.initialize()

    engine.close()
    engine.close()

    assert engine.is_closed


def test_closed_engine_cannot_initialize(engine):
    engine.close()

    with pytest.raises(
        TorrentSessionError,
        match="closed",
    ):
        engine.initialize()


def test_initialization_failure(engine):
    with patch(
        "xenon.engines.torrent.lt.session",
        side_effect=RuntimeError("Native failure"),
    ):
        with pytest.raises(TorrentSessionError):
            engine.initialize()

    assert not engine.is_initialized
    assert not engine.is_closed


def test_initialization_retry(engine):
    with patch(
        "xenon.engines.torrent.lt.session",
        side_effect=RuntimeError("Native failure"),
    ):
        with pytest.raises(TorrentSessionError):
            engine.initialize()

    engine.initialize()

    assert engine.is_initialized


@pytest.mark.parametrize(
    "method",
    ["initialize", "close"],
)
def test_cross_thread_operation_rejected(
    engine,
    method,
):
    with ThreadPoolExecutor(max_workers=1) as executor:
        future = executor.submit(
            getattr(engine, method)
        )

        with pytest.raises(
            TorrentSessionError,
            match="owning thread",
        ):
            future.result(timeout=5)

    assert not engine.is_initialized
    assert not engine.is_closed


def test_native_session_repeated_lifecycle():
    for _ in range(5):
        engine = TorrentEngine()

        try:
            engine.initialize()

            assert engine.is_initialized

        finally:
            engine.close()

        assert engine.is_closed


def create_torrent_file(
    path: Path,
    *,
    name: str = "example.bin",
    piece_hash: bytes = b"\x01" * 20,
) -> Path:
    metadata = {
        b"info": {
            b"name": name.encode("utf-8"),
            b"length": 4,
            b"piece length": 16384,
            b"pieces": piece_hash,
        },
    }

    path.write_bytes(lt.bencode(metadata))

    return path


@pytest.fixture
def torrent_request(tmp_path):
    source = create_torrent_file(
        tmp_path / "example.torrent"
    )

    destination = tmp_path / "downloads"
    destination.mkdir()

    return TorrentRequest(
        source=TorrentSource(
            TorrentSourceType.FILE,
            source,
        ),
        destination=destination,
    )


def test_register_transfer(engine, torrent_request):
    transfer = engine.register(torrent_request)

    assert transfer.id
    assert transfer.request == torrent_request
    assert transfer.status is TorrentStatus.QUEUED
    assert transfer.metadata.name == "example.bin"
    assert transfer.metadata.total_size == 4
    assert transfer.error is None


def test_registration_does_not_initialize_session(
    engine,
    torrent_request,
):
    engine.register(torrent_request)

    assert not engine.is_initialized


def test_registration_does_not_create_payload(
    engine,
    torrent_request,
):
    engine.register(torrent_request)

    assert list(
        torrent_request.destination.iterdir()
    ) == []


def test_get_transfer(engine, torrent_request):
    transfer = engine.register(torrent_request)

    assert engine.get_transfer(transfer.id) == transfer


def test_unknown_transfer(engine):
    assert engine.get_transfer("unknown") is None


def test_empty_registry(engine):
    assert engine.get_all_transfers() == ()


def test_get_all_transfers(engine, torrent_request):
    transfer = engine.register(torrent_request)

    assert engine.get_all_transfers() == (transfer,)


def test_register_closed_engine(
    engine,
    torrent_request,
):
    engine.close()

    with pytest.raises(TorrentSessionError):
        engine.register(torrent_request)


def test_missing_torrent_file(
    engine,
    torrent_request,
    tmp_path,
):
    request = replace(
        torrent_request,
        source=TorrentSource(
            TorrentSourceType.FILE,
            tmp_path / "missing.torrent",
        ),
    )

    with pytest.raises(TorrentMetadataError):
        engine.register(request)

    assert engine.get_all_transfers() == ()


def test_invalid_torrent_file(
    engine,
    torrent_request,
    tmp_path,
):
    source = tmp_path / "invalid.torrent"
    source.write_bytes(b"invalid metadata")

    request = replace(
        torrent_request,
        source=TorrentSource(
            TorrentSourceType.FILE,
            source,
        ),
    )

    with pytest.raises(TorrentMetadataError):
        engine.register(request)

    assert engine.get_all_transfers() == ()


def test_invalid_file_selection(
    engine,
    torrent_request,
):
    request = replace(
        torrent_request,
        selected_file_indices=(1,),
    )

    with pytest.raises(ValidationError):
        engine.register(request)

    assert engine.get_all_transfers() == ()


def test_existing_payload_rejected(
    engine,
    torrent_request,
):
    output = (
        torrent_request.destination / "example.bin"
    )

    output.write_bytes(b"existing")

    with pytest.raises(ValidationError):
        engine.register(torrent_request)

    assert output.read_bytes() == b"existing"
    assert engine.get_all_transfers() == ()


def test_magnet_not_supported_yet(
    engine,
    torrent_request,
):
    request = replace(
        torrent_request,
        source=TorrentSource(
            TorrentSourceType.MAGNET,
            f"magnet:?xt=urn:btih:{'a' * 40}",
        ),
    )

    with pytest.raises(
        ValidationError,
        match="Only local torrent files",
    ):
        engine.register(request)


def test_duplicate_registration(
    engine,
    torrent_request,
):
    transfer = engine.register(torrent_request)

    with pytest.raises(
        TorrentTransferError,
        match="already registered",
    ):
        engine.register(torrent_request)

    assert engine.get_all_transfers() == (transfer,)


def test_duplicate_with_different_destination(
    engine,
    torrent_request,
    tmp_path,
):
    engine.register(torrent_request)

    destination = tmp_path / "other"
    destination.mkdir()

    request = replace(
        torrent_request,
        destination=destination,
    )

    with pytest.raises(
        TorrentTransferError,
        match="already registered",
    ):
        engine.register(request)


@pytest.mark.parametrize(
    "filename",
    [
        "example.bin",
        "EXAMPLE.BIN",
    ],
)
def test_destination_reservation_conflict(
    engine,
    torrent_request,
    tmp_path,
    filename,
):
    first = engine.register(torrent_request)

    source = create_torrent_file(
        tmp_path / "second.torrent",
        name=filename,
        piece_hash=b"\x02" * 20,
    )

    request = replace(
        torrent_request,
        source=TorrentSource(
            TorrentSourceType.FILE,
            source,
        ),
    )

    with pytest.raises(
        TorrentTransferError,
        match="destination conflicts",
    ):
        engine.register(request)

    assert engine.get_all_transfers() == (first,)


def test_distinct_payloads_allowed(
    engine,
    torrent_request,
    tmp_path,
):
    first = engine.register(torrent_request)

    source = create_torrent_file(
        tmp_path / "second.torrent",
        name="second.bin",
        piece_hash=b"\x02" * 20,
    )

    request = replace(
        torrent_request,
        source=TorrentSource(
            TorrentSourceType.FILE,
            source,
        ),
    )

    second = engine.register(request)

    assert first.id != second.id

    assert engine.get_all_transfers() == (
        first,
        second,
    )


def test_remove_transfer(engine, torrent_request):
    transfer = engine.register(torrent_request)

    engine.remove(transfer.id)

    assert engine.get_transfer(transfer.id) is None
    assert engine.get_all_transfers() == ()


def test_remove_unknown_transfer(engine):
    with pytest.raises(TorrentTransferError):
        engine.remove("unknown")


def test_remove_preserves_files(
    engine,
    torrent_request,
):
    transfer = engine.register(torrent_request)

    output = (
        torrent_request.destination / "example.bin"
    )

    output.write_bytes(b"existing")

    engine.remove(transfer.id)

    assert output.read_bytes() == b"existing"


def test_reregister_after_removal(
    engine,
    torrent_request,
):
    first = engine.register(torrent_request)

    engine.remove(first.id)

    second = engine.register(torrent_request)

    assert first.id != second.id
    assert engine.get_all_transfers() == (second,)


def test_close_clears_registry(
    engine,
    torrent_request,
):
    engine.register(torrent_request)

    engine.close()

    assert engine.get_all_transfers() == ()


def test_remove_closed_engine(engine):
    engine.close()

    with pytest.raises(TorrentSessionError):
        engine.remove("unknown")


def test_register_cross_thread_rejected(
    engine,
    torrent_request,
):
    with ThreadPoolExecutor(max_workers=1) as executor:
        future = executor.submit(
            engine.register,
            torrent_request,
        )

        with pytest.raises(
            TorrentSessionError,
            match="owning thread",
        ):
            future.result(timeout=5)

    assert engine.get_all_transfers() == ()

def test_start_native(engine, torrent_request):
    transfer = engine.register(torrent_request)
    started = engine.start(transfer.id)
    assert started.status is TorrentStatus.CHECKING_FILES
    assert started.progress.total_bytes == 4
    assert engine.is_initialized
    assert engine.get_transfer(transfer.id) == started


def test_start_revalidates_destination(engine, torrent_request):
    transfer = engine.register(torrent_request)
    output = torrent_request.destination / "example.bin"
    output.write_bytes(b"existing")
    with pytest.raises(ValidationError):
        engine.start(transfer.id)
    assert engine.get_transfer(transfer.id) == transfer
    assert output.read_bytes() == b"existing"


def test_pause_resume_native(engine, torrent_request):
    transfer = engine.register(torrent_request)
    engine.start(transfer.id)
    assert engine.pause(transfer.id).status is TorrentStatus.PAUSED
    assert engine.resume(transfer.id).status is TorrentStatus.CHECKING_FILES


def test_cancel_queued(engine, torrent_request):
    transfer = engine.register(torrent_request)
    engine.cancel(transfer.id)
    assert engine.get_transfer(transfer.id).status is TorrentStatus.CANCELLED
    assert not engine.is_initialized


@pytest.mark.parametrize("method", ["pause", "resume"])
def test_invalid_queued_operation(engine, torrent_request, method):
    transfer = engine.register(torrent_request)
    with pytest.raises(TorrentTransferError):
        getattr(engine, method)(transfer.id)
    assert engine.get_transfer(transfer.id) == transfer


def test_start_twice(engine, torrent_request):
    transfer = engine.register(torrent_request)
    engine.start(transfer.id)
    with pytest.raises(TorrentTransferError):
        engine.start(transfer.id)


@pytest.mark.parametrize("method", ["cancel", "remove"])
def test_native_removal_acknowledgement(engine, torrent_request, method):
    from time import monotonic, sleep

    transfer = engine.register(torrent_request)
    engine.start(transfer.id)
    getattr(engine, method)(transfer.id)
    with pytest.raises(TorrentTransferError, match="pending"):
        engine.start(transfer.id)
    deadline = monotonic() + 5
    while monotonic() < deadline:
        engine.poll()
        current = engine.get_transfer(transfer.id)
        if current is None or current.status is TorrentStatus.CANCELLED:
            break
        sleep(0.01)
    current = engine.get_transfer(transfer.id)
    if method == "remove":
        assert current is None
    else:
        assert current.status is TorrentStatus.CANCELLED


def test_native_add_failure(engine, torrent_request):
    transfer = engine.register(torrent_request)
    with patch("xenon.engines.torrent.lt.session") as constructor:
        constructor.return_value.add_torrent.side_effect = RuntimeError("failure")
        with pytest.raises(TorrentTransferError, match="add native"):
            engine.start(transfer.id)
    assert engine.get_transfer(transfer.id) == transfer


def test_selected_file_priorities(engine, torrent_request, tmp_path):
    source = tmp_path / "multi.torrent"
    source.write_bytes(lt.bencode({b"info": {
        b"name": b"multi", b"piece length": 16384,
        b"pieces": b"\x01" * 20,
        b"files": [{b"length": 4, b"path": [b"a.bin"]},
                   {b"length": 4, b"path": [b"b.bin"]}],
    }}))
    request = replace(torrent_request, source=TorrentSource(TorrentSourceType.FILE, source),
                      selected_file_indices=(1,))
    transfer = engine.register(request)
    with patch("xenon.engines.torrent.lt.session") as constructor:
        engine.start(transfer.id)
        params = constructor.return_value.add_torrent.call_args.args[0]
        assert list(params.file_priorities) == [0, 4]
    assert transfer.progress.total_bytes == 4


def test_experimental_magnet_registration(torrent_request):
    request = replace(torrent_request, source=TorrentSource(
        TorrentSourceType.MAGNET, "magnet:?xt=urn:btih:" + "a" * 40))
    engine = TorrentEngine(experimental_magnets=True)
    try:
        with patch("xenon.engines.torrent.lt.session") as constructor:
            transfer = engine.register(request)
            params = constructor.return_value.add_torrent.call_args.args[0]
            assert transfer.metadata is None
            assert transfer.identity.v1 == "a" * 40
            assert transfer.status is TorrentStatus.FETCHING_METADATA
            assert params.flags & lt.torrent_flags.upload_mode
            assert params.flags & lt.torrent_flags.default_dont_download
            assert Path(params.save_path) != request.destination
            assert list(request.destination.iterdir()) == []
            with pytest.raises(TorrentTransferError, match="already registered"):
                engine.register(request)
            with pytest.raises(TorrentTransferError):
                engine.start(transfer.id)
    finally:
        engine.close()


def test_conflicting_magnet_hashes(engine, torrent_request):
    request = replace(torrent_request, source=TorrentSource(
        TorrentSourceType.MAGNET,
        "magnet:?xt=urn:btih:" + "a" * 40 + "&xt=urn:btih:" + "b" * 40))
    with pytest.raises(ValidationError, match="Conflicting"):
        engine.register(request)


@pytest.fixture
def magnet_engine():
    instance = TorrentEngine(experimental_magnets=True)
    try:
        yield instance
    finally:
        instance.close()


def wait_for_magnet(engine, transfer_id, expected, timeout=15):
    from time import monotonic, sleep

    deadline = monotonic() + timeout
    while monotonic() < deadline:
        engine.poll()
        current = engine.get_transfer(transfer_id)
        if current is None or current.status is not TorrentStatus.FETCHING_METADATA:
            assert current is not None
            assert current.status is expected, current.error
            return current
        sleep(0.02)
    pytest.fail("Metadata acquisition did not reach the expected state.")


def magnet_request_for(request, info):
    return replace(request, source=TorrentSource(
        TorrentSourceType.MAGNET,
        "magnet:?xt=urn:btih:" + str(info.info_hashes().v1),
    ))


@pytest.mark.parametrize("conflict", [False, True])
def test_loopback_metadata(magnet_engine, torrent_request, tmp_path, conflict):
    from hashlib import sha1
    from time import monotonic, sleep

    payload = b"test"
    source = create_torrent_file(tmp_path / "seed.torrent", piece_hash=sha1(payload).digest())
    info = lt.torrent_info(str(source))
    seed_dir = tmp_path / "seed"
    seed_dir.mkdir()
    (seed_dir / "example.bin").write_bytes(payload)
    settings = {
        "listen_interfaces": "127.0.0.1:0",
        "enable_dht": False, "enable_lsd": False,
        "enable_upnp": False, "enable_natpmp": False,
    }
    seed = lt.session(settings)
    try:
        params = lt.add_torrent_params()
        params.ti = info
        params.save_path = str(seed_dir)
        params.flags = ((params.flags | lt.torrent_flags.seed_mode)
                        & ~lt.torrent_flags.paused & ~lt.torrent_flags.auto_managed)
        seed_handle = seed.add_torrent(params)
        deadline = monotonic() + 5
        while not seed.listen_port() and monotonic() < deadline:
            sleep(0.02)
        assert seed.listen_port()
        magnet_engine.initialize()
        magnet_engine._session.apply_settings(settings)
        request = magnet_request_for(torrent_request, info)
        transfer = magnet_engine.register(request)
        staging = Path(magnet_engine._magnet_dirs[transfer.id].name)
        if conflict:
            (request.destination / "example.bin").write_bytes(b"existing")
        magnet_engine._handles[transfer.id].connect_peer(("127.0.0.1", seed.listen_port()))
        deadline = monotonic() + 20
        while monotonic() < deadline:
            assert not any(p.is_file() for p in staging.rglob("*"))
            magnet_engine.poll()
            current = magnet_engine.get_transfer(transfer.id)
            if current.status is not TorrentStatus.FETCHING_METADATA:
                break
            sleep(0.02)
        assert current.status is (TorrentStatus.FAILED if conflict else TorrentStatus.QUEUED), current.error
        assert not staging.exists()
        assert transfer.id not in magnet_engine._handles
        if conflict:
            assert (request.destination / "example.bin").read_bytes() == b"existing"
            magnet_engine.remove(transfer.id)
        else:
            assert current.metadata.identity == transfer.identity
            assert current.progress.total_bytes == len(payload)
            assert list(request.destination.iterdir()) == []
            assert magnet_engine.start(transfer.id).status is TorrentStatus.CHECKING_FILES
    finally:
        magnet_engine.close()
        seed = None


@pytest.mark.parametrize("action", ["timeout", "cancel"])
def test_magnet_acquisition_cleanup(magnet_engine, torrent_request, action):
    info = lt.torrent_info(str(torrent_request.source.value))
    transfer = magnet_engine.register(magnet_request_for(torrent_request, info))
    staging = Path(magnet_engine._magnet_dirs[transfer.id].name)
    if action == "timeout":
        magnet_engine._magnet_deadlines[transfer.id] = 0.0
        expected = TorrentStatus.FAILED
    else:
        magnet_engine.cancel(transfer.id)
        expected = TorrentStatus.CANCELLED
    current = wait_for_magnet(magnet_engine, transfer.id, expected)
    if action == "timeout":
        assert "timed out" in current.error
    assert not staging.exists()
    assert list(torrent_request.destination.iterdir()) == []
    magnet_engine.remove(transfer.id)
    assert magnet_engine.get_transfer(transfer.id) is None


@pytest.mark.parametrize(("native_state", "expected"), [
    ("checking_files", TorrentStatus.CHECKING_FILES),
    ("checking_resume_data", TorrentStatus.CHECKING_FILES),
    ("downloading", TorrentStatus.DOWNLOADING),
    ("finished", TorrentStatus.COMPLETED),
    ("seeding", TorrentStatus.SEEDING),
])
def test_poll_native_progress(engine, torrent_request, native_state, expected):
    from types import SimpleNamespace
    from unittest.mock import Mock

    transfer = engine.register(torrent_request)
    with patch("xenon.engines.torrent.lt.session") as constructor:
        engine.start(transfer.id)
        handle = constructor.return_value.add_torrent.return_value
        handle.status.return_value = SimpleNamespace(
            state=getattr(lt.torrent_status.states, native_state),
            errc=Mock(value=Mock(return_value=0)),
            total_wanted_done=3, all_time_upload=9,
            download_payload_rate=12, upload_payload_rate=5,
            num_peers=2, num_seeds=1,
        )
        constructor.return_value.pop_alerts.return_value = []
        engine.poll()
        current = engine.get_transfer(transfer.id)
        assert current.status is expected
        assert current.progress.downloaded_bytes == 3
        assert current.progress.total_bytes == 4
        assert current.progress.uploaded_bytes == 9
        assert current.progress.download_rate == 12
        assert current.progress.upload_rate == 5
        assert current.progress.peer_count == 2
        assert current.progress.seed_count == 1
        engine.pause(transfer.id)
        engine.poll()
        current = engine.get_transfer(transfer.id)
        assert current.status is TorrentStatus.PAUSED
        assert current.progress.download_rate == 0
        assert current.progress.upload_rate == 0


def test_poll_native_status_failure(engine, torrent_request):
    transfer = engine.register(torrent_request)
    with patch("xenon.engines.torrent.lt.session") as constructor:
        engine.start(transfer.id)
        handle = constructor.return_value.add_torrent.return_value
        handle.status.side_effect = RuntimeError("status failure")
        constructor.return_value.pop_alerts.return_value = []
        engine.poll()
        current = engine.get_transfer(transfer.id)
        assert current.status is TorrentStatus.FAILED
        assert current.error == "status failure"
        handle.pause.assert_called_once()
        assert transfer.id in engine._handles


def test_close_cleanup_retry(magnet_engine, torrent_request):
    info = lt.torrent_info(str(torrent_request.source.value))
    transfer = magnet_engine.register(magnet_request_for(torrent_request, info))
    directory = magnet_engine._magnet_dirs[transfer.id]
    with patch.object(directory, "cleanup", side_effect=PermissionError("busy")):
        with pytest.raises(TorrentSessionError, match="retry close"):
            magnet_engine.close()
        assert not magnet_engine.is_initialized
        with pytest.raises(TorrentSessionError):
            magnet_engine.initialize()
    magnet_engine.close()
    assert magnet_engine.is_closed
    assert not Path(directory.name).exists()


def test_restore_local_transfer(engine, torrent_request):
    original = engine.register(torrent_request)
    engine.remove(original.id)
    output = torrent_request.destination / "example.bin"
    output.write_bytes(b"te")
    restored = engine.restore(replace(original, status=TorrentStatus.DOWNLOADING))
    assert restored.id == original.id
    assert restored.status is TorrentStatus.QUEUED
    assert not engine.is_initialized
    assert output.read_bytes() == b"te"
    assert engine.start(restored.id).status is TorrentStatus.CHECKING_FILES


def test_restore_changed_metadata(engine, torrent_request):
    original = engine.register(torrent_request)
    engine.remove(original.id)
    create_torrent_file(torrent_request.source.value, piece_hash=b"\x02" * 20)
    with pytest.raises(ValidationError, match="metadata mismatch"):
        engine.restore(original)
    assert engine.get_all_transfers() == ()


def test_restore_corrupt_resume_fallback(engine, torrent_request):
    original = engine.register(torrent_request)
    engine.remove(original.id)
    assert engine.restore(original, b"invalid").id == original.id


def test_native_checkpoint_roundtrip(engine, torrent_request):
    from time import monotonic, sleep

    original = engine.register(torrent_request)
    engine.start(original.id)
    engine.request_checkpoint(original.id)
    deadline = monotonic() + 10
    data = None
    while monotonic() < deadline:
        engine.poll()
        data = engine.take_checkpoint(original.id)
        if data is not None:
            break
        sleep(0.01)
    assert data is not None
    engine.close()
    torrent_request.source.value.unlink()
    recovered = TorrentEngine()
    try:
        restored = recovered.restore(original, data)
        assert restored.id == original.id
        assert not recovered.is_initialized
        assert recovered.start(restored.id).status is TorrentStatus.CHECKING_FILES
    finally:
        recovered.close()


def test_discovery_opt_in():
    instance = TorrentEngine(peer_discovery=True)
    try:
        with patch("xenon.engines.torrent.lt.session") as constructor:
            instance.initialize()
            settings = constructor.call_args.args[0]
            assert settings["enable_dht"]
            assert not settings["enable_upnp"]
            assert not settings["enable_natpmp"]
    finally:
        instance.close()


@pytest.mark.parametrize("timeout", [0, -1, float("nan"), float("inf")])
def test_invalid_metadata_timeout(timeout):
    with pytest.raises(ValueError):
        TorrentEngine(metadata_timeout=timeout)


def test_queued_selection(engine, torrent_request):
    transfer = engine.register(torrent_request)
    updated = engine.select_files(transfer.id, (0,))
    assert updated.request.selected_file_indices == (0,)
    assert updated.progress.total_bytes == 4
    with pytest.raises(ValidationError):
        engine.select_files(transfer.id, (1,))
    assert engine.get_transfer(transfer.id) == updated
    assert not engine.is_initialized
    engine.cancel(transfer.id)
    with pytest.raises(TorrentTransferError):
        engine.select_files(transfer.id, None)


def test_interrupted_magnet_recovery(torrent_request, tmp_path):
    from xenon.core.torrent_lifecycle import TorrentPersistenceService
    from xenon.core.torrent_persistence import TorrentStore

    original = TorrentEngine(experimental_magnets=True)
    recovered = TorrentEngine(experimental_magnets=True)
    store = TorrentStore(tmp_path / "registry.json")
    try:
        info = lt.torrent_info(str(torrent_request.source.value))
        request = replace(torrent_request, source=TorrentSource(
            TorrentSourceType.MAGNET, "magnet:?xt=urn:btih:" + str(info.info_hashes().v1)))
        transfer = original.register(request)
        TorrentPersistenceService(original, store).save_registration(transfer.id)
        assert store.load_resume(transfer.id) is None
        original.close()
        TorrentPersistenceService(recovered, store).restore()
        restored = recovered.get_transfer(transfer.id)
        assert restored.status is TorrentStatus.FAILED
        assert "Interrupted metadata acquisition" in restored.error
        assert not recovered.is_initialized
    finally:
        original.close()
        recovered.close()


def test_start_blocked_on_persistence_failure():
    from unittest.mock import Mock
    from xenon.core.errors import FileOperationError
    from xenon.services.torrent import TorrentService

    engine, persistence = Mock(), Mock()
    service = TorrentService(engine, persistence)
    persistence.save_registration.side_effect = FileOperationError("disk error")
    with pytest.raises(FileOperationError):
        service.action("start", "a" * 32)
    engine.start.assert_not_called()


@pytest.mark.parametrize("resume_state", ["valid", "missing", "corrupt"])
def test_acquired_magnet_registry_roundtrip(torrent_request, tmp_path, resume_state):
    from hashlib import sha1
    from time import monotonic, sleep
    from xenon.core.torrent_lifecycle import TorrentPersistenceService
    from xenon.core.torrent_persistence import TorrentStore
    from xenon.services.torrent import TorrentService

    source = tmp_path / "multi.torrent"
    source.write_bytes(lt.bencode({b"info": {
        b"name": b"multi", b"piece length": 16384,
        b"pieces": sha1(b"testdata").digest(),
        b"files": [{b"length": 4, b"path": [b"a.bin"]},
                   {b"length": 4, b"path": [b"b.bin"]}],
    }}))
    info = lt.torrent_info(str(source))
    seed_dir = tmp_path / "seed"
    (seed_dir / "multi").mkdir(parents=True)
    (seed_dir / "multi" / "a.bin").write_bytes(b"test")
    (seed_dir / "multi" / "b.bin").write_bytes(b"data")
    settings = {
        "listen_interfaces": "127.0.0.1:0",
        "enable_dht": False, "enable_lsd": False,
        "enable_upnp": False, "enable_natpmp": False,
    }
    seed = lt.session(settings)
    original = TorrentEngine(experimental_magnets=True)
    recovered = TorrentEngine(experimental_magnets=True)
    store = TorrentStore(tmp_path / "registry.json")
    try:
        params = lt.add_torrent_params()
        params.ti = info
        params.save_path = str(seed_dir)
        params.flags = ((params.flags | lt.torrent_flags.seed_mode)
                        & ~lt.torrent_flags.paused & ~lt.torrent_flags.auto_managed)
        seed.add_torrent(params)
        deadline = monotonic() + 5
        while not seed.listen_port() and monotonic() < deadline:
            sleep(0.02)
        assert seed.listen_port()
        original.initialize()
        original._session.apply_settings(settings)
        service = TorrentService(original, TorrentPersistenceService(original, store))
        request = magnet_request_for(torrent_request, info)
        transfer = service.register(request)
        original._handles[transfer.id].connect_peer(("127.0.0.1", seed.listen_port()))
        deadline = monotonic() + 20
        while monotonic() < deadline:
            service.poll()
            current = original.get_transfer(transfer.id)
            if current.status is not TorrentStatus.FETCHING_METADATA:
                break
            sleep(0.02)
        assert current.status is TorrentStatus.QUEUED, current.error
        assert store.load_resume(transfer.id) is not None
        selected = service.select_files(transfer.id, (1,))
        assert selected.progress.total_bytes == 4
        assert store.load() == (selected,)
        assert service.close()
        source.unlink()
        if resume_state == "missing":
            store.prune_resume(())
        elif resume_state == "corrupt":
            store.save_resume(transfer.id, b"invalid resume data")
        persistence = TorrentPersistenceService(recovered, store)
        persistence.restore()
        restored = recovered.get_transfer(transfer.id)
        assert restored.request == selected.request
        assert restored.metadata == selected.metadata
        assert restored.progress.total_bytes == 4
        assert not recovered.is_initialized
        assert list(request.destination.iterdir()) == []
        if resume_state == "valid":
            assert restored.status is TorrentStatus.QUEUED
            assert persistence.take_errors() == ()
            with patch("xenon.engines.torrent.lt.session") as constructor:
                recovered.start(restored.id)
                native = constructor.return_value.add_torrent.call_args.args[0]
                assert list(native.file_priorities) == [0, 4]
        else:
            assert restored.status is TorrentStatus.FAILED
            assert "Saved native metadata is unavailable" in restored.error
            assert persistence.take_errors()
            recovered.remove(restored.id)
            assert recovered.get_transfer(restored.id) is None
    finally:
        original.close()
        recovered.close()
        seed = None
