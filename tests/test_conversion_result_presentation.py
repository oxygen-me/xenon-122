"""Tests for conversion result presentation."""

import pytest

from xenon.core.conversion import ConversionResult

from xenon.gui.conversion_presentation import (
    format_output_size,
    format_elapsed_time,
    format_conversion_result,
)


@pytest.mark.parametrize(
    ("size", "expected"),
    [
        (0, "0 bytes"),
        (1, "1 byte"),
        (512, "512 bytes"),
        (1023, "1,023 bytes"),
        (1024, "1.00 KiB"),
        (1536, "1.50 KiB"),
        (4096, "4.00 KiB"),
        (1024**2, "1.00 MiB"),
        (1024**3, "1.00 GiB"),
        (1024**4, "1.00 TiB"),
    ],
)
def test_format_output_size(size, expected):
    assert format_output_size(size) == expected


def test_negative_output_size():
    with pytest.raises(ValueError):
        format_output_size(-1)


@pytest.mark.parametrize(
    ("seconds", "expected"),
    [
        (0, "0.00 s"),
        (0.125, "0.12 s"),
        (2.5, "2.50 s"),
        (59.99, "59.99 s"),
        (59.999, "1 min 00.00 s"),
        (60, "1 min 00.00 s"),
        (72.35, "1 min 12.35 s"),
        (3599.999, "1 h 00 min 00.00 s"),
        (3600, "1 h 00 min 00.00 s"),
        (3661.25, "1 h 01 min 01.25 s"),
    ],
)
def test_format_elapsed_time(seconds, expected):
    assert format_elapsed_time(seconds) == expected


@pytest.mark.parametrize(
    "seconds",
    [
        -1,
        float("nan"),
        float("inf"),
        float("-inf"),
    ],
)
def test_invalid_elapsed_time(seconds):
    with pytest.raises(ValueError):
        format_elapsed_time(seconds)


def test_format_conversion_result(tmp_path):
    result = ConversionResult(
        input_path=tmp_path / "input.mkv",
        output_path=tmp_path / "output.mp4",
        output_size=4096,
        elapsed_time=2.5,
    )

    assert format_conversion_result(result) == (
        f"output: {result.output_path}\n"
        "size: 4.00 KiB\n"
        "elapsed: 2.50 s"
    )