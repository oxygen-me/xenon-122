"""Structural validation for BitTorrent domain models."""

import re
from base64 import b32decode

from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from xenon.core.errors import ValidationError
from xenon.core.local_paths import validate_local_path
from xenon.core.torrent import (
    TorrentIdentity,
    TorrentRequest,
    TorrentSource,
    TorrentSourceType,
)


_V1_HASH = re.compile(r"[0-9a-fA-F]{40}")
_V1_BASE32 = re.compile(r"[A-Za-z2-7]{32}")
_V2_HASH = re.compile(r"[0-9a-fA-F]{64}")


def validate_torrent_identity(
    identity: TorrentIdentity,
) -> None:
    """Validate hexadecimal BitTorrent info hashes."""

    if not isinstance(identity, TorrentIdentity):
        raise ValidationError(
            "Invalid torrent identity."
        )

    if identity.v1 is None and identity.v2 is None:
        raise ValidationError(
            "At least one info hash is required."
        )

    for value, pattern in (
        (identity.v1, _V1_HASH),
        (identity.v2, _V2_HASH),
    ):
        if value is None:
            continue

        if (
            not isinstance(value, str)
            or pattern.fullmatch(value) is None
        ):
            raise ValidationError(
                "Invalid torrent info hash."
            )


def validate_magnet_uri(uri: str) -> None:
    """Validate supported magnet URI syntax."""

    if not isinstance(uri, str) or not uri:
        raise ValidationError(
            "A magnet URI is required."
        )

    if any(
        character.isspace()
        or ord(character) < 32
        or ord(character) == 127
        for character in uri
    ):
        raise ValidationError(
            "The magnet URI contains invalid characters."
        )

    try:
        parsed = urlsplit(uri)

        parameters = parse_qs(
            parsed.query,
            keep_blank_values=True,
        )

    except ValueError as error:
        raise ValidationError(
            "Invalid magnet URI."
        ) from error

    if (
        parsed.scheme != "magnet"
        or parsed.netloc
        or parsed.path
        or parsed.fragment
    ):
        raise ValidationError(
            "Invalid magnet URI."
        )

    exact_topics = parameters.get("xt", [])

    if not exact_topics:
        raise ValidationError(
            "The magnet URI requires an info hash."
        )

    supported = False
    v1 = set()
    v2 = set()

    for topic in exact_topics:
        normalized = topic.lower()

        if normalized.startswith("urn:btih:"):
            value = topic[9:]

            if (
                _V1_HASH.fullmatch(value) is None
                and _V1_BASE32.fullmatch(value) is None
            ):
                raise ValidationError(
                    "Invalid BitTorrent v1 info hash."
                )

            v1.add(value.lower() if len(value) == 40 else b32decode(value.upper()).hex())
            supported = True

        elif normalized.startswith("urn:btmh:"):
            value = topic[9:]

            if (
                not value.startswith("1220")
                or _V2_HASH.fullmatch(value[4:]) is None
            ):
                raise ValidationError(
                    "Invalid BitTorrent v2 info hash."
                )

            v2.add(value[4:].lower())
            supported = True

    if len(v1) > 1 or len(v2) > 1:
        raise ValidationError("Conflicting magnet info hashes.")

    if not supported:
        raise ValidationError(
            "No supported BitTorrent info hash was found."
        )


def validate_torrent_source(
    source: TorrentSource,
) -> None:
    """Validate a magnet or local torrent source."""

    if not isinstance(source, TorrentSource):
        raise ValidationError(
            "Invalid torrent source."
        )

    if source.source_type is TorrentSourceType.MAGNET:
        if not isinstance(source.value, str):
            raise ValidationError(
                "The magnet source must be a string."
            )

        validate_magnet_uri(source.value)

    elif source.source_type is TorrentSourceType.FILE:
        path = source.value

        if not isinstance(path, Path):
            raise ValidationError(
                "The torrent source must be a filesystem path."
            )

        validate_local_path(path)

        if path.suffix.lower() != ".torrent":
            raise ValidationError(
                "A .torrent file is required."
            )

    else:
        raise ValidationError(
            "Unsupported torrent source type."
        )


def validate_torrent_file_selection(
    indices: tuple[int, ...] | None,
) -> None:
    """Validate file selection without requiring metadata."""

    if indices is None:
        return

    if not isinstance(indices, tuple):
        raise ValidationError(
            "File indices must be supplied as a tuple."
        )

    if not indices:
        raise ValidationError(
            "At least one file must be selected."
        )

    for index in indices:
        if type(index) is not int or index < 0:
            raise ValidationError(
                "Invalid torrent file index."
            )

    if len(set(indices)) != len(indices):
        raise ValidationError(
            "Duplicate torrent file indices."
        )


def validate_torrent_request(
    request: TorrentRequest,
) -> None:
    """Validate a torrent request without performing I/O."""

    if not isinstance(request, TorrentRequest):
        raise ValidationError(
            "Invalid torrent request."
        )

    validate_torrent_source(request.source)

    if not isinstance(request.destination, Path):
        raise ValidationError(
            "The destination must be a filesystem path."
        )

    validate_local_path(request.destination)

    validate_torrent_file_selection(
        request.selected_file_indices
    )