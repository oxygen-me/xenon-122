"""Filesystem validation for download execution."""

from pathlib import Path

from xenon.core.errors import (
    FileOperationError,
    ValidationError,
)
from xenon.core.local_paths import validate_local_path


def resolve_download_destination(
    path: Path,
) -> Path:
    """Resolve a destination without following its final component."""

    if not isinstance(path, Path):
        raise ValidationError(
            "The download destination must be "
            "a filesystem path."
        )

    validate_local_path(path)

    if not path.name or not path.suffix:
        raise ValidationError(
            "A download filename with an "
            "extension is required."
        )

    try:
        expanded = path.expanduser()

        validate_local_path(expanded)

        parent = expanded.parent.resolve(
            strict=True
        )

        destination = parent / expanded.name

        validate_local_path(destination)

    except (OSError, RuntimeError, ValueError) as error:
        raise ValidationError(
            "Unable to resolve the download destination."
        ) from error

    return destination


def validate_download_destination(
    path: Path,
    *,
    overwrite: bool = False,
) -> None:
    """Validate a resolved download destination."""

    if not isinstance(path, Path):
        raise ValidationError(
            "The download destination must be "
            "a filesystem path."
        )

    validate_local_path(path)

    if not path.is_absolute():
        raise ValidationError(
            "The download destination must be absolute."
        )

    if not path.name or not path.suffix:
        raise ValidationError(
            "A download filename with an "
            "extension is required."
        )

    if type(overwrite) is not bool:
        raise ValidationError(
            "Overwrite permission must be a boolean."
        )

    try:
        if not path.parent.is_dir():
            raise ValidationError(
                "The download destination directory "
                "does not exist."
            )

        if path.is_symlink():
            raise ValidationError(
                "The download destination cannot "
                "be a symbolic link."
            )

        if path.exists():
            if not path.is_file():
                raise ValidationError(
                    "The download destination must "
                    "be a regular file."
                )

            if not overwrite:
                raise ValidationError(
                    "The download destination "
                    "already exists."
                )

    except OSError as error:
        raise FileOperationError(
            "Unable to inspect the download destination."
        ) from error