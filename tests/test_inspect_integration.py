"""End-to-end media inspection integration tests."""

import json
import wave

from pathlib import Path
from time import monotonic

import pytest

from PySide6.QtCore import QEventLoop, QTimer

from xenon.core.events import EventBus
from xenon.core.media import MediaInfo
from xenon.core.tasks import TaskManager, TaskStatus
from xenon.engines.ffprobe import FFprobeEngine
from xenon.gui.components.status_bar import StatusBar
from xenon.gui.pages.inspect import InspectPage
from xenon.services.media_probe import MediaProbeService
from xenon.tools.ffmpeg_locator import FFmpegLocator


@pytest.fixture
def inspection(qt_app, tmp_path):
    locator = FFmpegLocator(
        managed_directory=tmp_path / "ffmpeg"
    )

    if locator.locate() is None:
        pytest.skip("FFmpeg installation unavailable.")

    event_bus = EventBus()
    manager = TaskManager(event_bus)

    engine = FFprobeEngine(locator)

    service = MediaProbeService(
        engine=engine,
        task_manager=manager,
    )

    page = InspectPage(
        event_bus=event_bus,
        task_manager=manager,
        media_probe_service=service,
    )

    status_bar = StatusBar(
        event_bus=event_bus,
        task_manager=manager,
    )

    yield page, manager, status_bar

    manager.shutdown()

    qt_app.processEvents()

    page.dispose()
    status_bar.dispose()

    page.close()
    status_bar.close()

    page.deleteLater()
    status_bar.deleteLater()

    qt_app.processEvents()


@pytest.fixture
def wav_file(tmp_path) -> Path:
    path = tmp_path / "example.wav"

    with wave.open(str(path), "wb") as audio:
        audio.setnchannels(2)
        audio.setsampwidth(2)
        audio.setframerate(48000)

        audio.writeframes(
            b"\x00" * 48000 * 2 * 2
        )

    return path


def wait_until(predicate, timeout=15000):
    deadline = monotonic() + timeout / 1000

    while not predicate():
        if monotonic() >= deadline:
            pytest.fail(
                "Timed out waiting for inspection."
            )

        loop = QEventLoop()

        QTimer.singleShot(10, loop.quit)

        loop.exec()


def inspect_file(page, manager, path):
    page.select_file(path)
    page.start_inspection()

    task = manager.get(page._active_task_id)

    assert task is not None

    wait_until(lambda: not page.is_inspecting)

    return task


def test_real_inspection_completes(
    inspection,
    wav_file,
):
    page, manager, _ = inspection

    task = inspect_file(
        page,
        manager,
        wav_file,
    )

    assert task.status == TaskStatus.COMPLETED
    assert isinstance(task.result, MediaInfo)

    assert not page.is_inspecting

    assert page._message_label.text() == (
        "inspection complete"
    )

    assert page._export_button.isEnabled()


def test_real_inspection_media_properties(
    inspection,
    wav_file,
):
    page, manager, _ = inspection

    task = inspect_file(
        page,
        manager,
        wav_file,
    )

    media = task.result

    assert media.format.format_name == "wav"

    assert media.format.duration == pytest.approx(
        1.0
    )

    assert len(media.audio_streams) == 1
    assert len(media.video_streams) == 0

    stream = media.audio_streams[0]

    assert stream.codec_name == "pcm_s16le"
    assert stream.sample_rate == 48000
    assert stream.channels == 2
    assert stream.bit_rate == 1_536_000


def test_real_inspection_populates_tree(
    inspection,
    wav_file,
):
    page, manager, _ = inspection

    inspect_file(page, manager, wav_file)

    details = page._details

    assert details.topLevelItemCount() == 2

    container = details.topLevelItem(0)
    audio = details.topLevelItem(1)

    assert container.text(0) == "container"
    assert audio.text(0) == "stream 0 · audio"

    properties = {
        audio.child(index).text(0):
        audio.child(index).text(1)
        for index in range(audio.childCount())
    }

    assert properties["codec"] == "pcm_s16le"
    assert properties["sample rate"] == "48,000 Hz"
    assert properties["channels"] == "2"
    assert properties["bit rate"] == "1.54 Mbps"


def test_real_inspection_invalid_media(
    inspection,
    tmp_path,
):
    page, manager, _ = inspection

    path = tmp_path / "invalid.wav"

    path.write_text(
        "This is not a media file.",
        encoding="utf-8",
    )

    task = inspect_file(page, manager, path)

    assert task.status == TaskStatus.FAILED
    assert task.error

    assert not page.is_inspecting
    assert page._message_label.property("error") is True

    assert page._details.topLevelItemCount() == 0
    assert not page._export_button.isEnabled()

    assert page._browse_button.isEnabled()
    assert page._inspect_button.isEnabled()


def test_real_inspection_missing_file(
    inspection,
    tmp_path,
):
    page, manager, _ = inspection

    path = tmp_path / "missing.wav"

    task = inspect_file(page, manager, path)

    assert task.status == TaskStatus.FAILED
    assert task.error

    assert not page.is_inspecting
    assert page._message_label.property("error") is True

    assert not page._export_button.isEnabled()


def test_real_inspection_status_bar(
    inspection,
    wav_file,
):
    page, manager, status_bar = inspection

    assert status_bar.active_task_count == 0

    page.select_file(wav_file)
    page.start_inspection()

    assert page.is_inspecting
    assert status_bar.active_task_count == 1

    assert status_bar._tasks_button.text() == (
        "1 active task"
    )

    wait_until(lambda: not page.is_inspecting)

    assert status_bar.active_task_count == 0

    assert status_bar._tasks_button.text() == (
        "0 active tasks"
    )


def test_real_inspection_json_export(
    inspection,
    wav_file,
    tmp_path,
):
    page, manager, _ = inspection

    inspect_file(page, manager, wav_file)

    destination = tmp_path / "inspection.json"

    page.export_results(destination)

    data = json.loads(
        destination.read_text(encoding="utf-8")
    )

    assert data["format"]["format_name"] == "wav"

    assert data["format"]["duration"] == pytest.approx(
        1.0
    )

    assert data["streams"][0]["sample_rate"] == 48000
    assert data["streams"][0]["channels"] == 2


def test_real_inspection_text_export(
    inspection,
    wav_file,
    tmp_path,
):
    page, manager, _ = inspection

    inspect_file(page, manager, wav_file)

    destination = tmp_path / "inspection.txt"

    page.export_results(destination)

    text = destination.read_text(encoding="utf-8")

    assert "container" in text
    assert "stream 0 · audio" in text
    assert "codec: pcm_s16le" in text
    assert "sample rate: 48,000 Hz" in text
    assert "channels: 2" in text


def test_real_inspection_recovers_after_failure(
    inspection,
    wav_file,
    tmp_path,
):
    page, manager, _ = inspection

    failed_task = inspect_file(
        page,
        manager,
        tmp_path / "missing.wav",
    )

    assert failed_task.status == TaskStatus.FAILED

    successful_task = inspect_file(
        page,
        manager,
        wav_file,
    )

    assert successful_task.status == (
        TaskStatus.COMPLETED
    )

    assert page._message_label.property("error") is False

    assert page._details.topLevelItemCount() == 2
    assert page._export_button.isEnabled()