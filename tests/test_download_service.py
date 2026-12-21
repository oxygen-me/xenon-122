"""Tests for the media download service."""

from threading import Event
from unittest.mock import Mock

import pytest

from xenon.core.download import (
    DownloadRequest,
    DownloadResult,
)
from xenon.core.errors import (
    FFmpegExecutionError,
    OperationCancelledError,
    ValidationError,
    YtDlpExecutionError,
)
from xenon.core.tasks import Task, TaskManager
from xenon.core.workers import TaskContext
from xenon.engines.download import DownloadEngine
from xenon.services.download import DownloadService

import time

from xenon.core.events import EventBus
from xenon.core.event_types import (
    TaskFinished,
    TaskProgressChanged,
    TaskWorkerReleased,
)
from xenon.core.tasks import TaskStatus


@pytest.fixture
def request_model():
    request = Mock(spec=DownloadRequest)
    request.output_path = Mock()
    request.output_path.name = "output.mp4"

    return request


@pytest.fixture
def result():
    return Mock(spec=DownloadResult)


@pytest.fixture
def engine(result):
    engine = Mock(spec=DownloadEngine)
    engine.download.return_value = result

    return engine


@pytest.fixture
def task_manager():
    manager = Mock(spec=TaskManager)
    manager.submit.return_value = Task(
        name="Download output.mp4"
    )

    return manager


@pytest.fixture
def service(engine, task_manager):
    return DownloadService(
        engine=engine,
        task_manager=task_manager,
    )


@pytest.fixture
def context():
    return TaskContext(
        cancellation_event=Event(),
        progress_callback=Mock(),
    )


def test_download_returns_result(
    service,
    request_model,
    result,
):
    assert service.download(request_model) is result


def test_download_delegates_to_engine(
    service,
    engine,
    request_model,
):
    service.download(request_model)

    engine.download.assert_called_once_with(
        request_model,
        is_cancelled=None,
        on_progress=None,
    )


def test_download_passes_callbacks(
    service,
    engine,
    request_model,
):
    cancellation = Event().is_set
    progress = Mock()

    service.download(
        request_model,
        is_cancelled=cancellation,
        on_progress=progress,
    )

    engine.download.assert_called_once_with(
        request_model,
        is_cancelled=cancellation,
        on_progress=progress,
    )


@pytest.mark.parametrize(
    "error_type",
    [
        ValidationError,
        FFmpegExecutionError,
        YtDlpExecutionError,
        OperationCancelledError,
    ],
)
def test_download_propagates_engine_error(
    service,
    engine,
    request_model,
    error_type,
):
    error = error_type("Download failed.")
    engine.download.side_effect = error

    with pytest.raises(error_type) as caught:
        service.download(request_model)

    assert caught.value is error


def test_submit_returns_task(
    service,
    task_manager,
    request_model,
):
    assert (
        service.submit(request_model)
        is task_manager.submit.return_value
    )


def test_submit_task_name(
    service,
    task_manager,
    request_model,
):
    service.submit(request_model)

    assert (
        task_manager.submit.call_args.args[0]
        == "Download output.mp4"
    )


def test_submit_passes_request(
    service,
    task_manager,
    request_model,
):
    service.submit(request_model)

    assert (
        task_manager.submit.call_args.args[2]
        is request_model
    )


def test_submit_does_not_download_synchronously(
    service,
    engine,
    request_model,
):
    service.submit(request_model)

    engine.download.assert_not_called()


def test_worker_returns_result(
    service,
    task_manager,
    request_model,
    context,
    result,
):
    service.submit(request_model)

    worker = task_manager.submit.call_args.args[1]

    assert worker(context, request_model) is result


def test_worker_reports_progress(
    service,
    engine,
    task_manager,
    request_model,
    result,
):
    progress = Mock()

    context = TaskContext(
        cancellation_event=Event(),
        progress_callback=progress,
    )

    def download(request, **kwargs):
        kwargs["on_progress"](5.0)
        kwargs["on_progress"](50.0)
        kwargs["on_progress"](99.0)

        return result

    engine.download.side_effect = download

    service.submit(request_model)

    worker = task_manager.submit.call_args.args[1]
    worker(context, request_model)

    assert [
        call.args[0]
        for call in progress.call_args_list
    ] == [5.0, 50.0, 99.0]


