"""Tests for machine-readable yt-dlp progress."""

import json

from dataclasses import FrozenInstanceError

import pytest

from xenon.engines.ytdlp_command import (
    DOWNLOAD_PROGRESS_PREFIX,
)
from xenon.engines.ytdlp_progress import (
    YtDlpProgress,
    YtDlpProgressParser,
)


@pytest.fixture
def parser():
    return YtDlpProgressParser()


def record(**values):
    return (
        DOWNLOAD_PROGRESS_PREFIX
        + json.dumps(
            {
                "status": "downloading",
                **values,
            }
        )
    )


def test_complete_record(parser):
    progress = parser.feed(
        record(
            downloaded_bytes=500,
            total_bytes=1000,
            total_bytes_estimate=1200,
            speed=250.5,
            eta=2.5,
            fragment_index=5,
            fragment_count=10,
        )
    )

    assert progress is not None
    assert progress.downloaded_bytes == 500
    assert progress.total_bytes == 1000
    assert progress.total_bytes_estimate == 1200
    assert progress.speed == 250.5
    assert progress.eta == 2.5
    assert progress.fragment_index == 5
    assert progress.fragment_count == 10
    assert not progress.ended


def test_finished_record(parser):
    progress = parser.feed(
        record(status="finished")
    )

    assert progress is not None
    assert progress.ended


def test_progress_is_frozen():
    progress = YtDlpProgress()

    with pytest.raises(FrozenInstanceError):
        setattr(progress, "ended", True)


def test_empty_record(parser):
    assert parser.feed(
        record()
    ) == YtDlpProgress()


def test_records_are_independent(parser):
    first = parser.feed(
        record(downloaded_bytes=100)
    )

    second = parser.feed(record())

    assert first is not None
    assert second is not None
    assert first.downloaded_bytes == 100
    assert second.downloaded_bytes is None


def test_surrounding_whitespace(parser):
    progress = parser.feed(
        "  " + record() + "\r\n"
    )

    assert progress == YtDlpProgress()


def test_unknown_fields(parser):
    progress = parser.feed(
        record(
            unknown="value",
            another_field=123,
        )
    )

    assert progress == YtDlpProgress()


@pytest.mark.parametrize(
    "line",
    [
        "",
        " ",
        "[download] 50%",
        "[youtube] Extracting URL",
        "unrelated output",
        '{"status":"downloading"}',
        "prefix:xenon-progress:{}",
    ],
)
def test_unrelated_output(parser, line):
    assert parser.feed(line) is None


@pytest.mark.parametrize(
    "payload",
    [
        "",
        "{",
        "}",
        "invalid",
        '{"status":',
        "null",
        "true",
        "123",
        "[]",
        '"downloading"',
        "{}",
    ],
)
def test_invalid_payload(parser, payload):
    assert parser.feed(
        DOWNLOAD_PROGRESS_PREFIX + payload
    ) is None


@pytest.mark.parametrize(
    "status",
    [
        None,
        "",
        "unknown",
        "error",
        "processing",
        "Downloading",
        True,
        123,
        [],
        {},
    ],
)
def test_invalid_status(parser, status):
    assert parser.feed(
        record(status=status)
    ) is None


@pytest.mark.parametrize(
    "field",
    [
        "downloaded_bytes",
        "total_bytes",
        "total_bytes_estimate",
        "fragment_index",
        "fragment_count",
    ],
)
@pytest.mark.parametrize(
    "value",
    [
        None,
        "",
        "N/A",
        "null",
        "123",
        -1,
        1.5,
        1.0,
        True,
        False,
        [],
        {},
        float("nan"),
        float("inf"),
        float("-inf"),
    ],
)
def test_invalid_integer_values(
    parser,
    field,
    value,
):
    progress = parser.feed(
        record(**{field: value})
    )

    assert progress is not None
    assert getattr(progress, field) is None


@pytest.mark.parametrize(
    "field",
    [
        "downloaded_bytes",
        "total_bytes",
        "total_bytes_estimate",
        "fragment_index",
        "fragment_count",
    ],
)
@pytest.mark.parametrize(
    "value",
    [0, 1, 1000, 2**40],
)
def test_valid_integer_values(
    parser,
    field,
    value,
):
    progress = parser.feed(
        record(**{field: value})
    )

    assert progress is not None
    assert getattr(progress, field) == value


@pytest.mark.parametrize(
    "field",
    ["speed", "eta"],
)
@pytest.mark.parametrize(
    "value",
    [
        None,
        "",
        "N/A",
        "null",
        "12.5",
        -1,
        -0.5,
        True,
        False,
        [],
        {},
        float("nan"),
        float("inf"),
        float("-inf"),
        10**400,
    ],
)
def test_invalid_float_values(
    parser,
    field,
    value,
):
    progress = parser.feed(
        record(**{field: value})
    )

    assert progress is not None
    assert getattr(progress, field) is None


