"""Tests for the remote extraction controller."""

import time

from threading import Event
from unittest.mock import Mock

import pytest

from xenon.core.errors import (
    OperationCancelledError,
    YtDlpExtractionError,
)
from xenon.core.events import EventBus
from xenon.core.remote_media import RemoteMediaInfo
from xenon.core.tasks import TaskManager
from xenon.engines.ytdlp import YtDlpEngine
from xenon.gui.remote_extraction import (
    RemoteExtractionController,
)
from xenon.services.remote_extraction import (
    RemoteExtractionService,
)


URL = "https://example.com/media"
OTHER_URL = "https://example.com/other"


@pytest.fixture
def media_info():
    return Mock(spec=RemoteMediaInfo)


@pytest.fixture
def engine(media_info):
    engine = Mock(spec=YtDlpEngine)
    engine.extract.return_value = media_info

    return engine


@pytest.fixture
def event_bus():
    return EventBus()


@pytest.fixture
def manager(event_bus, qtbot):
    manager = TaskManager(
        event_bus=event_bus,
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
def service(engine, manager):
    return RemoteExtractionService(
        engine=engine,
        task_manager=manager,
    )


@pytest.fixture
def controller(event_bus, manager, service):
    controller = RemoteExtractionController(
        event_bus=event_bus,
        task_manager=manager,
        extraction_service=service,
    )

    yield controller

    controller.dispose()


def wait_for_idle(qtbot, controller, manager):
    qtbot.waitUntil(
        lambda: (
            not controller.is_extracting
            and not manager.get_all()
        ),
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


def test_initial_state(controller):
    assert controller.url is None
    assert controller.media_info is None
    assert controller.error is None
    assert controller.active_task_id is None

    assert not controller.is_extracting
    assert not controller.is_cancelling
    assert not controller.is_ready


def test_successful_extraction(
    controller,
    manager,
    media_info,
    qtbot,
):
    controller.start(URL)

    assert controller.url == URL
    assert controller.is_extracting
    assert not controller.is_ready

    wait_for_idle(qtbot, controller, manager)

    assert controller.media_info is media_info
    assert controller.error is None
    assert controller.is_ready
    assert controller.active_task_id is None


def test_successful_task_is_removed(
    controller,
    manager,
    qtbot,
):
    controller.start(URL)

    task_id = controller.active_task_id

    assert manager.get(task_id) is not None

    wait_for_idle(qtbot, controller, manager)

    assert manager.get(task_id) is None
    assert controller.is_ready


def test_extraction_failure(
    controller,
    manager,
    engine,
    qtbot,
):
    engine.extract.side_effect = YtDlpExtractionError(
        "Extraction failed."
    )

    controller.start(URL)

    wait_for_idle(qtbot, controller, manager)

    assert controller.url == URL
    assert controller.media_info is None
    assert controller.error == "Extraction failed."
    assert not controller.is_ready


def test_retry_after_failure(
    controller,
    manager,
    engine,
    media_info,
    qtbot,
):
    engine.extract.side_effect = [
        YtDlpExtractionError("Extraction failed."),
        media_info,
    ]

    controller.start(URL)

    wait_for_idle(qtbot, controller, manager)

    assert controller.error is not None

    controller.retry()

    wait_for_idle(qtbot, controller, manager)

    assert controller.media_info is media_info
    assert controller.error is None
    assert controller.is_ready
    assert engine.extract.call_count == 2


def test_retry_without_url(
    controller,
    engine,
):
    controller.retry()

    engine.extract.assert_not_called()


def test_invalid_result(
    controller,
    manager,
    engine,
    qtbot,
):
    engine.extract.return_value = object()

    controller.start(URL)

    wait_for_idle(qtbot, controller, manager)

    assert controller.media_info is None
    assert not controller.is_ready

    assert controller.error == (
        "Extraction returned an invalid result."
    )


def test_submission_failure(
    controller,
    service,
    monkeypatch,
):
    monkeypatch.setattr(
        service,
        "submit",
        Mock(side_effect=RuntimeError(
            "Submission failed."
        )),
    )

    controller.start(URL)

    assert controller.url == URL
    assert controller.error == "Submission failed."
    assert not controller.is_extracting
    assert not controller.is_ready


def test_clear_completed_result(
    controller,
    manager,
    qtbot,
):
    controller.start(URL)

    wait_for_idle(qtbot, controller, manager)

    assert controller.is_ready

    controller.clear()

    assert controller.url is None
    assert controller.media_info is None
    assert controller.error is None
    assert not controller.is_ready


def test_cancel_idle_controller(controller):
    controller.cancel()

    assert not controller.is_extracting
    assert controller.error is None


def test_active_cancellation(
    controller,
    manager,
    engine,
    qtbot,
):
    started = Event()

    def extract(url, *, is_cancelled):
        started.set()

        wait_for_cancellation(is_cancelled)

        raise OperationCancelledError(
            "Extraction cancelled."
        )

    engine.extract.side_effect = extract

    controller.start(URL)

    qtbot.waitUntil(started.is_set, timeout=5000)

    controller.cancel()

    assert controller.is_cancelling
    assert controller.is_extracting

    wait_for_idle(qtbot, controller, manager)

    assert controller.error == "Extraction cancelled."
    assert controller.media_info is None
    assert not controller.is_ready
    assert not controller.is_cancelling


def test_clear_active_extraction(
    controller,
    manager,
    engine,
    qtbot,
):
    started = Event()

    def extract(url, *, is_cancelled):
        started.set()

        wait_for_cancellation(is_cancelled)

        raise OperationCancelledError(
            "Extraction cancelled."
        )

    engine.extract.side_effect = extract

    controller.start(URL)

    qtbot.waitUntil(started.is_set, timeout=5000)

    controller.clear()

    assert controller.url is None
    assert controller.active_task_id is None
    assert not controller.is_extracting

    wait_for_idle(qtbot, controller, manager)

    assert controller.media_info is None
    assert controller.error is None


@pytest.mark.parametrize(
    "outcome",
    ["success", "failure", "cancelled"],
)
def test_superseded_result_is_ignored(
    controller,
    manager,
    engine,
    qtbot,
    outcome,
):
    first_started = Event()
    first_release = Event()

    first_result = Mock(spec=RemoteMediaInfo)
    second_result = Mock(spec=RemoteMediaInfo)

    def extract(url, *, is_cancelled):
        if url == URL:
            first_started.set()

            if not first_release.wait(timeout=5.0):
                raise TimeoutError(
                    "Superseded extraction was not released."
                )

            assert is_cancelled()

            if outcome == "failure":
                raise YtDlpExtractionError(
                    "Outdated extraction failed."
                )

            if outcome == "cancelled":
                raise OperationCancelledError(
                    "Outdated extraction cancelled."
                )

            return first_result

        return second_result

    engine.extract.side_effect = extract

    controller.start(URL)

    try:
        qtbot.waitUntil(
            first_started.is_set,
            timeout=5000,
        )

        first_id = controller.active_task_id

        controller.start(OTHER_URL)

        assert controller.url == OTHER_URL
        assert controller.active_task_id != first_id

        qtbot.waitUntil(
            lambda: controller.media_info is second_result,
            timeout=5000,
        )

        assert controller.is_ready

    finally:
        first_release.set()

    wait_for_idle(qtbot, controller, manager)

    assert controller.url == OTHER_URL
    assert controller.media_info is second_result
    assert controller.error is None
    assert controller.is_ready


def test_retry_while_extracting_is_ignored(
    controller,
    manager,
    engine,
    media_info,
    qtbot,
):
    started = Event()
    release = Event()

    def extract(url, *, is_cancelled):
        started.set()

        if not release.wait(timeout=5.0):
            raise TimeoutError(
                "Extraction was not released."
            )

        return media_info

    engine.extract.side_effect = extract

    controller.start(URL)

    try:
        qtbot.waitUntil(
            started.is_set,
            timeout=5000,
        )

        controller.retry()

        assert engine.extract.call_count == 1

    finally:
        release.set()

    wait_for_idle(qtbot, controller, manager)

    assert controller.is_ready


def test_unrelated_task_is_not_removed(
    controller,
    manager,
    qtbot,
):
    unrelated = manager.submit(
        "Unrelated operation",
        lambda context: "result",
    )

    controller.start(URL)

    qtbot.waitUntil(
        lambda: (
            controller.is_ready
            and manager.can_remove(unrelated.id)
            and len(manager.get_all()) == 1
        ),
        timeout=5000,
    )

    assert manager.get(unrelated.id) is unrelated
    assert unrelated.result == "result"


def test_changed_signal(
    controller,
    manager,
    qtbot,
):
    callback = Mock()

    controller.changed.connect(callback)

    controller.start(URL)

    assert callback.call_count == 1

    wait_for_idle(qtbot, controller, manager)

    assert callback.call_count == 2

    controller.clear()

    assert callback.call_count == 3


def test_dispose_idle_controller(
    controller,
    engine,
):
    controller.dispose()
    controller.dispose()

    controller.start(URL)
    controller.retry()
    controller.cancel()
    controller.clear()

    engine.extract.assert_not_called()

    assert controller.url is None
    assert not controller.is_extracting


def test_dispose_active_extraction(
    controller,
    manager,
    engine,
    qtbot,
):
    started = Event()

    def extract(url, *, is_cancelled):
        started.set()

        wait_for_cancellation(is_cancelled)

        raise OperationCancelledError(
            "Extraction cancelled."
        )

    engine.extract.side_effect = extract

    callback = Mock()

    controller.changed.connect(callback)

    controller.start(URL)

    qtbot.waitUntil(started.is_set, timeout=5000)

    controller.dispose()

    notification_count = callback.call_count

    wait_for_idle(qtbot, controller, manager)

    assert controller.url is None
    assert controller.media_info is None
    assert controller.error is None

    assert callback.call_count == notification_count


def test_shutdown_during_extraction(
    controller,
    manager,
    engine,
    qtbot,
):
    started = Event()

    def extract(url, *, is_cancelled):
        started.set()

        wait_for_cancellation(is_cancelled)

        raise OperationCancelledError(
            "Extraction cancelled."
        )

    engine.extract.side_effect = extract

    controller.start(URL)

    qtbot.waitUntil(started.is_set, timeout=5000)

    assert manager.shutdown(timeout=5000)

    wait_for_idle(qtbot, controller, manager)

    assert controller.error == "Extraction cancelled."
    assert controller.media_info is None
    assert not controller.is_extracting