"""Tests for persistent torrent transfer snapshots."""

import json

from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

import pytest

from xenon.core.errors import (
    FileOperationError,
    ValidationError,
)
from xenon.core.torrent import (
    TorrentFile,
    TorrentIdentity,
    TorrentMetadata,
    TorrentProgress,
    TorrentRequest,
    TorrentSource,
    TorrentSourceType,
    TorrentStatus,
    TorrentTransfer,
)
from xenon.core.torrent_persistence import TorrentStore


@pytest.fixture
def store(tmp_path):
    return TorrentStore(tmp_path / "torrents.json")


@pytest.fixture
def transfer(tmp_path):
    return TorrentTransfer(
        id="a" * 32,
        request=TorrentRequest(
            source=TorrentSource(
                TorrentSourceType.FILE,
                tmp_path / "example.torrent",
            ),
            destination=tmp_path / "downloads",
        ),
        metadata=TorrentMetadata(
            identity=TorrentIdentity(v1="b" * 40),
            name="example",
            files=(
                TorrentFile(0, Path("example.bin"), 100),
            ),
        ),
        status=TorrentStatus.QUEUED,
        progress=TorrentProgress(total_bytes=100),
    )


def test_missing_registry(store):
    assert store.load() == ()


def test_empty_registry(store):
    store.save(())

    assert store.load() == ()


@pytest.mark.parametrize("status", list(TorrentStatus))
def test_transfer_roundtrip(store, transfer, status):
    transfer = replace(transfer, status=status)

    store.save((transfer,))

    assert store.load() == (transfer,)


def test_selected_files_roundtrip(store, transfer):
    transfer = replace(
        transfer,
        request=replace(
            transfer.request,
            selected_file_indices=(0,),
        ),
    )

    store.save((transfer,))

    assert store.load() == (transfer,)


def test_magnet_without_metadata(store, transfer):
    identity = transfer.identity

    transfer = replace(
        transfer,
        request=replace(
            transfer.request,
            source=TorrentSource(
                TorrentSourceType.MAGNET,
                f"magnet:?xt=urn:btih:{identity.v1}",
            ),
        ),
        metadata=None,
        magnet_identity=identity,
        status=TorrentStatus.FETCHING_METADATA,
        progress=TorrentProgress(),
    )

    store.save((transfer,))

    assert store.load() == (transfer,)


def test_registry_replacement(store, transfer):
    store.save((transfer,))
    store.save(())

    assert store.load() == ()


def test_duplicate_transfer_id(store, transfer):
    with pytest.raises(ValidationError):
        store.save((transfer, transfer))


def test_duplicate_identity(store, transfer):
    second = replace(transfer, id="c" * 32)

    with pytest.raises(ValidationError):
        store.save((transfer, second))


@pytest.mark.parametrize(
    "content",
    [
        b"",
        b"invalid JSON",
        b"[]",
        b"null",
        b'{"version": 2, "transfers": []}',
        b'{"version": true, "transfers": []}',
        b'{"version": 1, "transfers": null}',
        b'{"version": 1, "transfers": [{}]}',
        b'{"version": 1, "version": 1, "transfers": []}',
        b"\xff",
    ],
)
def test_invalid_registry(store, tmp_path, content):
    (tmp_path / "torrents.json").write_bytes(content)

    with pytest.raises(ValidationError):
        store.load()


@pytest.mark.parametrize(
    "progress",
    [
        TorrentProgress(total_bytes=-1),
        TorrentProgress(total_bytes=99),
        TorrentProgress(total_bytes=100, downloaded_bytes=101),
        TorrentProgress(total_bytes=100, uploaded_bytes=-1),
        TorrentProgress(total_bytes=100, peer_count=True),
    ],
)
def test_invalid_progress(store, transfer, progress):
    transfer = replace(transfer, progress=progress)

    with pytest.raises(ValidationError):
        store.save((transfer,))


def test_invalid_transfer_id(store, transfer):
    transfer = replace(transfer, id="../invalid")

    with pytest.raises(ValidationError):
        store.save((transfer,))


def test_invalid_metadata_path(store, transfer):
    metadata = replace(
        transfer.metadata,
        files=(
            TorrentFile(0, Path("../example.bin"), 100),
        ),
    )

    with pytest.raises(ValidationError):
        store.save((replace(transfer, metadata=metadata),))


def test_failed_save_preserves_registry(
    store,
    transfer,
    tmp_path,
):
    store.save((transfer,))

    path = tmp_path / "torrents.json"
    original = path.read_bytes()

    with patch(
        "xenon.core.torrent_persistence.os.replace",
        side_effect=PermissionError("replacement failed"),
    ):
        with pytest.raises(FileOperationError):
            store.save(())

    assert path.read_bytes() == original
    assert store.load() == (transfer,)
    assert list(tmp_path.glob(".torrent-registry-*")) == []


def test_schema_version(store, transfer, tmp_path):
    store.save((transfer,))

    document = json.loads(
        (tmp_path / "torrents.json").read_text(
            encoding="utf-8"
        )
    )

    assert document["version"] == 1


def test_storage_does_not_create_payload(
    store,
    transfer,
):
    store.save((transfer,))
    store.load()

    assert not transfer.request.destination.exists()


def test_registry_size_limit(store, transfer):
    with patch(
        "xenon.core.torrent_persistence.MAX_REGISTRY_BYTES",
        16,
    ):
        with pytest.raises(ValidationError):
            store.save((transfer,))


def test_read_size_limit(store, transfer):
    store.save((transfer,))

    with patch(
        "xenon.core.torrent_persistence.MAX_REGISTRY_BYTES",
        16,
    ):
        with pytest.raises(ValidationError):
            store.load()

def test_resume_roundtrip(store, transfer):
    assert store.load_resume(transfer.id) is None
    store.save_resume(transfer.id, b'example')
    assert store.load_resume(transfer.id) == b'example'
    store.save_resume(transfer.id, b'updated')
    assert store.load_resume(transfer.id) == b'updated'


@pytest.mark.parametrize('value', [b'', 'invalid', None])
def test_invalid_resume_data(store, transfer, value):
    with pytest.raises(ValidationError):
        store.save_resume(transfer.id, value)


def test_resume_invalid_id(store):
    with pytest.raises(ValidationError):
        store.load_resume('../outside')


def test_resume_failed_replacement(store, transfer):
    store.save_resume(transfer.id, b'original')
    with patch('xenon.core.torrent_persistence.os.replace', side_effect=PermissionError):
        with pytest.raises(FileOperationError):
            store.save_resume(transfer.id, b'new')
    assert store.load_resume(transfer.id) == b'original'
