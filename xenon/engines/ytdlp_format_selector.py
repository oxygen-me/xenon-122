"""Construction of yt-dlp format selection expressions."""

from xenon.core.download_validation import (
    is_selectable_format_id,
)
from xenon.core.errors import ValidationError


def build_format_selector(
    format_ids: tuple[str, ...],
) -> str:
    """Build a selector using exact format ID filters."""

    if not isinstance(format_ids, tuple):
        raise ValidationError(
            "Format IDs must be supplied as a tuple."
        )

    if not 1 <= len(format_ids) <= 2:
        raise ValidationError(
            "One or two format IDs are required."
        )

    for format_id in format_ids:
        if not is_selectable_format_id(
            format_id
        ):
            raise ValidationError(
                "The selected format ID is invalid."
            )

    if len(set(format_ids)) != len(format_ids):
        raise ValidationError(
            "Duplicate format IDs are not supported."
        )

    return "+".join(
        f"best*[format_id={format_id}]"
        for format_id in format_ids
    )