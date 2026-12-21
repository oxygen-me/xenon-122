"""Runtime filesystem validation for torrent destinations."""

import os
import stat

from pathlib import Path

from xenon.core.errors import (
    FileOperationError,
    ValidationError,
)
from xenon.core.local_paths import validate_local_path
from xenon.core.torrent import TorrentMetadata
from xenon.core.torrent_metadata_validation import (
    validate_torrent_metadata,
)


def _inspect_path(path: Path) -> os.stat_result | None:
    """Inspect a path without following its final component."""

    try:
        result = path.lstat()

    except FileNotFoundError:
        return None

    except OSError as error:
        raise FileOperationError(
            f"Unable to inspect torrent path: {path}"
        ) from error

    attributes = getattr(
        result,
        "st_file_attributes",
        0,
    )

    if (
        stat.S_ISLNK(result.st_mode)
        or attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT
    ):
        raise ValidationError(
            f"Reparse points are not supported: {path}"
        )

    return result


def resolve_torrent_destination(path: Path) -> Path:
    """Resolve an existing local destination directory."""

    if not isinstance(path, Path):
        raise ValidationError(
            "The destination must be a filesystem path."
        )

    validate_local_path(path)

    try:
        destination = path.expanduser().absolute()

    except (OSError, RuntimeError, ValueError) as error:
        raise ValidationError(
            "Unable to resolve the torrent destination."
        ) from error

    validate_local_path(destination)

    if ".." in destination.parts:
        raise ValidationError(
            "Destination paths cannot traverse directories."
        )

    if not destination.is_absolute():
        raise ValidationError(
            "The torrent destination must be absolute."
        )

    for component in (
        *reversed(destination.parents),
        destination,
    ):
        result = _inspect_path(component)

        if result is None:
            raise ValidationError(
                "The torrent destination does not exist."
            )

        if not stat.S_ISDIR(result.st_mode):
            raise ValidationError(
                "The torrent destination must be a directory."
            )

    return destination


def validate_torrent_destination(
    destination: Path,
    metadata: TorrentMetadata,
) -> None:
    """Validate all potential payload paths before a new transfer."""

    _validate_payload_paths(destination, metadata, recovering=False)


def validate_torrent_recovery_destination(destination: Path, metadata: TorrentMetadata) -> None:
    """Inspect existing payloads without establishing ownership or integrity."""
    _validate_payload_paths(destination, metadata, recovering=True)


def _validate_payload_paths(destination: Path, metadata: TorrentMetadata, *, recovering: bool) -> None:
    validate_torrent_metadata(metadata)

    destination = resolve_torrent_destination(destination)

    inspected_directories: set[Path] = set()

    for file in metadata.files:
        output = destination / file.path

        for directory in reversed(output.parents):
            if directory == destination:
                continue

            if not directory.is_relative_to(destination):
                continue

            if directory in inspected_directories:
                continue

            result = _inspect_path(directory)

            if (
                result is not None
                and not stat.S_ISDIR(result.st_mode)
            ):
                raise ValidationError(
                    f"Torrent directory conflict: {directory}"
                )

            inspected_directories.add(directory)

        result = _inspect_path(output)
        if result is None:
            continue
        if recovering and not file.is_padding:
            if (not stat.S_ISREG(result.st_mode)
                    or result.st_nlink != 1 or result.st_size > file.size):
                raise ValidationError(f"Unsafe recovery payload: {output}")
            continue
        if result is not None:
            raise ValidationError(
                f"Torrent output already exists: {output}"
            )
