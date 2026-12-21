"""Structural validation for untrusted torrent metadata."""

from pathlib import Path, PureWindowsPath

from xenon.core.errors import ValidationError
from xenon.core.local_paths import validate_local_path
from xenon.core.torrent import (
    TorrentFile,
    TorrentMetadata,
)
from xenon.core.torrent_validation import (
    validate_torrent_file_selection,
    validate_torrent_identity,
)


def validate_torrent_relative_path(path: Path) -> None:
    """Validate a relative torrent payload path."""

    if not isinstance(path, Path):
        raise ValidationError(
            "Invalid torrent file path."
        )

    windows_path = PureWindowsPath(path)

    if windows_path.anchor or not windows_path.parts:
        raise ValidationError(
            "Torrent file paths must be relative."
        )

    if ".." in windows_path.parts:
        raise ValidationError(
            "Torrent file paths cannot traverse directories."
        )

    validate_local_path(path)


def validate_torrent_metadata(
    metadata: TorrentMetadata,
) -> None:
    """Validate metadata before permitting payload writes."""

    if not isinstance(metadata, TorrentMetadata):
        raise ValidationError(
            "Invalid torrent metadata."
        )

    validate_torrent_identity(metadata.identity)

    if (
        not isinstance(metadata.name, str)
        or not metadata.name.strip()
    ):
        raise ValidationError(
            "A torrent name is required."
        )

    if (
        not isinstance(metadata.files, tuple)
        or not metadata.files
    ):
        raise ValidationError(
            "Torrent metadata requires a file inventory."
        )

    indices: set[int] = set()
    file_paths: set[tuple[str, ...]] = set()
    directory_paths: set[tuple[str, ...]] = set()

    for file in metadata.files:
        if not isinstance(file, TorrentFile):
            raise ValidationError(
                "Invalid torrent file entry."
            )

        if type(file.index) is not int or file.index < 0:
            raise ValidationError(
                "Invalid torrent file index."
            )

        if file.index in indices:
            raise ValidationError(
                "Duplicate torrent file index."
            )

        indices.add(file.index)

        if type(file.size) is not int or file.size < 0:
            raise ValidationError(
                "Invalid torrent file size."
            )

        if (
            type(file.is_padding) is not bool
            or type(file.is_symlink) is not bool
        ):
            raise ValidationError(
                "Invalid torrent file flags."
            )

        if file.is_symlink:
            raise ValidationError(
                "Torrent symbolic links are not supported."
            )

        validate_torrent_relative_path(file.path)

        parts = tuple(
            part.casefold()
            for part in PureWindowsPath(file.path).parts
        )

        if parts in file_paths:
            raise ValidationError(
                "Duplicate torrent file path."
            )

        if parts in directory_paths:
            raise ValidationError(
                "Torrent file-directory conflict."
            )

        for length in range(1, len(parts)):
            parent = parts[:length]

            if parent in file_paths:
                raise ValidationError(
                    "Torrent file-directory conflict."
                )

            directory_paths.add(parent)

        file_paths.add(parts)

    if indices != set(range(len(metadata.files))):
        raise ValidationError(
            "Torrent file indices must be contiguous."
        )

    if not metadata.selectable_files:
        raise ValidationError(
            "The torrent contains no selectable files."
        )


def resolve_torrent_file_selection(
    metadata: TorrentMetadata,
    indices: tuple[int, ...] | None,
) -> tuple[TorrentFile, ...]:
    """Resolve selected native file indices."""

    validate_torrent_metadata(metadata)
    validate_torrent_file_selection(indices)

    if indices is None:
        return metadata.selectable_files

    available = {
        file.index: file
        for file in metadata.selectable_files
    }

    selected: list[TorrentFile] = []

    for index in indices:
        if index not in available:
            raise ValidationError(
                "The selected torrent file is unavailable."
            )

        selected.append(available[index])

    return tuple(selected)