"""Native integration tests for torrent metadata parsing."""

from pathlib import Path

import libtorrent as lt
import pytest

from xenon.core.errors import ValidationError
from xenon.engines.torrent_metadata import (
    parse_torrent_metadata,
)


@pytest.fixture
def native_info():
    metadata = {
        b"info": {
            b"name": b"example.bin",
            b"length": 4,
            b"piece length": 16384,
            b"pieces": b"\x01" * 20,
        },
    }

    return lt.torrent_info(
        lt.bencode(metadata)
    )


def test_native_metadata_name(native_info):
    metadata = parse_torrent_metadata(native_info)

    assert metadata.name == "example.bin"


def test_native_metadata_identity(native_info):
    metadata = parse_torrent_metadata(native_info)

    assert metadata.identity.v1 == str(
        native_info.info_hashes().v1
    ).lower()

    assert len(metadata.identity.v1) == 40
    assert metadata.identity.v2 is None


def test_native_file_inventory(native_info):
    metadata = parse_torrent_metadata(native_info)

    assert metadata.file_count == 1
    assert metadata.total_size == 4

    file = metadata.files[0]

    assert file.index == 0
    assert file.path == Path("example.bin")
    assert file.size == 4
    assert not file.is_padding
    assert not file.is_symlink


def test_native_multifile_inventory():
    metadata = {
        b"info": {
            b"name": b"example",
            b"piece length": 16384,
            b"pieces": b"\x01" * 20,
            b"files": [
                {
                    b"length": 4,
                    b"path": [b"first.bin"],
                },
                {
                    b"length": 8,
                    b"path": [b"second.bin"],
                },
            ],
        },
    }

    info = lt.torrent_info(
        lt.bencode(metadata)
    )

    result = parse_torrent_metadata(info)

    assert result.file_count == 2
    assert result.total_size == 12

    assert result.files[0].path == Path(
        "example/first.bin"
    )

    assert result.files[1].path == Path(
        "example/second.bin"
    )


@pytest.mark.parametrize(
    "info",
    [None, {}, "invalid", 123],
)
def test_invalid_native_metadata_type(info):
    with pytest.raises(ValidationError):
        parse_torrent_metadata(info)