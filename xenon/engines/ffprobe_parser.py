"""Conversion of FFprobe JSON data into typed media models."""

import math

from fractions import Fraction
from typing import Any

from xenon.core.errors import FFprobeParseError
from xenon.core.media import (
    AudioStream,
    MediaFormat,
    MediaInfo,
    MediaStream,
    SubtitleStream,
    VideoStream,
)


def _parse_int(value: Any) -> int | None:
    if value is None:
        return None

    try:
        return int(str(value))
    except (ValueError, TypeError):
        return None


def _parse_float(value: Any) -> float | None:
    if value is None:
        return None

    try:
        result = float(value)
    except (ValueError, TypeError, OverflowError):
        return None

    return result if math.isfinite(result) else None


def _parse_fraction(value: Any) -> float | None:
    if value is None:
        return None

    try:
        result = float(Fraction(str(value)))
    except (ValueError, TypeError, ZeroDivisionError, OverflowError):
        return None

    return result if math.isfinite(result) else None


def _parse_string(value: Any) -> str | None:
    if not isinstance(value, str):
        return None

    if not value or value == "N/A":
        return None

    return value


def _parse_tags(value: Any) -> dict[str, str]:
    if not isinstance(value, dict):
        return {}

    return {
        key: item
        for key, item in value.items()
        if isinstance(key, str) and isinstance(item, str)
    }


def _parse_format(data: dict[str, Any]) -> MediaFormat:
    filename = _parse_string(data.get("filename"))

    if filename is None:
        raise FFprobeParseError("Media filename is missing.")

    return MediaFormat(
        filename=filename,
        format_name=_parse_string(data.get("format_name")),
        format_long_name=_parse_string(data.get("format_long_name")),
        duration=_parse_float(data.get("duration")),
        size=_parse_int(data.get("size")),
        bit_rate=_parse_int(data.get("bit_rate")),
        tags=_parse_tags(data.get("tags")),
    )


def _parse_stream(data: dict[str, Any]) -> MediaStream:
    index = _parse_int(data.get("index"))

    if index is None or index < 0:
        raise FFprobeParseError("Invalid media stream index.")

    codec_type = _parse_string(data.get("codec_type")) or "unknown"

    common = {
        "index": index,
        "codec_type": codec_type,
        "codec_name": _parse_string(data.get("codec_name")),
        "codec_long_name": _parse_string(data.get("codec_long_name")),
        "duration": _parse_float(data.get("duration")),
        "bit_rate": _parse_int(data.get("bit_rate")),
        "tags": _parse_tags(data.get("tags")),
    }

    if codec_type == "video":
        frame_rate = _parse_fraction(data.get("avg_frame_rate"))

        if frame_rate is None or frame_rate <= 0:
            frame_rate = _parse_fraction(data.get("r_frame_rate"))

        if frame_rate is not None and frame_rate <= 0:
            frame_rate = None

        return VideoStream(
            **common,
            width=_parse_int(data.get("width")),
            height=_parse_int(data.get("height")),
            frame_rate=frame_rate,
            pixel_format=_parse_string(data.get("pix_fmt")),
            aspect_ratio=_parse_string(
                data.get("display_aspect_ratio")
            ),
        )

    if codec_type == "audio":
        return AudioStream(
            **common,
            sample_rate=_parse_int(data.get("sample_rate")),
            channels=_parse_int(data.get("channels")),
            channel_layout=_parse_string(data.get("channel_layout")),
            sample_format=_parse_string(data.get("sample_fmt")),
        )

    if codec_type == "subtitle":
        return SubtitleStream(**common)

    return MediaStream(**common)


def parse_media_info(data: dict[str, Any]) -> MediaInfo:
    """Convert raw FFprobe output into typed media information."""

    if not isinstance(data, dict):
        raise FFprobeParseError("Invalid media information structure.")

    format_data = data.get("format")
    streams_data = data.get("streams", [])

    if not isinstance(format_data, dict):
        raise FFprobeParseError("Invalid or missing media format.")

    if not isinstance(streams_data, list):
        raise FFprobeParseError("Invalid media stream collection.")

    streams: list[MediaStream] = []

    for stream_data in streams_data:
        if not isinstance(stream_data, dict):
            raise FFprobeParseError("Invalid media stream structure.")

        streams.append(_parse_stream(stream_data))

    return MediaInfo(
        format=_parse_format(format_data),
        streams=tuple(streams),
    )