def test_worker_observes_cancellation(
    service,
    engine,
    task_manager,
    request_model,
):
    cancellation = Event()

    context = TaskContext(
        cancellation_event=cancellation,
        progress_callback=Mock(),
    )

    def download(request, **kwargs):
        is_cancelled = kwargs["is_cancelled"]

        assert not is_cancelled()

        cancellation.set()

        assert is_cancelled()

        raise OperationCancelledError(
            "Download cancelled."
        )

    engine.download.side_effect = download

    service.submit(request_model)

    worker = task_manager.submit.call_args.args[1]

    with pytest.raises(OperationCancelledError):
        worker(context, request_model)


def test_worker_passes_initial_cancellation(
    service,
    engine,
    task_manager,
    request_model,
):
    cancellation = Event()
    cancellation.set()

    context = TaskContext(
        cancellation_event=cancellation,
        progress_callback=Mock(),
    )

    def download(request, **kwargs):
        assert kwargs["is_cancelled"]()

        raise OperationCancelledError(
            "Download cancelled."
        )

    engine.download.side_effect = download

    service.submit(request_model)

    worker = task_manager.submit.call_args.args[1]

    with pytest.raises(OperationCancelledError):
        worker(context, request_model)


def test_worker_preserves_success_after_late_cancellation(
    service,
    engine,
    task_manager,
    request_model,
    result,
):
    cancellation = Event()

    context = TaskContext(
        cancellation_event=cancellation,
        progress_callback=Mock(),
    )

    def download(request, **kwargs):
        assert not kwargs["is_cancelled"]()

        cancellation.set()

        return result

    engine.download.side_effect = download

    service.submit(request_model)

    worker = task_manager.submit.call_args.args[1]

    assert worker(context, request_model) is result


@pytest.mark.parametrize(
    "error_type",
    [
        ValidationError,
        FFmpegExecutionError,
        YtDlpExecutionError,
        OperationCancelledError,
    ],
)
def test_worker_preserves_engine_exception(
    service,
    engine,
    task_manager,
    request_model,
    context,
    error_type,
):
    error = error_type("Download failed.")
    engine.download.side_effect = error

    service.submit(request_model)

    worker = task_manager.submit.call_args.args[1]

    with pytest.raises(error_type) as caught:
        worker(context, request_model)

    assert caught.value is error


@pytest.fixture
def integration_bus():
    return EventBus()


@pytest.fixture
def integration_manager(integration_bus, qtbot):
    manager = TaskManager(
        event_bus=integration_bus,
        max_thread_count=2,
    )

    yield manager

    assert manager.shutdown(timeout=5000)

    qtbot.waitUntil(
        lambda: all(
            manager.can_remove(task.id)
            for task in manager.get_all()
        ),
        timeout=5000,
    )


@pytest.fixture
def integration_service(engine, integration_manager):
    return DownloadService(
        engine=engine,
        task_manager=integration_manager,
    )


def wait_for_download(qtbot, manager, task):
    qtbot.waitUntil(
        lambda: manager.can_remove(task.id),
        timeout=5000,
    )


def wait_for_cancellation(is_cancelled):
    deadline = time.monotonic() + 5.0

    while not is_cancelled():
        if time.monotonic() >= deadline:
            raise TimeoutError(
                "Cancellation was not requested."
            )

        time.sleep(0.01)


def test_integration_download_completion(
    integration_service,
    integration_manager,
    request_model,
    result,
    qtbot,
):
    task = integration_service.submit(request_model)

    wait_for_download(
        qtbot,
        integration_manager,
        task,
    )

    assert task.status == TaskStatus.COMPLETED
    assert task.result is result
    assert task.progress == 100.0
    assert task.error is None
    assert task.started_at is not None
    assert task.finished_at is not None

    assert integration_manager.get(task.id) is task


