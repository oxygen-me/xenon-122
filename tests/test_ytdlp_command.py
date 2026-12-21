"""Tests for yt-dlp download command generation."""

from pathlib import Path

import pytest

from xenon.core.errors import ValidationError
from xenon.engines.ytdlp_command import (
    DOWNLOAD_PROGRESS_PREFIX,
    DOWNLOAD_PROGRESS_TEMPLATE,
    YtDlpCommandBuilder,
)


EXECUTABLE = Path("yt-dlp.exe")
URL = "https://example.com/media"


@pytest.fixture
def builder():
    return YtDlpCommandBuilder()


@pytest.fixture
def output_path(tmp_path):
    return tmp_path / "source.mp4"


def argument_value(arguments, option):
    index = arguments.index(option)

    return arguments[index + 1]


def test_complete_download_command(
    builder,
    output_path,
):
    assert builder.build(
        EXECUTABLE,
        URL,
        "137",
        output_path,
    ) == [
        str(EXECUTABLE),
        "--ignore-config",
        "--no-plugin-dirs",
        "--no-cache-dir",
        "--no-playlist",
        "--no-simulate",
        "--no-color",
        "--encoding",
        "utf-8",
        "--socket-timeout",
        "15",
        "--retries",
        "2",
        "--extractor-retries",
        "2",
        "--fragment-retries",
        "2",
        "--abort-on-unavailable-fragments",
        "--no-overwrites",
        "--no-continue",
        "--part",
        "--no-mtime",
        "--newline",
        "--progress",
        "--progress-delta",
        "0.1",
        "--output-na-placeholder",
        "null",
        "--progress-template",
        DOWNLOAD_PROGRESS_TEMPLATE,
        "--format",
        "best*[format_id=137]",
        "--output",
        str(output_path),
        "--",
        URL,
    ]


@pytest.mark.parametrize(
    "format_id",
    [
        "137",
        "140",
        "00137",
        "audio-en",
        "custom.1",
        "custom_1",
        "best",
        "worst",
        "all",
        "mp4",
    ],
)
def test_exact_format_selection(
    builder,
    output_path,
    format_id,
):
    arguments = builder.build(
        EXECUTABLE,
        URL,
        format_id,
        output_path,
    )

    assert argument_value(
        arguments,
        "--format",
    ) == f"best*[format_id={format_id}]"


def test_ffmpeg_location(
    builder,
    output_path,
    tmp_path,
):
    ffmpeg_path = (
        tmp_path / "FFmpeg" / "ffmpeg.exe"
    )

    arguments = builder.build(
        EXECUTABLE,
        URL,
        "137",
        output_path,
        ffmpeg_path=ffmpeg_path,
    )

    assert argument_value(
        arguments,
        "--ffmpeg-location",
    ) == str(ffmpeg_path)

    assert arguments[-2:] == [
        "--",
        URL,
    ]


def test_ffmpeg_location_omitted(
    builder,
    output_path,
):
    arguments = builder.build(
        EXECUTABLE,
        URL,
        "137",
        output_path,
    )

    assert "--ffmpeg-location" not in arguments


def test_paths_with_spaces(
    builder,
    tmp_path,
):
    executable = Path(
        "Program Files/yt-dlp/yt-dlp.exe"
    )

    output_path = (
        tmp_path
        / "temporary media"
        / "source video.mp4"
    )

    ffmpeg_path = (
        tmp_path
        / "FFmpeg tools"
        / "ffmpeg.exe"
    )

    arguments = builder.build(
        executable,
        URL,
        "137",
        output_path,
        ffmpeg_path=ffmpeg_path,
    )

    assert arguments[0] == str(executable)

    assert argument_value(
        arguments,
        "--output",
    ) == str(output_path)

    assert argument_value(
        arguments,
        "--ffmpeg-location",
    ) == str(ffmpeg_path)


def test_unicode_output_path(
    builder,
    tmp_path,
):
    output_path = (
        tmp_path / "動画.mp4"
    )

    arguments = builder.build(
        EXECUTABLE,
        URL,
        "137",
        output_path,
    )

    assert argument_value(
        arguments,
        "--output",
    ) == str(output_path)


@pytest.mark.parametrize(
    ("filename", "expected"),
    [
        (
            "100%.mp4",
            "100%%.mp4",
        ),
        (
            "%(title)s.mp4",
            "%%(title)s.mp4",
        ),
        (
            "%%.mp4",
            "%%%%.mp4",
        ),
        (
            "%(ext)s.mp4",
            "%%(ext)s.mp4",
        ),
    ],
)
def test_output_template_escaping(
    builder,
    tmp_path,
    filename,
    expected,
):
    arguments = builder.build(
        EXECUTABLE,
        URL,
        "137",
        tmp_path / filename,
    )

    assert argument_value(
        arguments,
        "--output",
    ) == str(tmp_path / expected)


def test_parent_directory_template_escaping(
    builder,
    tmp_path,
):
    output_path = (
        tmp_path / "100%" / "source.mp4"
    )

    arguments = builder.build(
        EXECUTABLE,
        URL,
        "137",
        output_path,
    )

    assert argument_value(
        arguments,
        "--output",
    ) == str(
        tmp_path / "100%%" / "source.mp4"
    )


@pytest.mark.parametrize(
    "url",
    [
        None,
        "",
        "example.com/media",
        "ftp://example.com/media",
        "file:///media.mp4",
        "https://",
        "https://example.com/my media",
        "https://user:password@example.com/media",
    ],
)
def test_invalid_download_url(
    builder,
    output_path,
    url,
):
    with pytest.raises(ValidationError):
        builder.build(
            EXECUTABLE,
            url,
            "137",
            output_path,
        )


