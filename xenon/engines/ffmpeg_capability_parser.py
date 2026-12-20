"""Parsers for FFmpeg capability listings."""

import re

from xenon.core.ffmpeg_capabilities import (
    CodecCapability,
    CodecType,
    FormatCapability,
)


_CODEC_TYPES = {
    "V": CodecType.VIDEO,
    "A": CodecType.AUDIO,
    "S": CodecType.SUBTITLE,
}

_CODEC_PATTERN = re.compile(
    r"^\s*"
    r"(?P<flags>[VAS][A-Z.]{5})"
    r"\s+"
    r"(?P<name>[a-zA-Z0-9_][a-zA-Z0-9_.-]*)"
    r"\s+"
    r"(?P<description>.+?)"
    r"\s*$"
)

_FORMAT_PATTERN = re.compile(
    r"^\s*"
    r"(?P<flags>[DE]{1,2})"
    r"\s+"
    r"(?P<names>[a-zA-Z0-9_][a-zA-Z0-9_.,-]*)"
    r"\s+"
    r"(?P<description>.+?)"
    r"\s*$"
)

_HWACCEL_PATTERN = re.compile(
    r"^[a-zA-Z0-9_][a-zA-Z0-9_.-]*$"
)


def parse_codecs(
    output: str,
) -> tuple[CodecCapability, ...]:
    """Parse an FFmpeg encoder or decoder listing."""

    codecs: list[CodecCapability] = []
    seen: set[str] = set()

    for line in output.splitlines():
        match = _CODEC_PATTERN.fullmatch(line)

        if match is None:
            continue

        flags = match.group("flags")
        name = match.group("name")

        if name in seen:
            continue

        seen.add(name)

        codecs.append(
            CodecCapability(
                name=name,
                codec_type=_CODEC_TYPES[flags[0]],
                description=match.group("description"),
                flags=flags,
            )
        )

    return tuple(codecs)


def parse_formats(
    output: str,
) -> tuple[FormatCapability, ...]:
    """Parse an FFmpeg muxer or demuxer listing."""

    formats: list[FormatCapability] = []
    seen: set[tuple[str, ...]] = set()

    for line in output.splitlines():
        match = _FORMAT_PATTERN.fullmatch(line)

        if match is None:
            continue

        names = tuple(
            name
            for name in match.group("names").split(",")
            if name
        )

        if not names or names in seen:
            continue

        seen.add(names)

        formats.append(
            FormatCapability(
                names=names,
                description=match.group("description"),
            )
        )

    return tuple(formats)


def parse_hardware_accelerators(
    output: str,
) -> tuple[str, ...]:
    """Parse FFmpeg's hardware acceleration listing."""

    accelerators: list[str] = []
    seen: set[str] = set()

    reading_methods = False

    for line in output.splitlines():
        line = line.strip()

        if line == "Hardware acceleration methods:":
            reading_methods = True
            continue

        if not reading_methods:
            continue

        if not _HWACCEL_PATTERN.fullmatch(line):
            continue

        if line in seen:
            continue

        seen.add(line)
        accelerators.append(line)

    return tuple(accelerators)