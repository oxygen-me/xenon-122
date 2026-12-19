
import pytest

from threading import Event

from PySide6.QtCore import QThread

from xenon.core.events import EventBus
from xenon.core.event_types import (
    TaskFinished,
    TaskProgressChanged,
    TaskStarted,
    TaskStateChanged,
)
from xenon.core.tasks import Task, TaskManager, TaskStatus


@pytest.fixture
def setup_manager():
    event_bus = EventBus()
    manager = TaskManager(event_bus)
    task = Task(name="Media conversion")

    manager.register(task)

    return event_bus, manager, task


def test_register_task(setup_manager):
    _, manager, task = setup_manager

    assert manager.get(task.id) is task
    assert task in manager.get_all()


def test_duplicate_registration_is_rejected(setup_manager):
    _, manager, task = setup_manager

    with pytest.raises(ValueError):
        manager.register(task)


def test_get_unknown_task_returns_none(setup_manager):
    _, manager, _ = setup_manager

    assert manager.get("unknown") is None


def test_start_task_publishes_events(setup_manager):
    event_bus, manager, task = setup_manager

    started = []
    state_changes = []

    event_bus.subscribe(TaskStarted, started.append)
    event_bus.subscribe(TaskStateChanged, state_changes.append)

    manager.start(task.id)

    assert task.status == TaskStatus.RUNNING
    assert len(started) == 1
    assert len(state_changes) == 1
    assert state_changes[0].previous_status == "PENDING"
    assert state_changes[0].current_status == "RUNNING"


def test_progress_publishes_event(setup_manager):
    event_bus, manager, task = setup_manager
    progress_events = []

    event_bus.subscribe(
        TaskProgressChanged,
        progress_events.append,
    )

    manager.start(task.id)
    manager.set_progress(task.id, 50.0)

    assert task.progress == 50.0
    assert len(progress_events) == 1
    assert progress_events[0].progress == 50.0


def test_complete_task_publishes_finished_event(setup_manager):
    event_bus, manager, task = setup_manager
    finished = []

    event_bus.subscribe(TaskFinished, finished.append)

    manager.start(task.id)
    manager.complete(task.id)

    assert task.status == TaskStatus.COMPLETED
    assert len(finished) == 1
    assert finished[0].status == "COMPLETED"


def test_fail_task_publishes_error(setup_manager):
    event_bus, manager, task = setup_manager
    finished = []

    event_bus.subscribe(TaskFinished, finished.append)

    manager.start(task.id)
    manager.fail(task.id, "Conversion failed.")

    assert task.status == TaskStatus.FAILED
    assert finished[0].error == "Conversion failed."


def test_cancel_pending_task_publishes_finished_event(setup_manager):
    event_bus, manager, task = setup_manager
    finished = []

    event_bus.subscribe(TaskFinished, finished.append)

    manager.request_cancellation(task.id)

    assert task.status == TaskStatus.CANCELLED
    assert len(finished) == 1


def test_cancel_running_task_does_not_finish_immediately(setup_manager):
    event_bus, manager, task = setup_manager
    finished = []

    event_bus.subscribe(TaskFinished, finished.append)

    manager.start(task.id)
    manager.request_cancellation(task.id)

    assert task.status == TaskStatus.CANCELLING
    assert finished == []

    manager.mark_cancelled(task.id)

    assert task.status == TaskStatus.CANCELLED
    assert len(finished) == 1


def test_remove_finished_task(setup_manager):
    _, manager, task = setup_manager

    manager.start(task.id)
    manager.complete(task.id)

    removed = manager.remove(task.id)

    assert removed is task
    assert manager.get(task.id) is None


def test_cannot_remove_unfinished_task(setup_manager):
    _, manager, task = setup_manager

    with pytest.raises(RuntimeError):
        manager.remove(task.id)


def test_remove_unknown_task_returns_none(setup_manager):
    _, manager, _ = setup_manager

    assert manager.remove("unknown") is None


def test_unknown_task_operation_raises_key_error(setup_manager):
    _, manager, _ = setup_manager

    with pytest.raises(KeyError):
        manager.start("unknown")