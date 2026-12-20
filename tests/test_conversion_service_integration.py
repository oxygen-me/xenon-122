"""Integration tests for background media conversion tasks."""

import wave

from dataclasses import replace
from time import monotonic

import pytest

from PySide6.QtCore import QEventLoop, QTimer

from xenon.core.conversion import (
    AudioOptions,
    ConversionRequest,
    ConversionResult,
    StreamMode,
    SubtitleOptions,
    VideoOptions,
)
from xenon.core.events import EventBus
from xenon.core.tasks import TaskManager
from xenon.core.tasks import TaskStatus
from xenon.engines.ffmpeg import FFmpegEngine
from xenon.services.conversion import ConversionService
from xenon.tools.ffmpeg_locator import FFmpegLocator


def wait_until(predicate, timeout=30.0):
    deadline = monotonic() + timeout

    while not predicate():
        if monotonic() >= deadline:
            pytest.fail(
                "Timed out waiting for conversion task."
            )

        loop = QEventLoop()

        QTimer.singleShot(
            10,
            loop.quit,
        )

        loop.exec()


@pytest.fixture(scope="module")
def locator(tmp_path_factory):
    locator = FFmpegLocator(
        managed_directory=tmp_path_factory.mktemp(
            "conversion_service_tools"
        ),
    )

    if locator.locate() is None:
        pytest.skip("FFmpeg is not available.")

    return locator


@pytest.fixture
def task_manager(qt_app):
    manager = TaskManager(EventBus())

    yield manager

    assert manager.shutdown(timeout=30_000)


@pytest.fixture
def service(locator, task_manager):
    return ConversionService(
        engine=FFmpegEngine(locator),
        task_manager=task_manager,
    )


@pytest.fixture
def request_model(tmp_path):
    input_path = tmp_path / "input.wav"

    with wave.open(str(input_path), "wb") as output:
        output.setnchannels(2)
        output.setsampwidth(2)
        output.setframerate(48_000)

        output.writeframes(
            b"\x00\x00\x00\x00" * 48_000
        )

    return ConversionRequest(
        input_path=input_path,
        output_path=tmp_path / "output.flac",
        video=VideoOptions(
            mode=StreamMode.DISCARD,
        ),
        audio=AudioOptions(
            mode=StreamMode.ENCODE,
            encoder="flac",
        ),
        subtitles=SubtitleOptions(
            mode=StreamMode.DISCARD,
        ),
    )


def test_background_conversion(
    service,
    request_model,
):
    task = service.submit(request_model)

    wait_until(lambda: task.is_finished)

    assert task.status == TaskStatus.COMPLETED
    assert task.progress == 100
    assert isinstance(task.result, ConversionResult)

    assert (
        task.result.output_path
        == request_model.output_path
    )

    assert request_model.output_path.is_file()


def test_conversion_registered_with_manager(
    service,
    task_manager,
    request_model,
):
    task = service.submit(request_model)

    assert task_manager.get(task.id) is task

    wait_until(lambda: task.is_finished)

    assert task.status == TaskStatus.COMPLETED


def test_failed_inspection_task(
    service,
    request_model,
):
    request_model.input_path.write_bytes(
        b"invalid media"
    )

    task = service.submit(request_model)

    wait_until(lambda: task.is_finished)

    assert task.status == TaskStatus.FAILED
    assert task.error
    assert task.result is None

    assert not request_model.output_path.exists()


def test_failed_conversion_task(
    service,
    request_model,
):
    request = replace(
        request_model,
        audio=AudioOptions(
            mode=StreamMode.ENCODE,
            encoder="nonexistent_encoder",
        ),
    )

    task = service.submit(request)

    wait_until(lambda: task.is_finished)

    assert task.status == TaskStatus.FAILED
    assert task.error
    assert task.result is None

    assert not request.output_path.exists()


def test_existing_output_preserved(
    service,
    request_model,
):
    request_model.output_path.write_bytes(
        b"existing output"
    )

    task = service.submit(request_model)

    wait_until(lambda: task.is_finished)

    assert task.status == TaskStatus.FAILED

    assert (
        request_model.output_path.read_bytes()
        == b"existing output"
    )


def test_cancelled_conversion_task(
    service,
    task_manager,
    request_model,
):
    task = service.submit(request_model)

    task_manager.request_cancellation(task.id)

    wait_until(lambda: task.is_finished)

    assert task.status == TaskStatus.CANCELLED
    assert task.result is None

    assert not request_model.output_path.exists()


def test_completed_task_can_be_removed(
    service,
    task_manager,
    request_model,
):
    task = service.submit(request_model)

    wait_until(lambda: task.is_finished)

    assert task.status == TaskStatus.COMPLETED

    wait_until(
        lambda: task_manager.can_remove(task.id)
    )

    task_manager.remove(task.id)

    assert task_manager.get(task.id) is None

    assert request_model.output_path.is_file()