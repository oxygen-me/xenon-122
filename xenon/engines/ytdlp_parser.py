"""Conversion of yt-dlp JSON data into typed remote media models."""

import math

from typing import Any

from xenon.core.download_validation import validate_download_url
from xenon.core.errors import (
    ValidationError,
    YtDlpExtractionError,
    YtDlpParseError,
)
from xenon.core.remote_media import (
    RemoteFormat,
    RemoteMediaInfo,
)


_UNSUPPORTED_LIVE_STATUSES = frozenset({
    "is_live",
    "is_upcoming",
    "post_live",
})


def _parse_string(value: Any) -> str | None:
    if not isinstance(value, str):
        return None

    result = value.strip()

    if not result or result.upper() == "N/A":
        return None

    return result


def _parse_codec(value: Any) -> str | None:
    result = _parse_string(value)

    if result is None:
        return None

    normalized = result.lower()

    if normalized in {"unknown", "null"}:
        return None

    return normalized


def _parse_int(
    value: Any,
    *,
    minimum: int = 0,
) -> int | None:
    if type(value) is int:
        result = value

    elif type(value) is float:
        if not math.isfinite(value):
            return None

        if not value.is_integer():
            return None

        result = int(value)

    elif isinstance(value, str):
        try:
            result = int(value)

        except (ValueError, OverflowError):
            return None

    else:
        return None

    if result < minimum:
        return None

    return result


def _parse_float(
    value: Any,
    *,
    positive: bool = False,
) -> float | None:
    if isinstance(value, bool):
        return None

    if not isinstance(value, (int, float, str)):
        return None

    try:
        result = float(value)

    except (ValueError, TypeError, OverflowError):
        return None

    if not math.isfinite(result):
        return None

    if result < 0:
        return None

    if positive and result == 0:
        return None

    return result


def _parse_bit_rate(value: Any) -> float | None:
    result = _parse_float(value)

    if result is None:
        return None

    result *= 1000

    if not math.isfinite(result):
        return None

    return result


def _parse_bool(value: Any) -> bool | None:
    if type(value) is bool:
        return value

    return None


def _parse_url(value: Any) -> str | None:
    if not isinstance(value, str):
        return None

    try:
        validate_download_url(value)

    except ValidationError:
        return None

    return value


def _parse_format_id(value: Any) -> str:
    if not isinstance(value, str):
        raise YtDlpParseError(
            "Invalid or missing format ID."
        )

    if not value or value != value.strip():
        raise YtDlpParseError(
            "Invalid or missing format ID."
        )

    if any(
        ord(character) < 32
        or ord(character) == 127
        for character in value
    ):
        raise YtDlpParseError(
            "Invalid format ID."
        )

    return value


def _parse_format(
    data: dict[str, Any],
) -> RemoteFormat:
    return RemoteFormat(
        format_id=_parse_format_id(
            data.get("format_id")
        ),
        extension=_parse_string(
            data.get("ext")
        ),
        description=(
            _parse_string(data.get("format_note"))
            or _parse_string(data.get("format"))
        ),
        protocol=_parse_string(
            data.get("protocol")
        ),
        video_codec=_parse_codec(
            data.get("vcodec")
        ),
        audio_codec=_parse_codec(
            data.get("acodec")
        ),
        width=_parse_int(
            data.get("width"),
            minimum=1,
        ),
        height=_parse_int(
            data.get("height"),
            minimum=1,
        ),
        frame_rate=_parse_float(
            data.get("fps"),
            positive=True,
        ),
        video_bit_rate=_parse_bit_rate(
            data.get("vbr")
        ),
        audio_bit_rate=_parse_bit_rate(
            data.get("abr")
        ),
        total_bit_rate=_parse_bit_rate(
            data.get("tbr")
        ),
        sample_rate=_parse_int(
            data.get("asr"),
            minimum=1,
        ),
        audio_channels=_parse_int(
            data.get("audio_channels"),
            minimum=1,
        ),
        file_size=_parse_int(
            data.get("filesize")
        ),
        approximate_file_size=_parse_int(
            data.get("filesize_approx")
        ),
        language=_parse_string(
            data.get("language")
        ),
        has_drm=_parse_bool(
            data.get("has_drm")
        ),
    )


def _parse_formats(
    data: dict[str, Any],
) -> tuple[RemoteFormat, ...]:
    if "formats" not in data:
        if "format_id" in data:
            return (_parse_format(data),)

        return ()

    formats_data = data["formats"]

    if not isinstance(formats_data, list):
        raise YtDlpParseError(
            "Invalid remote format collection."
        )

    formats: list[RemoteFormat] = []
    format_ids: set[str] = set()

    for format_data in formats_data:
        if not isinstance(format_data, dict):
            raise YtDlpParseError(
                "Invalid remote format structure."
            )

        format_info = _parse_format(format_data)

        if format_info.format_id in format_ids:
            raise YtDlpParseError(
                "Duplicate remote format ID."
            )

        format_ids.add(format_info.format_id)
        formats.append(format_info)

    return tuple(formats)


def _validate_response_type(
    data: dict[str, Any],
) -> None:
    response_type = data.get("_type")

    if (
        response_type in ("playlist", "multi_video")
        or "entries" in data
    ):
        raise YtDlpExtractionError(
            "Playlist and multi-video downloads "
            "are not supported."
        )

    if response_type not in (None, "video"):
        raise YtDlpParseError(
            "Unsupported remote media response type."
        )


def _validate_live_status(
    data: dict[str, Any],
) -> None:
    is_live = _parse_bool(data.get("is_live"))

    live_status = _parse_string(
        data.get("live_status")
    )

    if (
        is_live is True
        or live_status in _UNSUPPORTED_LIVE_STATUSES
    ):
        raise YtDlpExtractionError(
            "Live and upcoming media "
            "are not supported."
        )


def parse_remote_media(
    data: dict[str, Any],
    *,
    url: str,
) -> RemoteMediaInfo:
    """Convert raw yt-dlp output into remote media information."""

    validate_download_url(url)

    if not isinstance(data, dict):
        raise YtDlpParseError(
            "Invalid remote media information structure."
        )

    _validate_response_type(data)
    _validate_live_status(data)

    media_id = _parse_string(data.get("id"))

    if media_id is None:
        raise YtDlpParseError(
            "Remote media ID is missing."
        )

    title = _parse_string(data.get("title"))

    if title is None:
        raise YtDlpParseError(
            "Remote media title is missing."
        )

    return RemoteMediaInfo(
        url=url,
        media_id=media_id,
        title=title,
        webpage_url=_parse_url(
            data.get("webpage_url")
        ),
        extractor=_parse_string(
            data.get("extractor")
        ),
        extractor_key=_parse_string(
            data.get("extractor_key")
        ),
        description=_parse_string(
            data.get("description")
        ),
        uploader=_parse_string(
            data.get("uploader")
        ),
        duration=_parse_float(
            data.get("duration")
        ),
        thumbnail_url=_parse_url(
            data.get("thumbnail")
        ),
        is_live=_parse_bool(
            data.get("is_live")
        ),
        live_status=_parse_string(
            data.get("live_status")
        ),
        formats=_parse_formats(data),
    )