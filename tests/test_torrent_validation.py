"""Tests for structural torrent validation."""

from dataclasses import replace
from pathlib import Path

import pytest

from xenon.core.errors import ValidationError
from xenon.core.torrent import (
    TorrentIdentity,
    TorrentRequest,
    TorrentSource,
    TorrentSourceType,
)
from xenon.core.torrent_validation import (
    validate_magnet_uri,
    validate_torrent_file_selection,
    validate_torrent_identity,
    validate_torrent_request,
    validate_torrent_source,
)


V1 = "a" * 40
V2 = "b" * 64


@pytest.fixture
def request_model():
    return TorrentRequest(
        source=TorrentSource(
            TorrentSourceType.FILE,
            Path("example.torrent"),
        ),
        destination=Path("downloads"),
    )


@pytest.mark.parametrize(
    "identity",
    [
        TorrentIdentity(v1=V1),
        TorrentIdentity(v2=V2),
        TorrentIdentity(v1=V1, v2=V2),
        TorrentIdentity(v1=V1.upper()),
    ],
)
def test_valid_identity(identity):
    validate_torrent_identity(identity)


@pytest.mark.parametrize(
    "identity",
    [
        TorrentIdentity(),
        TorrentIdentity(v1=""),
        TorrentIdentity(v1="a" * 39),
        TorrentIdentity(v1="z" * 40),
        TorrentIdentity(v2="b" * 63),
        TorrentIdentity(v2="z" * 64),
    ],
)
def test_invalid_identity(identity):
    with pytest.raises(ValidationError):
        validate_torrent_identity(identity)


@pytest.mark.parametrize(
    "uri",
    [
        f"magnet:?xt=urn:btih:{V1}",
        f"magnet:?xt=urn:btih:{'A' * 32}",
        f"magnet:?xt=urn:btmh:1220{V2}",
        (
            f"magnet:?xt=urn:btih:{V1}"
            f"&xt=urn:btmh:1220{V2}"
        ),
        f"magnet:?xt=urn:btih:{V1}&dn=Example%20File",
    ],
)
def test_valid_magnet(uri):
    validate_magnet_uri(uri)


@pytest.mark.parametrize(
    "uri",
    [
        "",
        None,
        123,
        "https://example.com",
        "magnet:",
        "magnet:?dn=example",
        "magnet:?xt=",
        "magnet:?xt=urn:btih:invalid",
        "magnet:?xt=urn:btmh:invalid",
        "magnet:?xt=urn:unsupported:123",
        f" magnet:?xt=urn:btih:{V1}",
        f"magnet:?xt=urn:btih:{V1}\n",
        f"magnet://host?xt=urn:btih:{V1}",
        f"magnet:?xt=urn:btih:{V1}#fragment",
    ],
)
def test_invalid_magnet(uri):
    with pytest.raises(ValidationError):
        validate_magnet_uri(uri)


@pytest.mark.parametrize(
    "path",
    [
        Path("example.torrent"),
        Path("example.TORRENT"),
        Path("metadata") / "example.torrent",
    ],
)
def test_valid_file_source(path):
    validate_torrent_source(
        TorrentSource(TorrentSourceType.FILE, path)
    )


@pytest.mark.parametrize(
    "path",
    [
        "example.torrent",
        None,
        Path("example"),
        Path("example.zip"),
        Path("NUL.torrent"),
        Path("invalid?.torrent"),
        Path(r"\\server\share\example.torrent"),
    ],
)
def test_invalid_file_source(path):
    with pytest.raises(ValidationError):
        validate_torrent_source(
            TorrentSource(TorrentSourceType.FILE, path)
        )


@pytest.mark.parametrize(
    "indices",
    [
        None,
        (0,),
        (0, 1, 2),
        (2, 0),
    ],
)
def test_valid_file_selection(indices):
    validate_torrent_file_selection(indices)


@pytest.mark.parametrize(
    "indices",
    [
        (),
        (-1,),
        (True,),
        (False,),
        (1.5,),
        ("1",),
        (None,),
        (0, 0),
        [0, 1],
        "0",
        0,
    ],
)
def test_invalid_file_selection(indices):
    with pytest.raises(ValidationError):
        validate_torrent_file_selection(indices)


def test_valid_request(request_model):
    validate_torrent_request(request_model)


@pytest.mark.parametrize(
    "destination",
    [
        None,
        "downloads",
        Path("NUL"),
        Path("invalid?"),
        Path(r"\\server\share"),
        Path(r"C:downloads"),
    ],
)
def test_invalid_destination(
    request_model,
    destination,
):
    request = replace(
        request_model,
        destination=destination,
    )

    with pytest.raises(ValidationError):
        validate_torrent_request(request)


def test_request_validation_performs_no_io(
    request_model,
    tmp_path,
):
    destination = tmp_path / "missing"

    request = replace(
        request_model,
        destination=destination,
    )

    validate_torrent_request(request)

    assert not destination.exists()