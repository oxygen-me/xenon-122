"""Tests for the media inspection service."""

from pathlib import Path
from unittest.mock import Mock

import pytest

from xenon.core.errors import FFprobeExecutionError
from xenon.core.media import MediaFormat, MediaInfo
from xenon.core.tasks import Task, TaskManager
from xenon.core.workers import TaskContext
from xenon.engines.ffprobe import FFprobeEngine
from xenon.services.media_probe import MediaProbeService


@pytest.fixture
def media_info():
    return MediaInfo(
        format=MediaFormat(
            filename="example.wav",
            duration=1.0,
        ),
        streams=(),
    )


@pytest.fixture
def engine(media_info):
    engine = Mock(spec=FFprobeEngine)
    engine.probe.return_value = media_info
    return engine


@pytest.fixture
def task_manager():
    return Mock(spec=TaskManager)


@pytest.fixture
def service(engine, task_manager):
    return MediaProbeService(
        engine=engine,
        task_manager=task_manager,
    )


def test_probe_returns_media_info(
    service,
    engine,
    media_info,
):
    path = Path("example.wav")

    result = service.probe(path)

    assert result is media_info

    engine.probe.assert_called_once_with(
        path,
        is_cancelled=None,
    )


def test_probe_forwards_cancellation(service, engine):
    path = Path("example.wav")
    cancellation = Mock(return_value=False)

    service.probe(
        path,
        is_cancelled=cancellation,
    )

    engine.probe.assert_called_once_with(
        path,
        is_cancelled=cancellation,
    )


def test_probe_propagates_engine_error(service, engine):
    engine.probe.side_effect = FFprobeExecutionError(
        "Inspection failed."
    )

    with pytest.raises(
        FFprobeExecutionError,
        match="Inspection failed.",
    ):
        service.probe(Path("example.wav"))


def test_submit_returns_task(service, task_manager):
    path = Path("example.wav")
    task = Task(name="Inspect example.wav")

    task_manager.submit.return_value = task

    result = service.submit(path)

    assert result is task


def test_submit_registers_correct_operation(
    service,
    task_manager,
):
    path = Path("example.wav")

    service.submit(path)

    task_manager.submit.assert_called_once_with(
        "Inspect example.wav",
        service._execute,
        path,
    )


def test_background_operation_returns_media_info(
    service,
    engine,
    media_info,
):
    context = Mock(spec=TaskContext)
    context.is_cancelled = False

    path = Path("example.wav")

    result = service._execute(context, path)

    assert result is media_info
    assert engine.probe.call_args.args == (path,)


def test_background_operation_forwards_cancellation(
    service,
    engine,
):
    context = Mock(spec=TaskContext)
    context.is_cancelled = False

    service._execute(
        context,
        Path("example.wav"),
    )

    cancellation = engine.probe.call_args.kwargs[
        "is_cancelled"
    ]

    assert cancellation() is False

    context.is_cancelled = True

    assert cancellation() is True