"""End-to-end conversion workspace integration tests."""

import wave

import pytest

from PySide6.QtCore import QEventLoop, QTimer

from xenon.core.events import EventBus
from xenon.core.conversion import StreamMode
from xenon.core.tasks import TaskManager, TaskStatus
from xenon.engines.ffmpeg import FFmpegEngine
from xenon.engines.ffprobe import FFprobeEngine
from xenon.gui.pages.convert import ConvertPage
from xenon.services.conversion import ConversionService
from xenon.services.media_probe import MediaProbeService
from xenon.services.ffmpeg_capabilities import (
    FFmpegCapabilityService,
)
from xenon.tools.ffmpeg_locator import FFmpegLocator


def wait_until(
    predicate,
    *,
    timeout=30_000,
):
    if predicate():
        return

    loop = QEventLoop()

    poll_timer = QTimer()
    poll_timer.setInterval(20)

    timeout_timer = QTimer()
    timeout_timer.setSingleShot(True)

    def poll():
        if predicate():
            loop.quit()

    poll_timer.timeout.connect(poll)
    timeout_timer.timeout.connect(loop.quit)

    poll_timer.start()
    timeout_timer.start(timeout)

    try:
        loop.exec()

    finally:
        poll_timer.stop()
        timeout_timer.stop()

    assert predicate(), "Timed out waiting for operation."


@pytest.fixture
def wav_input(tmp_path):
    path = tmp_path / "input.wav"

    with wave.open(str(path), "wb") as output:
        output.setnchannels(1)
        output.setsampwidth(2)
        output.setframerate(44_100)

        output.writeframes(
            b"\x00\x00" * 44_100
        )

    return path


@pytest.fixture
def integration_context(qt_app, tmp_path):
    locator = FFmpegLocator(
        managed_directory=tmp_path / "tools",
    )

    if locator.locate() is None:
        pytest.skip(
            "FFmpeg and FFprobe are unavailable."
        )

    event_bus = EventBus()
    manager = TaskManager(event_bus)

    capability_service = FFmpegCapabilityService(
        event_bus=event_bus,
        locator=locator,
    )

    conversion_service = ConversionService(
        engine=FFmpegEngine(locator),
        task_manager=manager,
    )

    page = ConvertPage(
        event_bus=event_bus,
        capability_service=capability_service,
        task_manager=manager,
        conversion_service=conversion_service,
        media_probe_service=MediaProbeService(
            engine=FFprobeEngine(locator),
            task_manager=manager,
        ),
    )

    try:
        yield (
            page,
            manager,
            capability_service,
            locator,
        )

    finally:
        manager.shutdown()
        capability_service.shutdown()

        qt_app.processEvents()

        page.dispose()
        page.close()
        page.deleteLater()


def test_real_audio_conversion(
    integration_context,
    wav_input,
):
    (
        page,
        manager,
        capability_service,
        locator,
    ) = integration_context

    assert not page.capabilities_ready

    capability_service.check()

    wait_until(
        lambda: not (
            capability_service.availability.is_checking
        ),
        timeout=120_000,
    )

    assert page.capabilities_ready, (
        capability_service.availability.error
    )

    capabilities = (
        capability_service.availability.capabilities
    )

    assert capabilities is not None

    if (
        capabilities.find_encoder("flac") is None
        or capabilities.find_muxer("flac") is None
    ):
        pytest.skip(
            "The installed FFmpeg lacks FLAC support."
        )

    page.select_file(wav_input)

    wait_until(
        lambda: not page.is_inspecting,
        timeout=120_000,
    )

    assert page.media_ready
    assert page.media_info is not None

    assert len(page.media_info.audio_streams) == 1

    container_index = next(
        index
        for index in range(
            page._container_combo.count()
        )
        if (
            page._container_combo
            .itemData(index).extension == ".flac"
        )
    )

    page._container_combo.setCurrentIndex(
        container_index
    )

    assert page._video_panel.mode == (
        StreamMode.DISCARD
    )

    assert page._audio_panel.mode == (
        StreamMode.ENCODE
    )

    assert page._audio_panel.encoder == "flac"

    assert page._subtitle_panel.mode == (
        StreamMode.DISCARD
    )

    assert page._convert_button.isEnabled()

    destination = page.output_path

    assert destination is not None
    assert destination.suffix == ".flac"
    assert not destination.exists()

    page.start_conversion()

    assert page.is_converting

    task_id = page._active_task_id

    assert task_id is not None

    wait_until(
        lambda: not page.is_converting,
        timeout=120_000,
    )

    task = manager.get(task_id)

    assert task is not None

    assert task.status == (
        TaskStatus.COMPLETED
    ), task.error

    assert task.progress == 100

    result = page.conversion_result

    assert result is not None
    assert result.output_path == destination

    assert destination.is_file()
    assert destination.stat().st_size > 0

    assert (
        result.output_size
        == destination.stat().st_size
    )

    assert page._progress_bar.isHidden()
    assert not page._result_label.isHidden()

    assert page._message_label.text() == (
        "conversion complete"
    )

    assert not page._result_actions.isHidden()

    assert page._open_output_button.isEnabled()
    assert page._reveal_output_button.isEnabled()
    assert page._copy_output_button.isEnabled()

    assert str(destination) in (
        page._result_label.text()
    )

    media = FFprobeEngine(locator).probe(
        destination
    )

    assert len(media.audio_streams) == 1
    assert len(media.video_streams) == 0
    assert len(media.subtitle_streams) == 0

    assert media.audio_streams[0].codec_name == "flac"

    assert media.format.duration == pytest.approx(
        1.0,
        abs=0.1,
    )

    assert wav_input.is_file()