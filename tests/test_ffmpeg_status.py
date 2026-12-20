"""Tests for the FFmpeg availability panel."""

from unittest.mock import Mock

import pytest

from xenon.core.event_types import (
    FFmpegAvailabilityChanged,
)
from xenon.core.events import EventBus
from xenon.core.tool_availability import (
    FFmpegAvailability,
    ToolAvailabilityStatus,
)
from xenon.gui.components.ffmpeg_status import (
    FFmpegStatusPanel,
)
from xenon.services.ffmpeg_availability import (
    FFmpegAvailabilityService,
)
from xenon.tools.ffmpeg_locator import (
    FFmpegInstallation,
)


@pytest.fixture
def status_panel(qt_app):
    event_bus = EventBus()

    service = Mock(spec=FFmpegAvailabilityService)

    service.availability = FFmpegAvailability()

    panel = FFmpegStatusPanel(
        event_bus=event_bus,
        availability_service=service,
    )

    yield panel, service, event_bus

    panel.dispose()
    panel.close()
    panel.deleteLater()


def update_availability(
    service,
    event_bus,
    availability,
):
    service.availability = availability

    event_bus.publish(
        FFmpegAvailabilityChanged()
    )


def test_initial_status(status_panel):
    panel, _, _ = status_panel

    assert panel._status_label.text() == "unchecked"

    assert panel._refresh_button.isEnabled()

    assert panel._source_label.isHidden()
    assert panel._path_label.isHidden()


def test_checking_status(status_panel):
    panel, service, event_bus = status_panel

    update_availability(
        service,
        event_bus,
        FFmpegAvailability(
            status=ToolAvailabilityStatus.CHECKING,
        ),
    )

    assert panel._status_label.text() == "checking"

    assert not panel._refresh_button.isEnabled()


def test_available_status(status_panel, tmp_path):
    panel, service, event_bus = status_panel

    installation = FFmpegInstallation(
        directory=tmp_path,
        ffmpeg_path=tmp_path / "ffmpeg.exe",
        ffprobe_path=tmp_path / "ffprobe.exe",
        source="path",
    )

    update_availability(
        service,
        event_bus,
        FFmpegAvailability(
            status=ToolAvailabilityStatus.AVAILABLE,
            installation=installation,
        ),
    )

    assert panel._status_label.text() == "available"

    assert panel._source_label.text() == "source: path"

    assert panel._path_label.text() == str(tmp_path)

    assert not panel._source_label.isHidden()
    assert not panel._path_label.isHidden()

    assert panel._refresh_button.isEnabled()


def test_unavailable_status(status_panel):
    panel, service, event_bus = status_panel

    update_availability(
        service,
        event_bus,
        FFmpegAvailability(
            status=ToolAvailabilityStatus.UNAVAILABLE,
        ),
    )

    assert panel._status_label.text() == "unavailable"

    assert panel._source_label.isHidden()
    assert panel._path_label.isHidden()

    assert panel._refresh_button.isEnabled()


def test_error_status(status_panel):
    panel, service, event_bus = status_panel

    update_availability(
        service,
        event_bus,
        FFmpegAvailability(
            status=ToolAvailabilityStatus.ERROR,
            error="discovery failed",
        ),
    )

    assert panel._status_label.text() == "error"

    assert (
        panel._description_label.text()
        == "discovery failed"
    )


def test_refresh_requests_discovery(status_panel):
    panel, service, _ = status_panel

    panel._refresh_button.click()

    service.refresh.assert_called_once_with()


def test_status_style_property(status_panel):
    panel, service, event_bus = status_panel

    update_availability(
        service,
        event_bus,
        FFmpegAvailability(
            status=ToolAvailabilityStatus.UNAVAILABLE,
        ),
    )

    assert (
        panel._status_label.property(
            "availabilityStatus"
        )
        == "unavailable"
    )


def test_refresh_hides_previous_installation(
    status_panel,
    tmp_path,
):
    panel, service, event_bus = status_panel

    installation = FFmpegInstallation(
        directory=tmp_path,
        ffmpeg_path=tmp_path / "ffmpeg.exe",
        ffprobe_path=tmp_path / "ffprobe.exe",
        source="path",
    )

    update_availability(
        service,
        event_bus,
        FFmpegAvailability(
            status=ToolAvailabilityStatus.AVAILABLE,
            installation=installation,
        ),
    )

    update_availability(
        service,
        event_bus,
        FFmpegAvailability(
            status=ToolAvailabilityStatus.CHECKING,
        ),
    )

    assert panel._source_label.isHidden()
    assert panel._path_label.isHidden()

    assert panel._source_label.text() == ""
    assert panel._path_label.text() == ""


def test_dispose(status_panel):
    panel, _, _ = status_panel

    panel.dispose()

    assert not panel._subscription.active