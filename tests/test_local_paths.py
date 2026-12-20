"""Tests for local Windows path validation."""

from pathlib import Path

import pytest

from xenon.core.errors import ValidationError
from xenon.core.local_paths import validate_local_path


@pytest.mark.parametrize(
    "path",
    [
        r"C:\media\input.mp4",
        r"D:\media files\output.mkv",
        r"C:\media\日本語.mp4",
        r"C:\media\café.flac",
        r"media\input.mp4",
        "input.wav",
        r"..\media\input.mp4",
        r".\media\input.mp4",
        r"C:\media\file.name.mp4",
        r"C:\media\console.mp4",
        r"C:\media\COM10.mp4",
        r"C:\media\LPT10.mp4",
        r"C:\media\file (1).mp4",
        r"C:\media\.hidden.mp4",
        r"~\media\input.mp4",
    ],
)
def test_supported_paths(path):
    validate_local_path(Path(path))


@pytest.mark.parametrize(
    "path",
    [
        r"\\server\share\input.mp4",
        r"\\?\C:\media\input.mp4",
        r"\\.\PhysicalDrive0",
        r"\\.\NUL",
        r"C:input.mp4",
        r"C:media\input.mp4",
        r"\media\input.mp4",
        r"C:\media\input.mp4:stream",
        r"C:\media\input.mp4::$DATA",
        r"C:\media\CON",
        r"C:\media\CON.mp4",
        r"C:\media\PRN",
        r"C:\media\AUX.wav",
        r"C:\media\NUL.mp4",
        r"C:\media\COM1.mp4",
        r"C:\media\COM9.mp4",
        r"C:\media\LPT1.mp4",
        r"C:\media\LPT9.mp4",
        r"C:\media\COM¹.mp4",
        r"C:\media\LPT².mp4",
        r"C:\media\CONIN$",
        r"C:\media\CONOUT$",
        r"C:\media\con.MP4",
        r"C:\media\NUL .mp4",
        r"C:\media\folder.\input.mp4",
        r"C:\media\folder \input.mp4",
        "output.mp4.",
        "output.mp4 ",
        "output?.mp4",
        "output*.mp4",
        "output|.mp4",
        'output".mp4',
        "output<.mp4",
        "output>.mp4",
        "output\x00.mp4",
        "output\n.mp4",
        "output\t.mp4",
    ],
)
def test_unsupported_paths(path):
    with pytest.raises(ValidationError):
        validate_local_path(Path(path))