"""Tests for the remote media extraction service."""

from threading import Event
from unittest.mock import Mock

import pytest

from xenon.core.errors import (
    OperationCancelledError,
    ValidationError,
    YtDlpNotFoundError,
    YtDlpExecutionError,
    YtDlpExtractionError,
    YtDlpParseError,
)
from xenon.core.remote_media import RemoteMediaInfo
from xenon.core.tasks import Task, TaskManager
from xenon.core.workers import TaskContext
from xenon.engines.ytdlp import YtDlpEngine
from xenon.services.remote_extraction import (
    RemoteExtractionService,
)


URL = "https://example.com/media"


@pytest.fixture
def media_info():
    return Mock(spec=RemoteMediaInfo)


@pytest.fixture
def engine(media_info):
    engine = Mock(spec=YtDlpEngine)
    engine.extract.return_value = media_info

    return engine


@pytest.fixture
def task_manager():
    manager = Mock(spec=TaskManager)
    manager.submit.return_value = Task(
        name="Extract remote media"
    )

    return manager


@pytest.fixture
def service(engine, task_manager):
    return RemoteExtractionService(
        engine=engine,
        task_manager=task_manager,
    )


@pytest.fixture
def context():
    return TaskContext(
        cancellation_event=Event(),
        progress_callback=Mock(),
    )


def test_extract_returns_media_info(
    service,
    media_info,
):
    assert service.extract(URL) is media_info


def test_extract_delegates_to_engine(
    service,
    engine,
):
    service.extract(URL)

    engine.extract.assert_called_once_with(
        URL,
        is_cancelled=None,
    )


def test_extract_forwards_cancellation(
    service,
    engine,
):
    cancellation = Event().is_set

    service.extract(
        URL,
        is_cancelled=cancellation,
    )

    engine.extract.assert_called_once_with(
        URL,
        is_cancelled=cancellation,
    )


@pytest.mark.parametrize(
    "error_type",
    [
        ValidationError,
        YtDlpNotFoundError,
        YtDlpExecutionError,
        YtDlpExtractionError,
        YtDlpParseError,
        OperationCancelledError,
    ],
)
def test_extract_preserves_engine_exception(
    service,
    engine,
    error_type,
):
    error = error_type("Extraction failed.")
    engine.extract.side_effect = error

    with pytest.raises(error_type) as caught:
        service.extract(URL)

    assert caught.value is error


def test_submit_returns_task(
    service,
    task_manager,
):
    assert (
        service.submit(URL)
        is task_manager.submit.return_value
    )


def test_submit_registers_correct_operation(
    service,
    task_manager,
):
    service.submit(URL)

    task_manager.submit.assert_called_once_with(
        "Extract remote media",
        service._execute,
        URL,
    )


def test_submit_does_not_extract_synchronously(
    service,
    engine,
):
    service.submit(URL)

    engine.extract.assert_not_called()


def test_submit_does_not_expose_url_in_task_name(
    service,
    task_manager,
):
    url = (
        "https://example.com/media"
        "?token=example-secret"
    )

    service.submit(url)

    name = task_manager.submit.call_args.args[0]

    assert name == "Extract remote media"
    assert url not in name
    assert "example-secret" not in name


def test_worker_returns_media_info(
    service,
    task_manager,
    context,
    media_info,
):
    service.submit(URL)

    worker = task_manager.submit.call_args.args[1]

    assert worker(context, URL) is media_info


def test_worker_forwards_url(
    service,
    engine,
    context,
):
    service._execute(context, URL)

    assert engine.extract.call_args.args == (URL,)


def test_worker_observes_cancellation(
    service,
    engine,
):
    cancellation = Event()

    context = TaskContext(
        cancellation_event=cancellation,
        progress_callback=Mock(),
    )

    def extract(url, **kwargs):
        is_cancelled = kwargs["is_cancelled"]

        assert not is_cancelled()

        cancellation.set()

        assert is_cancelled()

        raise OperationCancelledError(
            "Extraction cancelled."
        )

    engine.extract.side_effect = extract

    with pytest.raises(OperationCancelledError):
        service._execute(context, URL)


def test_worker_forwards_initial_cancellation(
    service,
    engine,
):
    cancellation = Event()
    cancellation.set()

    context = TaskContext(
        cancellation_event=cancellation,
        progress_callback=Mock(),
    )

    def extract(url, **kwargs):
        assert kwargs["is_cancelled"]()

        raise OperationCancelledError(
            "Extraction cancelled."
        )

    engine.extract.side_effect = extract

    with pytest.raises(OperationCancelledError):
        service._execute(context, URL)


def test_worker_does_not_report_artificial_progress(
    service,
):
    progress = Mock()

    context = TaskContext(
        cancellation_event=Event(),
        progress_callback=progress,
    )

    service._execute(context, URL)

    progress.assert_not_called()


@pytest.mark.parametrize(
    "error_type",
    [
        ValidationError,
        YtDlpNotFoundError,
        YtDlpExecutionError,
        YtDlpExtractionError,
        YtDlpParseError,
        OperationCancelledError,
    ],
)
def test_worker_preserves_engine_exception(
    service,
    engine,
    context,
    error_type,
):
    error = error_type("Extraction failed.")
    engine.extract.side_effect = error

    with pytest.raises(error_type) as caught:
        service._execute(context, URL)

    assert caught.value is error