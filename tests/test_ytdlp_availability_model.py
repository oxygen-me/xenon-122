"""Tests for yt-dlp availability snapshots."""

from dataclasses import FrozenInstanceError

import pytest

from xenon.core.tool_availability import (
    ToolAvailabilityStatus,
    YtDlpAvailability,
)
from xenon.tools.ytdlp_locator import (
    YtDlpInstallation,
)


@pytest.fixture
def installation(tmp_path):
    return YtDlpInstallation(
        executable_path=tmp_path / "yt-dlp.exe",
        version="2026.01.15",
        source="managed",
    )


def test_default_availability():
    availability = YtDlpAvailability()

    assert (
        availability.status
        == ToolAvailabilityStatus.UNCHECKED
    )

    assert availability.installation is None
    assert availability.error is None
    assert not availability.is_available
    assert not availability.is_checking


@pytest.mark.parametrize(
    "status",
    list(ToolAvailabilityStatus),
)
def test_is_checking(status):
    availability = YtDlpAvailability(
        status=status,
    )

    assert availability.is_checking == (
        status == ToolAvailabilityStatus.CHECKING
    )


@pytest.mark.parametrize(
    "status",
    list(ToolAvailabilityStatus),
)
def test_is_available_with_installation(
    status,
    installation,
):
    availability = YtDlpAvailability(
        status=status,
        installation=installation,
    )

    assert availability.is_available == (
        status == ToolAvailabilityStatus.AVAILABLE
    )


@pytest.mark.parametrize(
    "status",
    list(ToolAvailabilityStatus),
)
def test_not_available_without_installation(status):
    availability = YtDlpAvailability(
        status=status,
    )

    assert not availability.is_available


def test_error_message():
    availability = YtDlpAvailability(
        status=ToolAvailabilityStatus.ERROR,
        error="discovery failed",
    )

    assert availability.error == "discovery failed"
    assert not availability.is_available


def test_availability_is_immutable():
    availability = YtDlpAvailability()

    with pytest.raises(FrozenInstanceError):
        setattr(
            availability,
            "status",
            ToolAvailabilityStatus.CHECKING,
        )