@pytest.mark.parametrize(
    "field",
    ["speed", "eta"],
)
@pytest.mark.parametrize(
    "value",
    [0, 1, 0.5, 1234.56],
)
def test_valid_float_values(
    parser,
    field,
    value,
):
    progress = parser.feed(
        record(**{field: value})
    )

    assert progress is not None

    result = getattr(progress, field)

    assert result == value
    assert type(result) is float


def test_deeply_nested_payload(parser):
    payload = "[" * 2000 + "]" * 2000

    assert parser.feed(
        DOWNLOAD_PROGRESS_PREFIX + payload
    ) is None


@pytest.mark.parametrize(
    ("total", "estimate", "expected"),
    [
        (100, 200, 100),
        (100, None, 100),
        (None, 200, 200),
        (0, 200, 200),
        (-1, 200, 200),
        (None, None, None),
        (None, 0, None),
        (0, 0, None),
        (None, -1, None),
    ],
)
def test_expected_bytes(
    total,
    estimate,
    expected,
):
    progress = YtDlpProgress(
        total_bytes=total,
        total_bytes_estimate=estimate,
    )

    assert progress.expected_bytes == expected


@pytest.mark.parametrize(
    ("total", "estimate", "expected"),
    [
        (100, 200, False),
        (100, None, False),
        (None, 200, True),
        (0, 200, True),
        (-1, 200, True),
        (None, None, False),
        (None, 0, False),
        (None, -1, False),
    ],
)
def test_is_size_estimated(
    total,
    estimate,
    expected,
):
    progress = YtDlpProgress(
        total_bytes=total,
        total_bytes_estimate=estimate,
    )

    assert progress.is_size_estimated is expected


@pytest.mark.parametrize(
    ("downloaded", "total", "expected"),
    [
        (0, 100, 0),
        (25, 100, 25),
        (50, 100, 50),
        (75, 100, 75),
        (99, 100, 99),
        (100, 100, 99),
        (150, 100, 99),
        (-1, 100, 0),
        (None, 100, None),
        (50, None, None),
        (50, 0, None),
        (50, -1, None),
        (None, None, None),
    ],
)
def test_byte_percentage(
    downloaded,
    total,
    expected,
):
    progress = YtDlpProgress(
        downloaded_bytes=downloaded,
        total_bytes=total,
    )

    assert progress.percentage() == expected


@pytest.mark.parametrize(
    ("downloaded", "estimate", "expected"),
    [
        (0, 100, 0),
        (50, 100, 50),
        (100, 100, 99),
        (150, 100, 99),
        (None, 100, None),
        (50, None, None),
        (50, 0, None),
    ],
)
def test_estimated_percentage(
    downloaded,
    estimate,
    expected,
):
    progress = YtDlpProgress(
        downloaded_bytes=downloaded,
        total_bytes_estimate=estimate,
    )

    assert progress.percentage() == expected


@pytest.mark.parametrize(
    ("index", "count", "expected"),
    [
        (0, 10, 0),
        (1, 10, 10),
        (5, 10, 50),
        (10, 10, 99),
        (20, 10, 99),
        (-1, 10, 0),
        (None, 10, None),
        (5, None, None),
        (5, 0, None),
        (5, -1, None),
    ],
)
def test_fragment_percentage(
    index,
    count,
    expected,
):
    progress = YtDlpProgress(
        fragment_index=index,
        fragment_count=count,
    )

    assert progress.percentage() == expected


def test_exact_total_has_priority():
    progress = YtDlpProgress(
        downloaded_bytes=50,
        total_bytes=100,
        total_bytes_estimate=200,
    )

    assert progress.percentage() == 50


def test_byte_percentage_has_priority():
    progress = YtDlpProgress(
        downloaded_bytes=25,
        total_bytes=100,
        fragment_index=5,
        fragment_count=10,
    )

    assert progress.percentage() == 25


def test_estimated_bytes_have_priority():
    progress = YtDlpProgress(
        downloaded_bytes=25,
        total_bytes_estimate=100,
        fragment_index=5,
        fragment_count=10,
    )

    assert progress.percentage() == 25


def test_fragment_fallback_without_downloaded_bytes():
    progress = YtDlpProgress(
        total_bytes=100,
        fragment_index=5,
        fragment_count=10,
    )

    assert progress.percentage() == 50


def test_fragment_fallback_without_total_bytes():
    progress = YtDlpProgress(
        downloaded_bytes=50,
        fragment_index=5,
        fragment_count=10,
    )

    assert progress.percentage() == 50


def test_finished_does_not_report_completion():
    progress = YtDlpProgress(
        downloaded_bytes=100,
        total_bytes=100,
        ended=True,
    )

    assert progress.percentage() == 99


def test_finished_without_size():
    progress = YtDlpProgress(
        ended=True,
    )

    assert progress.percentage() is None


def test_large_integer_percentage():
    progress = YtDlpProgress(
        downloaded_bytes=10**400,
        total_bytes=2 * 10**400,
    )

    assert progress.percentage() == 50


def test_large_integer_percentage_clamped():
    progress = YtDlpProgress(
        downloaded_bytes=10**400,
        total_bytes=1,
    )

    assert progress.percentage() == 99