"""Tests for capability-aware conversion configuration."""

from unittest.mock import Mock

import pytest

from xenon.core.capability_availability import (
    FFmpegCapabilityAvailability,
)
from xenon.core.conversion import StreamMode
from xenon.core.errors import ValidationError
from xenon.core.event_types import (
    FFmpegCapabilitiesChanged,
)
from xenon.core.events import EventBus
from xenon.core.ffmpeg_capabilities import (
    CodecCapability,
    CodecType,
    FFmpegCapabilities,
    FormatCapability,
)
from xenon.core.tool_availability import (
    ToolAvailabilityStatus,
)
from xenon.gui.pages.convert import ConvertPage
from xenon.services.ffmpeg_capabilities import (
    FFmpegCapabilityService,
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


@pytest.fixture
def capabilities():
    return FFmpegCapabilities(
        encoders=(
            CodecCapability(
                name="libx264",
                codec_type=CodecType.VIDEO,
                description="H.264",
                flags="V.....",
            ),
            CodecCapability(
                name="aac",
                codec_type=CodecType.AUDIO,
                description="AAC",
                flags="A.....",
            ),
            CodecCapability(
                name="mov_text",
                codec_type=CodecType.SUBTITLE,
                description="Timed text",
                flags="S.....",
            ),
        ),
        muxers=(
            FormatCapability(
                names=("mp4",),
                description="MP4",
            ),
            FormatCapability(
                names=("matroska",),
                description="Matroska",
            ),
        ),
    )


@pytest.fixture
def context(qt_app):
    event_bus = EventBus()

    service = Mock(spec=FFmpegCapabilityService)

    service.availability = (
        FFmpegCapabilityAvailability()
    )

    page = ConvertPage(
        event_bus=event_bus,
        capability_service=service,
    )

    yield page, service, event_bus

    page.dispose()
    page.close()
    page.deleteLater()


@pytest.fixture
def input_path(tmp_path):
    path = tmp_path / "input.mkv"
    path.write_bytes(b"media")

    return path


def publish_snapshot(
    context,
    status,
    *,
    installation=None,
    capabilities=None,
    error=None,
):
    _, service, event_bus = context

    service.availability = (
        FFmpegCapabilityAvailability(
            status=status,
            installation=installation,
            capabilities=capabilities,
            error=error,
        )
    )

    event_bus.publish(
        FFmpegCapabilitiesChanged()
    )


def publish_available(
    context,
    installation,
    capabilities,
):
    publish_snapshot(
        context,
        ToolAvailabilityStatus.AVAILABLE,
        installation=installation,
        capabilities=capabilities,
    )


def test_initial_capabilities_unavailable(context):
    page, _, _ = context

    assert not page.capabilities_ready
    assert not page._container_combo.isEnabled()
    assert not page._video_panel.isEnabled()


def test_checking_disables_refresh(context):
    page, _, _ = context

    publish_snapshot(
        context,
        ToolAvailabilityStatus.CHECKING,
    )

    assert not (
        page._capability_refresh_button.isEnabled()
    )


def test_refresh_calls_service(context):
    page, service, _ = context

    page._capability_refresh_button.click()

    service.refresh.assert_called_once_with()


def test_unavailable_status(context):
    page, _, _ = context

    publish_snapshot(
        context,
        ToolAvailabilityStatus.UNAVAILABLE,
    )

    assert not page.capabilities_ready

    assert "unavailable" in (
        page._capability_status.text()
    )


def test_error_status(context):
    page, _, _ = context

    publish_snapshot(
        context,
        ToolAvailabilityStatus.ERROR,
        error="Discovery failed.",
    )

    assert (
        page._capability_status.text()
        == "Discovery failed."
    )


def test_available_capabilities(
    context,
    installation,
    capabilities,
):
    page, _, _ = context

    publish_available(
        context,
        installation,
        capabilities,
    )

    assert page.capabilities_ready
    assert page._container_combo.isEnabled()
    assert page._video_panel.isEnabled()


def test_filters_container_options(
    context,
    installation,
    capabilities,
):
    page, _, _ = context

    publish_available(
        context,
        installation,
        capabilities,
    )

    assert page._container_combo.count() == 3

    extensions = tuple(
        page._container_combo.itemData(index).extension
        for index in range(
            page._container_combo.count()
        )
    )

    assert extensions == (
        ".mp4",
        ".mkv",
        ".mka",
    )


def test_filters_encoder_options(
    context,
    installation,
    capabilities,
):
    page, _, _ = context

    publish_available(
        context,
        installation,
        capabilities,
    )

    assert page._video_panel._encoder_combo.count() == 1
    assert page._audio_panel._encoder_combo.count() == 1
    assert page._subtitle_panel._encoder_combo.count() == 1


def test_filtered_container_mapping(
    context,
    installation,
    capabilities,
):
    page, _, _ = context

    publish_available(
        context,
        installation,
        capabilities,
    )

    page._container_combo.setCurrentIndex(2)

    assert page.container.extension == ".mka"
    assert page.container.muxer == "matroska"


def test_select_input_before_discovery(
    context,
    input_path,
):
    page, _, _ = context

    page.select_file(input_path)

    assert page.input_path == input_path.resolve()
    assert page.output_path is None


def test_discovery_generates_destination(
    context,
    installation,
    capabilities,
    input_path,
):
    page, _, _ = context

    page.select_file(input_path)

    publish_available(
        context,
        installation,
        capabilities,
    )

    assert page.output_path is not None
    assert page.output_path.suffix == ".mp4"


def test_request_rejected_before_discovery(
    context,
    input_path,
):
    page, _, _ = context

    page.select_file(input_path)

    with pytest.raises(
        ValidationError,
        match="capabilities are unavailable",
    ):
        page.build_request()


def test_request_allowed_after_discovery(
    context,
    installation,
    capabilities,
    input_path,
):
    page, _, _ = context

    publish_available(
        context,
        installation,
        capabilities,
    )

    page.select_file(input_path)

    assert page.build_request().container == "mp4"


def test_refresh_preserves_container(
    context,
    installation,
    capabilities,
):
    page, _, _ = context

    publish_available(
        context,
        installation,
        capabilities,
    )

    page._container_combo.setCurrentIndex(1)

    publish_snapshot(
        context,
        ToolAvailabilityStatus.CHECKING,
    )

    publish_available(
        context,
        installation,
        capabilities,
    )

    assert page.container.extension == ".mkv"


def test_refresh_preserves_custom_destination(
    context,
    installation,
    capabilities,
    input_path,
    tmp_path,
):
    page, _, _ = context

    publish_available(
        context,
        installation,
        capabilities,
    )

    page.select_file(input_path)

    destination = tmp_path / "custom.mp4"

    page.set_output_path(destination)

    publish_snapshot(
        context,
        ToolAvailabilityStatus.CHECKING,
    )

    publish_available(
        context,
        installation,
        capabilities,
    )

    assert page.output_path == destination
    assert page.output_is_custom


def test_removed_container_clears_destination(
    context,
    installation,
    capabilities,
    input_path,
):
    page, _, _ = context

    publish_available(
        context,
        installation,
        capabilities,
    )

    page.select_file(input_path)

    updated = FFmpegCapabilities(
        encoders=capabilities.encoders,
        muxers=(
            FormatCapability(
                names=("matroska",),
                description="Matroska",
            ),
        ),
    )

    publish_available(
        context,
        installation,
        updated,
    )

    assert page._container_combo.currentIndex() == -1
    assert page.output_path is None

    with pytest.raises(ValidationError):
        page.build_request()


def test_empty_containers(
    context,
    installation,
):
    page, _, _ = context

    publish_available(
        context,
        installation,
        FFmpegCapabilities(),
    )

    assert page._container_combo.count() == 0
    assert not page._container_combo.isEnabled()


def test_removed_encoder_rejects_request(
    context,
    installation,
    capabilities,
    input_path,
):
    page, _, _ = context

    publish_available(
        context,
        installation,
        capabilities,
    )

    page.select_file(input_path)

    page._video_panel.set_mode(StreamMode.ENCODE)
    page._video_panel.set_encoder("libx264")

    updated = FFmpegCapabilities(
        muxers=capabilities.muxers,
    )

    publish_available(
        context,
        installation,
        updated,
    )

    with pytest.raises(ValidationError):
        page.build_request()


def test_capability_update_emits_configuration_once(
    context,
    installation,
    capabilities,
):
    page, _, _ = context

    callback = Mock()

    page.configuration_changed.connect(callback)

    publish_available(
        context,
        installation,
        capabilities,
    )

    callback.assert_called_once_with()


def test_dispose_unsubscribes(
    context,
    installation,
    capabilities,
):
    page, _, _ = context

    callback = Mock()

    page.configuration_changed.connect(callback)

    page.dispose()

    publish_available(
        context,
        installation,
        capabilities,
    )

    callback.assert_not_called()


def test_dispose_is_idempotent(context):
    page, _, _ = context

    page.dispose()
    page.dispose()