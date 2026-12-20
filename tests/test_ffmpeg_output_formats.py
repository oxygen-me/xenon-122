"""Tests for supported FFmpeg output formats."""

from pathlib import Path

import pytest

from xenon.core.conversion import ConversionRequest
from xenon.core.errors import ValidationError
from xenon.engines.ffmpeg_output_formats import (
    resolve_output_format,
)


@pytest.mark.parametrize(
    ("filename", "expected"),
    [
        ("output.mp4", "mp4"),
        ("output.MP4", "mp4"),
        ("output.mkv", "matroska"),
        ("output.m4a", "ipod"),
        ("output.webm", "webm"),
        ("output.mp3", "mp3"),
        ("output.wav", "wav"),
        ("output.flac", "flac"),
        ("output.opus", "opus"),
        ("output.aac", "adts"),
        ("output.ts", "mpegts"),
        ("output.mov", "mov"),
    ],
)
def test_inferred_output_format(filename, expected):
    request = ConversionRequest(
        input_path=Path("input.mkv"),
        output_path=Path(filename),
    )

    assert resolve_output_format(request) == expected


@pytest.mark.parametrize(
    "filename",
    [
        "output",
        "output.unknown",
        "output.m3u8",
        "output.mpd",
        "output.png",
    ],
)
def test_unsupported_extension(filename):
    request = ConversionRequest(
        input_path=Path("input.mkv"),
        output_path=Path(filename),
    )

    with pytest.raises(ValidationError):
        resolve_output_format(request)


def test_explicit_container():
    request = ConversionRequest(
        input_path=Path("input.mkv"),
        output_path=Path("output"),
        container="mp4",
    )

    assert resolve_output_format(request) == "mp4"


@pytest.mark.parametrize(
    "container",
    ["hls", "dash", "segment", "image2", "tee"],
)
def test_unsupported_explicit_container(container):
    request = ConversionRequest(
        input_path=Path("input.mkv"),
        output_path=Path("output.mp4"),
        container=container,
    )

    with pytest.raises(ValidationError):
        resolve_output_format(request)