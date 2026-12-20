"""Validation of ordinary local Windows filesystem paths."""

from pathlib import Path, PureWindowsPath

from xenon.core.errors import ValidationError


_RESERVED_NAMES = frozenset(
    {
        "CON",
        "PRN",
        "AUX",
        "NUL",
        "CONIN$",
        "CONOUT$",
        *(
            f"COM{number}"
            for number in "123456789¹²³"
        ),
        *(
            f"LPT{number}"
            for number in "123456789¹²³"
        ),
    }
)

_INVALID_CHARACTERS = frozenset('<>:"|?*')


def validate_local_path(path: Path) -> None:
    """Reject unsupported Windows path syntax."""

    windows_path = PureWindowsPath(path)

    if windows_path.drive.startswith("\\"):
        raise ValidationError(
            "Network and device paths are not supported."
        )

    if windows_path.drive and not windows_path.root:
        raise ValidationError(
            "Drive-relative paths are not supported."
        )

    if windows_path.root and not windows_path.drive:
        raise ValidationError(
            "Root-relative paths are not supported."
        )

    for part in windows_path.parts:
        if part == windows_path.anchor:
            continue

        if part in {".", ".."}:
            continue

        if any(
            character in _INVALID_CHARACTERS
            or ord(character) < 32
            for character in part
        ):
            raise ValidationError(
                f"Invalid Windows path component: {part}"
            )

        if part.endswith((" ", ".")):
            raise ValidationError(
                "Path components cannot end "
                "with spaces or periods."
            )

        name = part.partition(".")[0].rstrip().upper()

        if name in _RESERVED_NAMES:
            raise ValidationError(
                f"Reserved Windows device name: {part}"
            )