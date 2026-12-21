"""Tests for structural download request validation."""

from dataclasses import replace
from pathlib import Path

import pytest

from xenon.core.download import (
    DownloadMode,
    DownloadRequest,
)
from xenon.core.download_validation import (
    validate_download_request,
    validate_download_url,
)
from xenon.core.errors import ValidationError


@pytest.fixture
def request_model():
    return DownloadRequest(
        url="https://example.com/media",
        output_path=Path("output.mp4"),
    )


@pytest.mark.parametrize(
    "url",
    [
        "https://example.com/media",
        "http://example.com/media",
        "https://example.com/media?id=123",
        "https://example.com/media#section",
        "https://example.com:8443/media",
        "https://example.com/my%20video",
        "https://[2001:db8::1]/media",
        "HTTPS://example.com/media",
    ],
)
def test_valid_download_url(url):
    validate_download_url(url)


@pytest.mark.parametrize(
    "url",
    [
        "",
        None,
        123,
        "example.com/media",
        "//example.com/media",
        "file:///C:/media.mp4",
        "ftp://example.com/media",
        "data:text/plain,media",
        "javascript:alert(1)",
        "https://",
        "https:///media",
        " https://example.com/media",
        "https://example.com/media ",
        "https://example.com/my video",
        "https://example.com/\nmedia",
        "https://example.com/\tmedia",
        "https://example.com/\x00media",
        "https://example.com/\x7fmedia",
        "https://example.com\\media",
        "https://user@example.com/media",
        "https://user:password@example.com/media",
        "https://example.com:invalid/media",
        "https://example.com:65536/media",
        "https://example.com:0/media",
        "https://[invalid/media",
    ],
)
def test_invalid_download_url(url):
    with pytest.raises(ValidationError):
        validate_download_url(url)


def test_default_request_is_valid(request_model):
    validate_download_request(request_model)


@pytest.mark.parametrize(
    "mode",
    list(DownloadMode),
)
def test_automatic_format_selection(
    request_model,
    mode,
):
    request = replace(
        request_model,
        mode=mode,
    )

    validate_download_request(request)


@pytest.mark.parametrize(
    ("mode", "format_ids"),
    [
        (DownloadMode.VIDEO_AUDIO, ("18",)),
        (DownloadMode.VIDEO_AUDIO, ("137", "140")),
        (DownloadMode.VIDEO_ONLY, ("137",)),
        (DownloadMode.AUDIO_ONLY, ("140",)),
        (DownloadMode.AUDIO_ONLY, ("audio-main",)),
        (DownloadMode.VIDEO_ONLY, ("video_1080p",)),
        (DownloadMode.VIDEO_ONLY, ("video.1080",)),
    ],
)
def test_valid_explicit_formats(
    request_model,
    mode,
    format_ids,
):
    request = replace(
        request_model,
        mode=mode,
        format_ids=format_ids,
    )

    validate_download_request(request)


@pytest.mark.parametrize(
    "format_ids",
    [
        ("",),
        (" ",),
        ("137+140",),
        ("best/worst",),
        ("best[height=1080]",),
        ("137,140",),
        ("-137",),
        ("137\n140",),
        ("137\x00",),
        ("137 140",),
        (123,),
        (None,),
        ["137"],
        "137",
        None,
    ],
)
def test_invalid_format_ids(
    request_model,
    format_ids,
):
    request = replace(
        request_model,
        format_ids=format_ids,
    )

    with pytest.raises(ValidationError):
        validate_download_request(request)


@pytest.mark.parametrize(
    ("mode", "format_ids"),
    [
        (
            DownloadMode.VIDEO_AUDIO,
            ("137", "140", "141"),
        ),
        (
            DownloadMode.VIDEO_ONLY,
            ("137", "138"),
        ),
        (
            DownloadMode.AUDIO_ONLY,
            ("140", "141"),
        ),
    ],
)
def test_too_many_format_ids(
    request_model,
    mode,
    format_ids,
):
    request = replace(
        request_model,
        mode=mode,
        format_ids=format_ids,
    )

    with pytest.raises(
        ValidationError,
        match="Too many formats",
    ):
        validate_download_request(request)


def test_duplicate_format_ids(request_model):
    request = replace(
        request_model,
        format_ids=("137", "137"),
    )

    with pytest.raises(
        ValidationError,
        match="Duplicate format IDs",
    ):
        validate_download_request(request)


@pytest.mark.parametrize(
    "mode",
    [
        None,
        "audio",
        1,
        True,
    ],
)
def test_invalid_download_mode(
    request_model,
    mode,
):
    request = replace(
        request_model,
        mode=mode,
    )

    with pytest.raises(
        ValidationError,
        match="download mode",
    ):
        validate_download_request(request)


@pytest.mark.parametrize(
    "overwrite",
    [
        None,
        0,
        1,
        "true",
    ],
)
def test_invalid_overwrite_permission(
    request_model,
    overwrite,
):
    request = replace(
        request_model,
        overwrite=overwrite,
    )

    with pytest.raises(
        ValidationError,
        match="Overwrite permission",
    ):
        validate_download_request(request)


@pytest.mark.parametrize(
    "output_path",
    [
        Path("output.mp4"),
        Path("downloads") / "output.webm",
        Path("my media.mkv"),
        Path("audio.m4a"),
    ],
)
def test_valid_output_path(
    request_model,
    output_path,
):
    request = replace(
        request_model,
        output_path=output_path,
    )

    validate_download_request(request)


@pytest.mark.parametrize(
    "output_path",
    [
        None,
        "output.mp4",
        Path("."),
        Path(".."),
        Path("output"),
        Path("CON.mp4"),
        Path("NUL.mp4"),
        Path("COM1.mp4"),
        Path("invalid?.mp4"),
        Path("invalid*.mp4"),
        Path("output.mp4."),
        Path("output.mp4 "),
        Path(r"\\server\share\output.mp4"),
        Path(r"C:output.mp4"),
        Path(r"\output.mp4"),
    ],
)
def test_invalid_output_path(
    request_model,
    output_path,
):
    request = replace(
        request_model,
        output_path=output_path,
    )

    with pytest.raises(ValidationError):
        validate_download_request(request)


def test_overwrite_permission_allowed(request_model):
    request = replace(
        request_model,
        overwrite=True,
    )

    validate_download_request(request)


def test_validation_does_not_create_output(
    request_model,
    tmp_path,
):
    output_path = (
        tmp_path / "missing" / "output.mp4"
    )

    request = replace(
        request_model,
        output_path=output_path,
    )

    validate_download_request(request)

    assert not output_path.exists()
    assert not output_path.parent.exists()