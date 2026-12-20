"""Tests for machine-readable FFmpeg progress."""

import pytest

from xenon.engines.ffmpeg_progress import (
    FFmpegProgress,
    FFmpegProgressParser,
)


def test_complete_record():
    parser = FFmpegProgressParser()

    lines = [
        "frame=240",
        "fps=120.00",
        "total_size=1048576",
        "out_time_us=8000000",
        "speed=4.00x",
    ]

    for line in lines:
        assert parser.feed(line) is None

    progress = parser.feed("progress=continue")

    assert progress is not None
    assert progress.frame == 240
    assert progress.fps == 120
    assert progress.output_size == 1048576
    assert progress.output_time == 8
    assert progress.speed == 4
    assert not progress.ended


def test_end_record():
    parser = FFmpegProgressParser()

    progress = parser.feed("progress=end")

    assert progress is not None
    assert progress.ended


def test_records_are_independent():
    parser = FFmpegProgressParser()

    parser.feed("frame=100")
    first = parser.feed("progress=continue")

    second = parser.feed("progress=end")

    assert first is not None
    assert second is not None
    assert first.frame == 100
    assert second.frame is None


def test_unavailable_values():
    parser = FFmpegProgressParser()

    parser.feed("frame=N/A")
    parser.feed("fps=N/A")
    parser.feed("total_size=N/A")
    parser.feed("out_time_us=N/A")
    parser.feed("speed=N/A")

    progress = parser.feed("progress=continue")

    assert progress is not None
    assert progress.frame is None
    assert progress.fps is None
    assert progress.output_size is None
    assert progress.output_time is None
    assert progress.speed is None


@pytest.mark.parametrize(
    "line",
    ["", "invalid", "=", "unrelated output"],
)
def test_invalid_lines(line):
    parser = FFmpegProgressParser()

    assert parser.feed(line) is None


def test_invalid_progress_marker():
    parser = FFmpegProgressParser()

    assert parser.feed("progress=invalid") is None


def test_unknown_fields():
    parser = FFmpegProgressParser()

    parser.feed("unknown=value")

    progress = parser.feed("progress=continue")

    assert progress == FFmpegProgress()


@pytest.mark.parametrize(
    "value",
    ["nan", "inf", "-inf"],
)
def test_nonfinite_values(value):
    parser = FFmpegProgressParser()

    parser.feed(f"fps={value}")
    parser.feed(f"speed={value}x")

    progress = parser.feed("progress=continue")

    assert progress is not None
    assert progress.fps is None
    assert progress.speed is None


@pytest.mark.parametrize(
    ("output_time", "duration", "expected"),
    [
        (0, 10, 0),
        (5, 10, 50),
        (10, 10, 99),
        (20, 10, 99),
        (-1, 10, 0),
        (None, 10, None),
        (5, None, None),
        (5, 0, None),
        (5, -1, None),
        (5, float("nan"), None),
        (5, float("inf"), None),
    ],
)
def test_percentage(
    output_time,
    duration,
    expected,
):
    progress = FFmpegProgress(
        output_time=output_time,
    )

    assert progress.percentage(duration) == expected


def test_end_does_not_report_completion():
    progress = FFmpegProgress(
        output_time=10,
        ended=True,
    )

    assert progress.percentage(10) == 99