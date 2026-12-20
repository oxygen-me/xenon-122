"""Tests for the media conversion service."""

from threading import Event
from unittest.mock import Mock

import pytest

from xenon.core.conversion import (
    ConversionRequest,
    ConversionResult,
)
from xenon.core.errors import (
    FFmpegExecutionError,
    FFprobeExecutionError,
    OperationCancelledError,
    ValidationError,
)
from xenon.core.tasks import Task, TaskManager
from xenon.core.workers import TaskContext
from xenon.engines.ffmpeg import FFmpegEngine
from xenon.services.conversion import ConversionService


@pytest.fixture
def request_model(tmp_path):
    return ConversionRequest(
        input_path=tmp_path / "input.wav",
        output_path=tmp_path / "output.flac",
    )


@pytest.fixture
def result(request_model):
    return ConversionResult(
        input_path=request_model.input_path,
        output_path=request_model.output_path,
        output_size=4096,
        elapsed_time=0.5,
    )


@pytest.fixture
def engine(result):
    engine = Mock(spec=FFmpegEngine)
    engine.convert.return_value = result

    return engine


@pytest.fixture
def task_manager():
    manager = Mock(spec=TaskManager)

    manager.submit.return_value = Task(
        name="Convert input.wav"
    )

    return manager


@pytest.fixture
def service(engine, task_manager):
    return ConversionService(
        engine=engine,
        task_manager=task_manager,
    )


def test_convert_returns_result(
    service,
    request_model,
    result,
):
    assert service.convert(request_model) is result


def test_convert_delegates_to_engine(
    service,
    engine,
    request_model,
):
    service.convert(request_model)

    engine.convert.assert_called_once_with(
        request_model,
        is_cancelled=None,
        on_progress=None,
    )


def test_passes_progress_callback(
    service,
    engine,
    request_model,
):
    callback = Mock()

    service.convert(
        request_model,
        on_progress=callback,
    )

    assert (
        engine.convert.call_args.kwargs["on_progress"]
        is callback
    )


def test_passes_cancellation_callback(
    service,
    engine,
    request_model,
):
    callback = Event().is_set

    service.convert(
        request_model,
        is_cancelled=callback,
    )

    assert (
        engine.convert.call_args.kwargs["is_cancelled"]
        is callback
    )


@pytest.mark.parametrize(
    "error_type",
    [
        ValidationError,
        FFprobeExecutionError,
        FFmpegExecutionError,
        OperationCancelledError,
    ],
)
def test_propagates_engine_error(
    service,
    engine,
    request_model,
    error_type,
):
    error = error_type("Conversion failed.")

    engine.convert.side_effect = error

    with pytest.raises(error_type) as caught:
        service.convert(request_model)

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
        == "Convert input.wav"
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


def test_submit_does_not_convert_synchronously(
    service,
    engine,
    request_model,
):
    service.submit(request_model)

    engine.convert.assert_not_called()


def test_worker_returns_result(
    service,
    task_manager,
    request_model,
    result,
):
    service.submit(request_model)

    worker = task_manager.submit.call_args.args[1]

    context = TaskContext(
        cancellation_event=Event(),
        progress_callback=Mock(),
    )

    assert worker(context, request_model) is result


def test_worker_reports_progress(
    service,
    engine,
    task_manager,
    request_model,
    result,
):
    callback = Mock()

    context = TaskContext(
        cancellation_event=Event(),
        progress_callback=callback,
    )

    def convert(request, **kwargs):
        kwargs["on_progress"](25.0)
        kwargs["on_progress"](75.0)

        return result

    engine.convert.side_effect = convert

    service.submit(request_model)

    worker = task_manager.submit.call_args.args[1]

    worker(context, request_model)

    assert [
        call.args[0]
        for call in callback.call_args_list
    ] == [25.0, 75.0]


def test_worker_cancellation_callback(
    service,
    engine,
    task_manager,
    request_model,
    result,
):
    cancellation_event = Event()

    context = TaskContext(
        cancellation_event=cancellation_event,
        progress_callback=Mock(),
    )

    def convert(request, **kwargs):
        is_cancelled = kwargs["is_cancelled"]

        assert not is_cancelled()

        cancellation_event.set()

        assert is_cancelled()

        return result

    engine.convert.side_effect = convert

    service.submit(request_model)

    worker = task_manager.submit.call_args.args[1]

    worker(context, request_model)


def test_worker_propagates_cancellation(
    service,
    engine,
    task_manager,
    request_model,
):
    cancellation_event = Event()
    cancellation_event.set()

    context = TaskContext(
        cancellation_event=cancellation_event,
        progress_callback=Mock(),
    )

    def convert(request, **kwargs):
        if kwargs["is_cancelled"]():
            raise OperationCancelledError(
                "Conversion cancelled."
            )

    engine.convert.side_effect = convert

    service.submit(request_model)

    worker = task_manager.submit.call_args.args[1]

    with pytest.raises(OperationCancelledError):
        worker(context, request_model)