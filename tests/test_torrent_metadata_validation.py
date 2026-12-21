"""Tests for torrent metadata validation."""

from dataclasses import replace
from pathlib import Path

import pytest

from xenon.core.errors import ValidationError
from xenon.core.torrent import (
    TorrentFile,
    TorrentIdentity,
    TorrentMetadata,
)
from xenon.core.torrent_metadata_validation import (
    resolve_torrent_file_selection,
    validate_torrent_metadata,
    validate_torrent_relative_path,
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
                Path("example/.pad/100"),
                100,
                is_padding=True,
            ),
            TorrentFile(
                2,
                Path("example/second.bin"),
                200,
            ),
        ),
    )


@pytest.mark.parametrize(
    "path",
    [
        Path("file.bin"),
        Path("folder/file.bin"),
        Path("folder/nested/file.bin"),
        Path("folder/my file.bin"),
        Path(".hidden"),
    ],
)
def test_valid_relative_path(path):
    validate_torrent_relative_path(path)


@pytest.mark.parametrize(
    "path",
    [
        None,
        "file.bin",
        Path("."),
        Path(".."),
        Path("../file.bin"),
        Path("folder/../file.bin"),
        Path(r"C:\file.bin"),
        Path(r"C:file.bin"),
        Path(r"\file.bin"),
        Path(r"\\server\share\file.bin"),
        Path("folder/NUL.bin"),
        Path("folder/invalid?.bin"),
        Path("folder/file.bin."),
        Path("folder/file.bin "),
        Path("file.bin:stream"),
    ],
)
def test_invalid_relative_path(path):
    with pytest.raises(ValidationError):
        validate_torrent_relative_path(path)


def test_valid_metadata(metadata):
    validate_torrent_metadata(metadata)


def test_padding_excluded_from_payload_size(metadata):
    assert metadata.total_size == 300
    assert metadata.file_count == 3


def test_selectable_files(metadata):
    assert tuple(
        file.index
        for file in metadata.selectable_files
    ) == (0, 2)


def test_find_file(metadata):
    assert metadata.find_file(1) == metadata.files[1]
    assert metadata.find_file(10) is None


@pytest.mark.parametrize(
    "name",
    ["", " ", None, 123],
)
def test_invalid_name(metadata, name):
    with pytest.raises(ValidationError):
        validate_torrent_metadata(
            replace(metadata, name=name)
        )


@pytest.mark.parametrize(
    "files",
    [(), None, [], (None,)],
)
def test_invalid_inventory(metadata, files):
    with pytest.raises(ValidationError):
        validate_torrent_metadata(
            replace(metadata, files=files)
        )


@pytest.mark.parametrize(
    "index",
    [-1, True, 1.5, "0"],
)
def test_invalid_index(metadata, index):
    file = replace(
        metadata.files[0],
        index=index,
    )

    with pytest.raises(ValidationError):
        validate_torrent_metadata(
            replace(metadata, files=(file,))
        )


@pytest.mark.parametrize(
    "size",
    [-1, True, 1.5, "100"],
)
def test_invalid_size(metadata, size):
    file = replace(
        metadata.files[0],
        size=size,
    )

    with pytest.raises(ValidationError):
        validate_torrent_metadata(
            replace(metadata, files=(file,))
        )


@pytest.mark.parametrize(
    "changes",
    [
        {"is_padding": 1},
        {"is_symlink": 0},
        {"is_symlink": True},
    ],
)
def test_invalid_flags(metadata, changes):
    file = replace(
        metadata.files[0],
        **changes,
    )

    with pytest.raises(ValidationError):
        validate_torrent_metadata(
            replace(metadata, files=(file,))
        )


def test_duplicate_indices(metadata):
    files = (
        TorrentFile(0, Path("first.bin"), 100),
        TorrentFile(0, Path("second.bin"), 100),
    )

    with pytest.raises(
        ValidationError,
        match="Duplicate torrent file index",
    ):
        validate_torrent_metadata(
            replace(metadata, files=files)
        )


def test_noncontiguous_indices(metadata):
    files = (
        TorrentFile(0, Path("first.bin"), 100),
        TorrentFile(2, Path("second.bin"), 100),
    )

    with pytest.raises(
        ValidationError,
        match="contiguous",
    ):
        validate_torrent_metadata(
            replace(metadata, files=files)
        )


@pytest.mark.parametrize(
    ("first", "second"),
    [
        ("file.bin", "file.bin"),
        ("file.bin", "FILE.BIN"),
        ("folder/file.bin", "FOLDER/FILE.BIN"),
        ("folder", "folder/file.bin"),
        ("folder/file.bin", "folder"),
        ("FOLDER", "folder/file.bin"),
        ("folder/nested", "folder/nested/file.bin"),
    ],
)
def test_path_collisions(metadata, first, second):
    files = (
        TorrentFile(0, Path(first), 100),
        TorrentFile(1, Path(second), 100),
    )

    with pytest.raises(ValidationError):
        validate_torrent_metadata(
            replace(metadata, files=files)
        )


def test_shared_directory_allowed(metadata):
    files = (
        TorrentFile(0, Path("folder/a.bin"), 100),
        TorrentFile(1, Path("folder/b.bin"), 100),
    )

    validate_torrent_metadata(
        replace(metadata, files=files)
    )


def test_padding_only_rejected(metadata):
    files = (
        TorrentFile(
            0,
            Path(".pad/100"),
            100,
            is_padding=True,
        ),
    )

    with pytest.raises(
        ValidationError,
        match="no selectable files",
    ):
        validate_torrent_metadata(
            replace(metadata, files=files)
        )


def test_default_selection(metadata):
    selected = resolve_torrent_file_selection(
        metadata,
        None,
    )

    assert tuple(
        file.index for file in selected
    ) == (0, 2)


@pytest.mark.parametrize(
    "indices",
    [(0,), (2,), (0, 2), (2, 0)],
)
def test_explicit_selection(metadata, indices):
    selected = resolve_torrent_file_selection(
        metadata,
        indices,
    )

    assert tuple(
        file.index for file in selected
    ) == indices


@pytest.mark.parametrize(
    "indices",
    [
        (),
        (1,),
        (3,),
        (-1,),
        (True,),
        (0, 0),
        (0, 1),
    ],
)
def test_invalid_selection(metadata, indices):
    with pytest.raises(ValidationError):
        resolve_torrent_file_selection(
            metadata,
            indices,
        )