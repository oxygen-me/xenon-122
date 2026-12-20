
from pathlib import Path
from threading import Event
from unittest.mock import Mock

import pytest

from PySide6.QtCore import QEventLoop, QTimer, QThread

from xenon.core.errors import FFprobeExecutionError
from xenon.core.events import EventBus
from xenon.core.event_types import (
    TaskFinished,
    TaskProgressChanged,
    TaskWorkerReleased,
)
from xenon.engines.ffprobe import FFprobeEngine
from xenon.core.media import MediaFormat, MediaInfo
from xenon.services.media_probe import MediaProbeService
from xenon.core.tasks import TaskManager, TaskStatus, Task
from xenon.core.workers import TaskContext

def wait_for_task(task, qt_app, timeout=3000):
    loop = QEventLoop()

    timer = QTimer()
    timer.setSingleShot(True)
    timer.timeout.connect(loop.quit)

    def check_task():
        if task.is_finished:
            loop.quit()

    timer.timeout.connect(loop.quit)

    poll_timer = QTimer()
    poll_timer.timeout.connect(check_task)
    poll_timer.start(10)

    timer.start(timeout)

    if not task.is_finished:
        loop.exec()

    poll_timer.stop()

    return task.is_finished


def test_worker_completes_task(qt_app):
    manager = TaskManager(EventBus())

    def operation(context):
        return "finished"

    task = manager.submit("Test task", operation)

    assert wait_for_task(task, qt_app)
    assert task.status == TaskStatus.COMPLETED
    assert task.result == "finished"


def test_worker_reports_progress(qt_app):
    event_bus = EventBus()
    manager = TaskManager(event_bus)

    progress_events = []
    event_bus.subscribe(
        TaskProgressChanged,
        progress_events.append,
    )

    def operation(context):
        context.report_progress(25)
        context.report_progress(75)
        return "done"

    task = manager.submit("Progress test", operation)

    assert wait_for_task(task, qt_app)
    assert [event.progress for event in progress_events] == [25, 75]


def test_worker_failure(qt_app):
    manager = TaskManager(EventBus())

    def operation(context):
        raise RuntimeError("Something went wrong.")

    task = manager.submit("Failure test", operation)

    assert wait_for_task(task, qt_app)
    assert task.status == TaskStatus.FAILED
    assert task.error == "Something went wrong."


def test_worker_cancellation(qt_app):
    manager = TaskManager(EventBus())
    started = Event()

    def operation(context):
        started.set()

        while True:
            context.raise_if_cancelled()

    task = manager.submit("Cancellation test", operation)

    assert started.wait(timeout=2)

    manager.request_cancellation(task.id)

    assert wait_for_task(task, qt_app)
    assert task.status == TaskStatus.CANCELLED


def test_finished_event_is_published(qt_app):
    event_bus = EventBus()
    manager = TaskManager(event_bus)

    finished_events = []
    event_bus.subscribe(TaskFinished, finished_events.append)

    task = manager.submit(
        "Event test",
        lambda context: "done",
    )

    assert wait_for_task(task, qt_app)
    assert len(finished_events) == 1
    assert finished_events[0].task_id == task.id

def test_worker_cleanup_after_completion(qt_app):
    manager = TaskManager(EventBus())

    task = manager.submit(
        "Cleanup test",
        lambda context: "done",
    )

    assert wait_for_task(task, qt_app)

    # Process any remaining queued Qt signals.
    qt_app.processEvents()

    assert task.id not in manager._workers
    assert task.id not in manager._cancellation_events


def test_shutdown_cancels_running_worker(qt_app):
    manager = TaskManager(EventBus())
    started = Event()

    def operation(context):
        started.set()

        while not context.is_cancelled:
            context._cancellation_event.wait(0.01)

        context.raise_if_cancelled()

    task = manager.submit("Shutdown test", operation)

    assert started.wait(timeout=2)

    assert manager.shutdown(timeout=3000)

    qt_app.processEvents()

    assert task.status == TaskStatus.CANCELLED


def test_shutdown_with_no_workers(qt_app):
    manager = TaskManager(EventBus())

    assert manager.shutdown(timeout=1000)


def test_manager_rejects_calls_from_another_thread(qt_app):
    manager = TaskManager(EventBus())
    errors = []

    def call_from_worker():
        try:
            manager.register(Task(name="Invalid registration"))
        except RuntimeError as error:
            errors.append(str(error))

    thread = QThread()
    thread.run = call_from_worker
    thread.start()
    thread.wait()

    assert len(errors) == 1
    assert "owning thread" in errors[0]


def test_media_probe_background_completion(qt_app):
    manager = TaskManager(EventBus())

    expected = MediaInfo(
        format=MediaFormat(
            filename="example.wav",
            duration=1.0,
        ),
        streams=(),
    )

    engine = Mock(spec=FFprobeEngine)
    engine.probe.return_value = expected

    service = MediaProbeService(engine, manager)

    task = service.submit(Path("example.wav"))

    assert wait_for_task(task, qt_app)
    assert task.status == TaskStatus.COMPLETED
    assert task.result is expected


def test_media_probe_background_failure(qt_app):
    manager = TaskManager(EventBus())

    engine = Mock(spec=FFprobeEngine)
    engine.probe.side_effect = FFprobeExecutionError(
        "Invalid media file."
    )

    service = MediaProbeService(engine, manager)

    task = service.submit(Path("invalid.wav"))

    assert wait_for_task(task, qt_app)
    assert task.status == TaskStatus.FAILED
    assert task.error == "Invalid media file."


def test_worker_release_event(qt_app):
    event_bus = EventBus()
    manager = TaskManager(event_bus)

    received = []

    event_bus.subscribe(
        TaskWorkerReleased,
        received.append,
    )

    try:
        task = manager.submit(
            "example",
            lambda context: "result",
        )

        wait_for_task(task, qt_app)

        assert manager.shutdown(timeout=3000)

        qt_app.processEvents()

        assert len(received) == 1
        assert received[0].task_id == task.id

        assert manager.can_remove(task.id)

    finally:
        manager.shutdown()


def test_removal_eligibility_during_worker_cleanup(
    qt_app,
):
    event_bus = EventBus()
    manager = TaskManager(event_bus)

    eligibility = []

    event_bus.subscribe(
        TaskFinished,
        lambda event: eligibility.append(
            manager.can_remove(event.task_id)
        ),
    )

    event_bus.subscribe(
        TaskWorkerReleased,
        lambda event: eligibility.append(
            manager.can_remove(event.task_id)
        ),
    )

    try:
        task = manager.submit(
            "example",
            lambda context: "result",
        )

        wait_for_task(task, qt_app)

        assert manager.shutdown(timeout=3000)

        qt_app.processEvents()

        assert eligibility == [False, True]

    finally:
        manager.shutdown()