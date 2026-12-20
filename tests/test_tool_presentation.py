"""Tests for external tool presentation helpers."""

import pytest

from xenon.core.tool_availability import (
    FFmpegAvailability,
    ToolAvailabilityStatus,
)
from xenon.gui.tool_presentation import (
    format_availability_description,
    format_availability_status,
)


@pytest.mark.parametrize(
    "status",
    list(ToolAvailabilityStatus),
)
def test_format_availability_status(status):
    availability = FFmpegAvailability(
        status=status
    )

    assert (
        format_availability_status(availability)
        == status.name.lower()
    )


@pytest.mark.parametrize(
    ("status", "expected"),
    [
        (
            ToolAvailabilityStatus.UNCHECKED,
            "FFmpeg availability has not been checked.",
        ),
        (
            ToolAvailabilityStatus.CHECKING,
            "Locating and validating FFmpeg and FFprobe...",
        ),
        (
            ToolAvailabilityStatus.AVAILABLE,
            "FFmpeg and FFprobe are available.",
        ),
        (
            ToolAvailabilityStatus.UNAVAILABLE,
            "No valid FFmpeg installation was found.",
        ),
        (
            ToolAvailabilityStatus.ERROR,
            "FFmpeg discovery failed.",
        ),
    ],
)
def test_format_availability_description(
    status,
    expected,
):
    availability = FFmpegAvailability(
        status=status
    )

    assert (
        format_availability_description(availability)
        == expected
    )


def test_custom_discovery_error():
    availability = FFmpegAvailability(
        status=ToolAvailabilityStatus.ERROR,
        error="unexpected discovery error",
    )

    assert (
        format_availability_description(availability)
        == "unexpected discovery error"
    )