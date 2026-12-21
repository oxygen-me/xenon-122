"""Tests for BitTorrent domain models."""

from dataclasses import FrozenInstanceError
from pathlib import Path

import pytest

from xenon.core.torrent import (
    TorrentFile,
    TorrentIdentity,
    TorrentMetadata,
    TorrentProgress,
    TorrentRequest,
    TorrentSource,
    TorrentSourceType,
)


def test_request_defaults():
    request = TorrentRequest(
        source=TorrentSource(
            TorrentSourceType.FILE,
            Path("example.torrent"),
        ),
        destination=Path("downloads"),
    )

    assert request.selected_file_indices is None


def test_request_is_immutable():
    request = TorrentRequest(
        source=TorrentSource(
            TorrentSourceType.FILE,
            Path("example.torrent"),
        ),
        destination=Path("downloads"),
    )

    with pytest.raises(FrozenInstanceError):
        setattr(request, "destination", Path("other"))


def test_metadata_aggregates():
    metadata = TorrentMetadata(
        identity=TorrentIdentity(v1="a" * 40),
        name="example",
        files=(
            TorrentFile(0, Path("first.bin"), 100),
            TorrentFile(1, Path("second.bin"), 200),
        ),
    )

    assert metadata.file_count == 2
    assert metadata.total_size == 300


@pytest.mark.parametrize(
    ("downloaded", "total", "expected"),
    [
        (0, 0, 0.0),
        (0, 100, 0.0),
        (25, 100, 25.0),
        (50, 100, 50.0),
        (100, 100, 100.0),
        (120, 100, 100.0),
        (-1, 100, 0.0),
    ],
)
def test_progress_percentage(
    downloaded,
    total,
    expected,
):
    progress = TorrentProgress(
        downloaded_bytes=downloaded,
        total_bytes=total,
    )

    assert progress.percentage == expected