def test_integration_download_progress(
    integration_service,
    integration_manager,
    integration_bus,
    engine,
    request_model,
    result,
    qtbot,
):
    events = []

    integration_bus.subscribe(
        TaskProgressChanged,
        events.append,
    )

    def download(request, **kwargs):
        for percentage in (5.0, 50.0, 99.0):
            kwargs["on_progress"](percentage)

        return result

    engine.download.side_effect = download

    task = integration_service.submit(request_model)

    wait_for_download(
        qtbot,
        integration_manager,
        task,
    )

    assert [
        event.progress
        for event in events
        if event.task_id == task.id
    ] == [5.0, 50.0, 99.0]

    assert task.progress == 100.0


def test_integration_download_event_order(
    integration_service,
    integration_manager,
    integration_bus,
    request_model,
    qtbot,
):
    events = []

    integration_bus.subscribe(
        TaskFinished,
        events.append,
    )

    integration_bus.subscribe(
        TaskWorkerReleased,
        events.append,
    )

    task = integration_service.submit(request_model)

    wait_for_download(
        qtbot,
        integration_manager,
        task,
    )

    task_events = [
        event
        for event in events
        if event.task_id == task.id
    ]

    assert [
        type(event)
        for event in task_events
    ] == [
        TaskFinished,
        TaskWorkerReleased,
    ]

    assert task_events[0].status == "COMPLETED"


def test_integration_download_removal(
    integration_service,
    integration_manager,
    request_model,
    qtbot,
):
    task = integration_service.submit(request_model)

    wait_for_download(
        qtbot,
        integration_manager,
        task,
    )

    assert integration_manager.can_remove(task.id)

    assert integration_manager.remove(task.id) is task

    assert integration_manager.get(task.id) is None
    assert not integration_manager.can_remove(task.id)


def test_integration_concurrent_downloads(
    integration_service,
    integration_manager,
    engine,
    qtbot,
):
    first_request = Mock(spec=DownloadRequest)
    first_request.output_path = Mock()
    first_request.output_path.name = "first.mp4"

    second_request = Mock(spec=DownloadRequest)
    second_request.output_path = Mock()
    second_request.output_path.name = "second.mp4"

    first_result = Mock(spec=DownloadResult)
    second_result = Mock(spec=DownloadResult)

    first_started = Event()
    second_started = Event()
    release = Event()

    def download(request, **kwargs):
        if request is first_request:
            first_started.set()
            result = first_result
        else:
            second_started.set()
            result = second_result

        if not release.wait(timeout=5.0):
            raise TimeoutError(
                "Concurrent download was not released."
            )

        return result

    engine.download.side_effect = download

    first = integration_service.submit(first_request)
    second = integration_service.submit(second_request)

    try:
        qtbot.waitUntil(
            lambda: (
                first_started.is_set()
                and second_started.is_set()
            ),
            timeout=5000,
        )

        assert first.id != second.id
        assert first.status == TaskStatus.RUNNING
        assert second.status == TaskStatus.RUNNING

    finally:
        release.set()

    wait_for_download(
        qtbot,
        integration_manager,
        first,
    )

    wait_for_download(
        qtbot,
        integration_manager,
        second,
    )

    assert first.status == TaskStatus.COMPLETED
    assert second.status == TaskStatus.COMPLETED

    assert first.result is first_result
    assert second.result is second_result


def test_integration_queued_download_cancellation(
    integration_service,
    integration_manager,
    engine,
    request_model,
    result,
    qtbot,
):
    release = Event()

    first_started = Event()
    second_started = Event()

    def download(request, **kwargs):
        if request is first_request:
            first_started.set()
        elif request is second_request:
            second_started.set()
        else:
            raise AssertionError(
                "Cancelled download entered the engine."
            )

        if not release.wait(timeout=5.0):
            raise TimeoutError(
                "Download was not released."
            )

        return result

    first_request = Mock(spec=DownloadRequest)
    first_request.output_path = Mock()
    first_request.output_path.name = "first.mp4"

    second_request = Mock(spec=DownloadRequest)
    second_request.output_path = Mock()
    second_request.output_path.name = "second.mp4"

    engine.download.side_effect = download

    first = integration_service.submit(first_request)
    second = integration_service.submit(second_request)

    try:
        qtbot.waitUntil(
            lambda: (
                first_started.is_set()
                and second_started.is_set()
            ),
            timeout=5000,
        )

        queued = integration_service.submit(
            request_model
        )

        integration_manager.request_cancellation(
            queued.id
        )

        assert queued.status == TaskStatus.CANCELLING

    finally:
        release.set()

    for task in (first, second, queued):
        wait_for_download(
            qtbot,
            integration_manager,
            task,
        )

    assert first.status == TaskStatus.COMPLETED
    assert second.status == TaskStatus.COMPLETED
    assert queued.status == TaskStatus.CANCELLED

    assert engine.download.call_count == 2