@pytest.mark.parametrize(
    "format_id",
    [
        None,
        "",
        137,
        True,
        "-137",
        "137+140",
        "137/140",
        "137,140",
        "137[height=720]",
        "137]",
        "137=140",
        "137\n",
        "137\x00",
        "custom format",
    ],
)
def test_invalid_format_id(
    builder,
    output_path,
    format_id,
):
    with pytest.raises(ValidationError):
        builder.build(
            EXECUTABLE,
            URL,
            format_id,
            output_path,
        )


@pytest.mark.parametrize(
    "output_path",
    [
        None,
        "",
        "source.mp4",
        123,
        Path("source.mp4"),
        Path("relative/source.mp4"),
        Path("."),
    ],
)
def test_invalid_output_path(
    builder,
    output_path,
):
    with pytest.raises(ValidationError):
        builder.build(
            EXECUTABLE,
            URL,
            "137",
            output_path,
        )


def test_output_extension_required(
    builder,
    tmp_path,
):
    with pytest.raises(
        ValidationError,
        match="requires an extension",
    ):
        builder.build(
            EXECUTABLE,
            URL,
            "137",
            tmp_path / "source",
        )


@pytest.mark.parametrize(
    "filename",
    [
        "CON.mp4",
        "NUL.mp4",
        "source?.mp4",
        "source*.mp4",
        "source|file.mp4",
    ],
)
def test_invalid_windows_output_filename(
    builder,
    tmp_path,
    filename,
):
    with pytest.raises(ValidationError):
        builder.build(
            EXECUTABLE,
            URL,
            "137",
            tmp_path / filename,
        )


@pytest.mark.parametrize(
    "option",
    [
        "--ignore-config",
        "--no-plugin-dirs",
        "--no-cache-dir",
        "--no-playlist",
        "--no-simulate",
        "--no-color",
        "--no-overwrites",
        "--no-continue",
        "--part",
        "--no-mtime",
        "--newline",
        "--progress",
        "--abort-on-unavailable-fragments",
    ],
)
def test_download_policy(
    builder,
    output_path,
    option,
):
    arguments = builder.build(
        EXECUTABLE,
        URL,
        "137",
        output_path,
    )

    assert arguments.count(option) == 1


@pytest.mark.parametrize(
    "option",
    [
        "--simulate",
        "--skip-download",
        "--dump-single-json",
        "--no-progress",
        "--force-overwrites",
        "--merge-output-format",
        "--remux-video",
        "--recode-video",
        "--extract-audio",
        "--ignore-errors",
    ],
)
def test_unwanted_options_absent(
    builder,
    output_path,
    option,
):
    arguments = builder.build(
        EXECUTABLE,
        URL,
        "137",
        output_path,
    )

    assert option not in arguments


@pytest.mark.parametrize(
    ("option", "expected"),
    [
        ("--encoding", "utf-8"),
        ("--socket-timeout", "15"),
        ("--retries", "2"),
        ("--extractor-retries", "2"),
        ("--fragment-retries", "2"),
        ("--progress-delta", "0.1"),
        ("--output-na-placeholder", "null"),
    ],
)
def test_download_option_values(
    builder,
    output_path,
    option,
    expected,
):
    arguments = builder.build(
        EXECUTABLE,
        URL,
        "137",
        output_path,
    )

    assert argument_value(
        arguments,
        option,
    ) == expected


def test_progress_template_argument(
    builder,
    output_path,
):
    arguments = builder.build(
        EXECUTABLE,
        URL,
        "137",
        output_path,
    )

    assert argument_value(
        arguments,
        "--progress-template",
    ) == DOWNLOAD_PROGRESS_TEMPLATE


def test_progress_template_prefix():
    assert DOWNLOAD_PROGRESS_TEMPLATE.startswith(
        "download:" + DOWNLOAD_PROGRESS_PREFIX
    )


@pytest.mark.parametrize(
    "field",
    [
        "status",
        "downloaded_bytes",
        "total_bytes",
        "total_bytes_estimate",
        "speed",
        "eta",
        "fragment_index",
        "fragment_count",
    ],
)
def test_progress_template_fields(field):
    assert (
        f'"{field}":%(progress.{field})j'
        in DOWNLOAD_PROGRESS_TEMPLATE
    )


def test_url_argument_boundary(
    builder,
    output_path,
):
    url = (
        "https://example.com/media"
        "?first=1&second=2"
    )

    arguments = builder.build(
        EXECUTABLE,
        url,
        "137",
        output_path,
    )

    assert arguments[-2:] == [
        "--",
        url,
    ]

    assert arguments.count("--") == 1


def test_deterministic_command(
    builder,
    output_path,
):
    first = builder.build(
        EXECUTABLE,
        URL,
        "137",
        output_path,
    )

    second = builder.build(
        EXECUTABLE,
        URL,
        "137",
        output_path,
    )

    assert first == second
    assert first is not second


def test_independent_command_arguments(
    builder,
    output_path,
):
    first = builder.build(
        EXECUTABLE,
        URL,
        "137",
        output_path,
    )

    first.clear()

    second = builder.build(
        EXECUTABLE,
        URL,
        "137",
        output_path,
    )

    assert second
    assert second[0] == str(EXECUTABLE)


def test_command_construction_has_no_filesystem_effects(
    builder,
    tmp_path,
):
    output_path = (
        tmp_path
        / "nonexistent"
        / "source.mp4"
    )

    builder.build(
        EXECUTABLE,
        URL,
        "137",
        output_path,
    )

    assert not output_path.exists()
    assert not output_path.parent.exists()


def test_all_command_arguments_are_strings(
    builder,
    output_path,
):
    arguments = builder.build(
        EXECUTABLE,
        URL,
        "137",
        output_path,
    )

    assert all(
        isinstance(argument, str)
        for argument in arguments
    )