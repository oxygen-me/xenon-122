"""Tests for FFmpeg capability availability snapshots."""

from dataclasses import FrozenInstanceError

import pytest

from xenon.core.capability_availability import (
    FFmpegCapabilityAvailability,
)
from xenon.core.ffmpeg_capabilities import (
    FFmpegCapabilities,
)
from xenon.core.tool_availability import (
    ToolAvailabilityStatus,
)
from xenon.tools.ffmpeg_locator import (
    FFmpegInstallation,
)


@pytest.fixture
def installation(tmp_path):
    return FFmpegInstallation(
        directory=tmp_path,
        ffmpeg_path=tmp_path / "ffmpeg.exe",
        ffprobe_path=tmp_path / "ffprobe.exe",
        source="path",
    )


def test_default_snapshot():
    snapshot = FFmpegCapabilityAvailability()

    assert snapshot.status == ToolAvailabilityStatus.UNCHECKED
    assert snapshot.installation is None
    assert snapshot.capabilities is None
    assert snapshot.error is None

    assert not snapshot.is_available
    assert not snapshot.is_checking


def test_available_snapshot(installation):
    capabilities = FFmpegCapabilities()

    snapshot = FFmpegCapabilityAvailability(
        status=ToolAvailabilityStatus.AVAILABLE,
        installation=installation,
        capabilities=capabilities,
    )

    assert snapshot.is_available
    assert not snapshot.is_checking

    assert snapshot.capabilities is capabilities


def test_available_requires_installation():
    snapshot = FFmpegCapabilityAvailability(
        status=ToolAvailabilityStatus.AVAILABLE,
        capabilities=FFmpegCapabilities(),
    )

    assert not snapshot.is_available


def test_available_requires_capabilities(installation):
    snapshot = FFmpegCapabilityAvailability(
        status=ToolAvailabilityStatus.AVAILABLE,
        installation=installation,
    )

    assert not snapshot.is_available


def test_checking_snapshot():
    snapshot = FFmpegCapabilityAvailability(
        status=ToolAvailabilityStatus.CHECKING,
    )

    assert snapshot.is_checking
    assert not snapshot.is_available


def test_unavailable_snapshot():
    snapshot = FFmpegCapabilityAvailability(
        status=ToolAvailabilityStatus.UNAVAILABLE,
    )

    assert not snapshot.is_available
    assert not snapshot.is_checking


def test_error_snapshot():
    snapshot = FFmpegCapabilityAvailability(
        status=ToolAvailabilityStatus.ERROR,
        error="Discovery failed.",
    )

    assert not snapshot.is_available
    assert not snapshot.is_checking
    assert snapshot.error == "Discovery failed."


def test_snapshot_is_immutable():
    snapshot = FFmpegCapabilityAvailability()

    with pytest.raises(FrozenInstanceError):
        setattr(
            snapshot,
            "status",
            ToolAvailabilityStatus.ERROR,
        )