@pytest.mark.parametrize(
    "error_type",
    [
        ValidationError,
        FFmpegExecutionError,
        YtDlpExecutionError,
    ],
)
def test_integration_download_failure(
    integration_service,
    integration_manager,
    engine,
    request_model,
    error_type,
    qtbot,
):
    engine.download.side_effect = error_type(
        "Download failed."
    )

    task = integration_service.submit(request_model)

    wait_for_download(
        qtbot,
        integration_manager,
        task,
    )

    assert task.status == TaskStatus.FAILED
    assert task.error == "Download failed."
    assert task.result is None
    assert task.finished_at is not None


def test_integration_download_cancellation(
    integration_service,
    integration_manager,
    engine,
    request_model,
    qtbot,
):
    started = Event()

    def download(request, **kwargs):
        started.set()

        wait_for_cancellation(
            kwargs["is_cancelled"]
        )

        raise OperationCancelledError(
            "Download cancelled."
        )

    engine.download.side_effect = download

    task = integration_service.submit(request_model)

    qtbot.waitUntil(
        started.is_set,
        timeout=5000,
    )

    integration_manager.request_cancellation(task.id)

    assert task.status == TaskStatus.CANCELLING

    wait_for_download(
        qtbot,
        integration_manager,
        task,
    )

    assert task.status == TaskStatus.CANCELLED
    assert task.result is None
    assert task.error is None


def test_integration_download_late_cancellation(
    integration_service,
    integration_manager,
    engine,
    request_model,
    result,
    qtbot,
):
    committed = Event()

    def download(request, **kwargs):
        committed.set()

        wait_for_cancellation(
            kwargs["is_cancelled"]
        )

        return result

    engine.download.side_effect = download

    task = integration_service.submit(request_model)

    qtbot.waitUntil(
        committed.is_set,
        timeout=5000,
    )

    integration_manager.request_cancellation(task.id)

    assert task.status == TaskStatus.CANCELLING

    wait_for_download(
        qtbot,
        integration_manager,
        task,
    )

    assert task.status == TaskStatus.COMPLETED
    assert task.result is result
    assert task.progress == 100.0


def test_integration_download_engine_cancellation(
    integration_service,
    integration_manager,
    engine,
    request_model,
    qtbot,
):
    engine.download.side_effect = (
        OperationCancelledError(
            "Download cancelled."
        )
    )

    task = integration_service.submit(request_model)

    wait_for_download(
        qtbot,
        integration_manager,
        task,
    )

    assert task.status == TaskStatus.CANCELLED
    assert task.result is None
    assert task.error is None


def test_integration_download_shutdown(
    integration_service,
    integration_manager,
    engine,
    request_model,
    qtbot,
):
    started = Event()

    def download(request, **kwargs):
        started.set()

        wait_for_cancellation(
            kwargs["is_cancelled"]
        )

        raise OperationCancelledError(
            "Download cancelled during shutdown."
        )

    engine.download.side_effect = download

    task = integration_service.submit(request_model)

    qtbot.waitUntil(
        started.is_set,
        timeout=5000,
    )

    assert integration_manager.shutdown(
        timeout=5000
    )

    wait_for_download(
        qtbot,
        integration_manager,
        task,
    )

    assert task.status == TaskStatus.CANCELLED
    assert task.result is None
    assert integration_manager.can_remove(task.id)