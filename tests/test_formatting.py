"""Tests for media presentation formatting."""

import pytest

from xenon.gui.formatting import (
    format_bit_rate,
    format_duration,
    format_file_size,
    format_frame_rate,
    format_resolution,
    format_sample_rate,
    format_value,
)


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (None, "—"),
        (0, "00:00:00.000"),
        (1.5, "00:00:01.500"),
        (3661.125, "01:01:01.125"),
        (59.9999, "00:01:00.000"),
    ],
)
def test_format_duration(value, expected):
    assert format_duration(value) == expected


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (None, "—"),
        (0, "0 B"),
        (1023, "1,023 B"),
        (1024, "1.00 KiB"),
        (1024**2, "1.00 MiB"),
        (1024**3, "1.00 GiB"),
        (1024**4, "1.00 TiB"),
    ],
)
def test_format_file_size(value, expected):
    assert format_file_size(value) == expected


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (None, "—"),
        (500, "500 bps"),
        (128_000, "128.00 kbps"),
        (1_536_000, "1.54 Mbps"),
    ],
)
def test_format_bit_rate(value, expected):
    assert format_bit_rate(value) == expected


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (None, "—"),
        (24, "24 fps"),
        (24000 / 1001, "23.976 fps"),
        (29.97, "29.97 fps"),
    ],
)
def test_format_frame_rate(value, expected):
    assert format_frame_rate(value) == expected


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (None, "—"),
        (48000, "48,000 Hz"),
        (44100, "44,100 Hz"),
    ],
)
def test_format_sample_rate(value, expected):
    assert format_sample_rate(value) == expected


@pytest.mark.parametrize(
    ("width", "height", "expected"),
    [
        (1920, 1080, "1920 × 1080"),
        (None, 1080, "—"),
        (1920, None, "—"),
        (None, None, "—"),
    ],
)
def test_format_resolution(width, height, expected):
    assert format_resolution(width, height) == expected


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (None, "—"),
        ("", "—"),
        (0, "0"),
        ("hevc", "hevc"),
    ],
)
def test_format_value(value, expected):
    assert format_value(value) == expected