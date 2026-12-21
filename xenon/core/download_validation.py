"""Structural validation for media download requests."""

import re

from pathlib import Path
from urllib.parse import urlsplit

from xenon.core.download import (
    DownloadMode,
    DownloadRequest,
)
from xenon.core.errors import ValidationError
from xenon.core.local_paths import validate_local_path


_FORMAT_ID_PATTERN = re.compile(
    r"[A-Za-z0-9_.-]+"
)

def is_selectable_format_id(
    format_id: str,
) -> bool:
    """Return whether a format ID is supported for selection."""

    return (
        isinstance(format_id, str)
        and not format_id.startswith("-")
        and _FORMAT_ID_PATTERN.fullmatch(
            format_id
        ) is not None
    )


def validate_download_url(url: str) -> None:
    """Validate a supported remote media URL."""

    if not isinstance(url, str) or not url:
        raise ValidationError(
            "A media URL is required."
        )

    if any(
        character.isspace()
        or ord(character) < 32
        or ord(character) == 127
        for character in url
    ):
        raise ValidationError(
            "The media URL contains invalid characters."
        )

    if "\\" in url:
        raise ValidationError(
            "The media URL contains invalid characters."
        )

    try:
        parsed = urlsplit(url)

        hostname = parsed.hostname
        port = parsed.port

    except ValueError as error:
        raise ValidationError(
            "The media URL is invalid."
        ) from error

    if parsed.scheme not in {"http", "https"}:
        raise ValidationError(
            "Only HTTP and HTTPS URLs are supported."
        )

    if not hostname:
        raise ValidationError(
            "The media URL requires a hostname."
        )

    if (
        parsed.username is not None
        or parsed.password is not None
    ):
        raise ValidationError(
            "Credentials embedded in URLs are not supported."
        )

    if port is not None and port == 0:
        raise ValidationError(
            "The media URL contains an invalid port."
        )


def validate_download_request(
    request: DownloadRequest,
) -> None:
    """Validate the internal consistency of a download."""

    validate_download_url(request.url)

    _validate_output_path(request.output_path)

    _validate_mode(request.mode)

    if type(request.overwrite) is not bool:
        raise ValidationError(
            "Overwrite permission must be a boolean."
        )

    _validate_format_ids(request.format_ids, request.mode)


def _validate_mode(mode: DownloadMode) -> None:
    if not isinstance(mode, DownloadMode):
        raise ValidationError("The download mode is invalid.")


def validate_download_selection(
    url: str,
    mode: DownloadMode,
    format_ids: tuple[str, ...],
) -> None:
    """Validate selection inputs without a destination."""
    validate_download_url(url)
    _validate_mode(mode)
    _validate_format_ids(format_ids, mode)


def _validate_output_path(path: Path) -> None:
    if not isinstance(path, Path):
        raise ValidationError(
            "The output path must be a filesystem path."
        )

    validate_local_path(path)

    if not path.name or path.name in {".", ".."}:
        raise ValidationError(
            "An output filename is required."
        )

    if not path.suffix:
        raise ValidationError(
            "The output filename requires an extension."
        )


def _validate_format_ids(
    format_ids: tuple[str, ...],
    mode: DownloadMode,
) -> None:
    if not isinstance(format_ids, tuple):
        raise ValidationError(
            "Format IDs must be supplied as a tuple."
        )

    maximum = (
        2
        if mode == DownloadMode.VIDEO_AUDIO
        else 1
    )

    if len(format_ids) > maximum:
        raise ValidationError(
            "Too many formats for the selected download mode."
        )

    for format_id in format_ids:
        if not is_selectable_format_id(format_id):
            raise ValidationError(
                "The selected format ID is invalid."
            )

    if len(set(format_ids)) != len(format_ids):
        raise ValidationError(
            "Duplicate format IDs are not supported."
        )