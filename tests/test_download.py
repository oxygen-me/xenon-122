"""Tests for media download models."""

from dataclasses import FrozenInstanceError
from pathlib import Path

import pytest

from xenon.core.download import (
    DownloadMode,
    DownloadRequest,
    DownloadResult,
)


def test_download_request_defaults():
    request = DownloadRequest(
        url="https://example.com/media",
        output_path=Path("output.mp4"),
    )

    assert request.mode == DownloadMode.VIDEO_AUDIO
    assert request.format_ids == ()
    assert not request.overwrite


@pytest.mark.parametrize(
    "mode",
    list(DownloadMode),
)
def test_download_request_modes(mode):
    request = DownloadRequest(
        url="https://example.com/media",
        output_path=Path("output.mp4"),
        mode=mode,
    )

    assert request.mode == mode


def test_explicit_format_selection():
    request = DownloadRequest(
        url="https://example.com/media",
        output_path=Path("output.mkv"),
        format_ids=("137", "140"),
    )

    assert request.format_ids == ("137", "140")


def test_download_request_overwrite():
    request = DownloadRequest(
        url="https://example.com/media",
        output_path=Path("output.mp4"),
        overwrite=True,
    )

    assert request.overwrite


def test_download_request_is_immutable():
    request = DownloadRequest(
        url="https://example.com/media",
        output_path=Path("output.mp4"),
    )

    with pytest.raises(FrozenInstanceError):
        setattr(request, "overwrite", True)


def test_download_result_fields():
    result = DownloadResult(
        url="https://example.com/media",
        output_path=Path("output.mp4"),
        output_size=4096,
        elapsed_time=2.5,
    )

    assert result.url == "https://example.com/media"
    assert result.output_path == Path("output.mp4")
    assert result.output_size == 4096
    assert result.elapsed_time == 2.5


def test_download_result_is_immutable():
    result = DownloadResult(
        url="https://example.com/media",
        output_path=Path("output.mp4"),
        output_size=4096,
        elapsed_time=2.5,
    )

    with pytest.raises(FrozenInstanceError):
        setattr(result, "output_size", 8192)