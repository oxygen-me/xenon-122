"""Tests for external tool availability models."""

from xenon.core.tool_availability import (
    FFmpegAvailability,
    ToolAvailabilityStatus,
)
from xenon.tools.ffmpeg_locator import (
    FFmpegInstallation,
)


def test_default_availability():
    availability = FFmpegAvailability()

    assert (
        availability.status
        == ToolAvailabilityStatus.UNCHECKED
    )

    assert availability.installation is None
    assert availability.error is None
    assert not availability.is_available
    assert not availability.is_checking


def test_checking_availability():
    availability = FFmpegAvailability(
        status=ToolAvailabilityStatus.CHECKING,
    )

    assert availability.is_checking
    assert not availability.is_available


def test_available_installation(tmp_path):
    installation = FFmpegInstallation(
        directory=tmp_path,
        ffmpeg_path=tmp_path / "ffmpeg.exe",
        ffprobe_path=tmp_path / "ffprobe.exe",
        source="path",
    )

    availability = FFmpegAvailability(
        status=ToolAvailabilityStatus.AVAILABLE,
        installation=installation,
    )

    assert availability.is_available
    assert not availability.is_checking


def test_available_without_installation():
    availability = FFmpegAvailability(
        status=ToolAvailabilityStatus.AVAILABLE,
    )

    assert not availability.is_available


def test_unavailable_installation():
    availability = FFmpegAvailability(
        status=ToolAvailabilityStatus.UNAVAILABLE,
    )

    assert not availability.is_available
    assert not availability.is_checking


def test_discovery_error():
    availability = FFmpegAvailability(
        status=ToolAvailabilityStatus.ERROR,
        error="discovery failed",
    )

    assert availability.error == "discovery failed"
    assert not availability.is_available