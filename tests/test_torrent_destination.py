"""Tests for runtime torrent destination validation."""

import stat

from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import pytest

from xenon.core.errors import (
    FileOperationError,
    ValidationError,
)
from xenon.core.torrent import (
    TorrentFile,
    TorrentIdentity,
    TorrentMetadata,
)
from xenon.core.torrent_destination import (
    resolve_torrent_destination,
    validate_torrent_destination,
)


@pytest.fixture
def metadata():
    return TorrentMetadata(
        identity=TorrentIdentity(v1="a" * 40),
        name="example",
        files=(
            TorrentFile(
                0,
                Path("example/first.bin"),
                100,
            ),
            TorrentFile(
                1,
                Path("example/second.bin"),
                200,
            ),
        ),
    )


def test_existing_destination(tmp_path):
    assert resolve_torrent_destination(
        tmp_path
    ) == tmp_path


def test_relative_destination(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path.parent)

    assert resolve_torrent_destination(
        Path(tmp_path.name)
    ) == tmp_path


def test_missing_destination(tmp_path):
    destination = tmp_path / "missing"

    with pytest.raises(ValidationError):
        resolve_torrent_destination(destination)

    assert not destination.exists()


def test_file_destination(tmp_path):
    destination = tmp_path / "file.bin"
    destination.write_bytes(b"existing")

    with pytest.raises(ValidationError):
        resolve_torrent_destination(destination)


@pytest.mark.parametrize(
    "destination",
    [
        None,
        "",
        "downloads",
        123,
        Path("NUL"),
        Path("invalid?"),
        Path(r"\\server\share"),
        Path(r"C:downloads"),
    ],
)
def test_invalid_destination(destination):
    with pytest.raises(ValidationError):
        resolve_torrent_destination(destination)


def test_destination_traversal(tmp_path):
    destination = tmp_path / ".."

    with pytest.raises(
        ValidationError,
        match="traverse",
    ):
        resolve_torrent_destination(destination)


def test_valid_payload_destination(tmp_path, metadata):
    validate_torrent_destination(tmp_path, metadata)

    assert list(tmp_path.iterdir()) == []


def test_existing_payload_directory(tmp_path, metadata):
    directory = tmp_path / "example"
    directory.mkdir()

    validate_torrent_destination(tmp_path, metadata)

    assert list(directory.iterdir()) == []


@pytest.mark.parametrize(
    "filename",
    ["first.bin", "second.bin"],
)
def test_existing_payload_file(
    tmp_path,
    metadata,
    filename,
):
    directory = tmp_path / "example"
    directory.mkdir()

    output = directory / filename
    output.write_bytes(b"existing data")

    with pytest.raises(
        ValidationError,
        match="already exists",
    ):
        validate_torrent_destination(
            tmp_path,
            metadata,
        )

    assert output.read_bytes() == b"existing data"


def test_payload_directory_conflict(tmp_path, metadata):
    conflict = tmp_path / "example"
    conflict.write_bytes(b"existing")

    with pytest.raises(
        ValidationError,
        match="directory conflict",
    ):
        validate_torrent_destination(
            tmp_path,
            metadata,
        )

    assert conflict.read_bytes() == b"existing"


def test_payload_file_conflict(tmp_path, metadata):
    output = tmp_path / "example" / "first.bin"
    output.mkdir(parents=True)

    with pytest.raises(
        ValidationError,
        match="already exists",
    ):
        validate_torrent_destination(
            tmp_path,
            metadata,
        )

    assert output.is_dir()


def test_invalid_metadata(tmp_path, metadata):
    invalid = replace(
        metadata,
        files=(
            TorrentFile(
                0,
                Path("../outside.bin"),
                100,
            ),
        ),
    )

    with pytest.raises(ValidationError):
        validate_torrent_destination(
            tmp_path,
            invalid,
        )


@pytest.mark.parametrize(
    "relative_path",
    [
        Path("."),
        Path("example"),
        Path("example/first.bin"),
    ],
)
def test_reparse_point_rejected(
    tmp_path,
    metadata,
    monkeypatch,
    relative_path,
):
    target = tmp_path / relative_path

    original_lstat = Path.lstat

    def fake_lstat(self):
        if self == target:
            return SimpleNamespace(
                st_mode=stat.S_IFDIR,
                st_file_attributes=(
                    stat.FILE_ATTRIBUTE_REPARSE_POINT
                ),
            )

        return original_lstat(self)

    monkeypatch.setattr(
        Path,
        "lstat",
        fake_lstat,
    )

    with pytest.raises(
        ValidationError,
        match="Reparse points",
    ):
        validate_torrent_destination(
            tmp_path,
            metadata,
        )


def test_inspection_failure(
    tmp_path,
    metadata,
    monkeypatch,
):
    target = tmp_path / "example"

    original_lstat = Path.lstat

    def fake_lstat(self):
        if self == target:
            raise PermissionError("Access denied")

        return original_lstat(self)

    monkeypatch.setattr(
        Path,
        "lstat",
        fake_lstat,
    )

    with pytest.raises(FileOperationError):
        validate_torrent_destination(
            tmp_path,
            metadata,
        )


def test_unrelated_existing_file_allowed(
    tmp_path,
    metadata,
):
    unrelated = tmp_path / "unrelated.bin"
    unrelated.write_bytes(b"existing")

    validate_torrent_destination(
        tmp_path,
        metadata,
    )

    assert unrelated.read_bytes() == b"existing"


def test_existing_padding_path_rejected(
    tmp_path,
    metadata,
):
    padding = tmp_path / "example" / ".pad" / "100"
    padding.parent.mkdir(parents=True)
    padding.write_bytes(b"existing")

    metadata = replace(
        metadata,
        files=(
            *metadata.files,
            TorrentFile(
                2,
                Path("example/.pad/100"),
                100,
                is_padding=True,
            ),
        ),
    )

    with pytest.raises(
        ValidationError,
        match="already exists",
    ):
        validate_torrent_destination(
            tmp_path,
            metadata,
        )

@pytest.mark.parametrize('size', [0, 50, 100, 101])
def test_recovery_payload_size(tmp_path, metadata, size):
    from xenon.core.torrent_destination import validate_torrent_recovery_destination
    output = tmp_path / 'example' / 'first.bin'
    output.parent.mkdir()
    output.write_bytes(b'x' * size)
    if size > 100:
        with pytest.raises(ValidationError):
            validate_torrent_recovery_destination(tmp_path, metadata)
    else:
        validate_torrent_recovery_destination(tmp_path, metadata)
    assert output.read_bytes() == b'x' * size
    with pytest.raises(ValidationError):
        validate_torrent_destination(tmp_path, metadata)
