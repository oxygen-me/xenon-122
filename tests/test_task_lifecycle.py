"""Tests for task registry lifecycle and removal."""

import pytest

from xenon.core.event_types import (
    TaskRegistered,
    TaskRemoved,
)
from xenon.core.events import EventBus
from xenon.core.tasks import Task, TaskManager


@pytest.fixture
def lifecycle(qt_app):
    event_bus = EventBus()
    manager = TaskManager(event_bus)

    yield manager, event_bus

    manager.shutdown()


def test_registration_event(lifecycle):
    manager, event_bus = lifecycle

    received = []

    event_bus.subscribe(
        TaskRegistered,
        received.append,
    )

    task = Task(name="example")
    manager.register(task)

    assert len(received) == 1
    assert received[0].task_id == task.id


def test_task_available_during_registration_event(
    lifecycle,
):
    manager, event_bus = lifecycle

    received = []

    event_bus.subscribe(
        TaskRegistered,
        lambda event: received.append(
            manager.get(event.task_id)
        ),
    )

    task = Task(name="example")
    manager.register(task)

    assert received == [task]


def test_removal_event(lifecycle):
    manager, event_bus = lifecycle

    received = []

    event_bus.subscribe(
        TaskRemoved,
        received.append,
    )

    task = Task(name="example")

    manager.register(task)
    manager.start(task.id)
    manager.complete(task.id)

    manager.remove(task.id)

    assert len(received) == 1
    assert received[0].task_id == task.id


def test_task_absent_during_removal_event(
    lifecycle,
):
    manager, event_bus = lifecycle

    received = []

    event_bus.subscribe(
        TaskRemoved,
        lambda event: received.append(
            manager.get(event.task_id)
        ),
    )

    task = Task(name="example")

    manager.register(task)
    manager.start(task.id)
    manager.complete(task.id)

    manager.remove(task.id)

    assert received == [None]


def test_unknown_task_cannot_be_removed(lifecycle):
    manager, _ = lifecycle

    assert not manager.can_remove("unknown")


def test_pending_task_cannot_be_removed(lifecycle):
    manager, _ = lifecycle

    task = Task(name="example")
    manager.register(task)

    assert not manager.can_remove(task.id)


def test_running_task_cannot_be_removed(lifecycle):
    manager, _ = lifecycle

    task = Task(name="example")

    manager.register(task)
    manager.start(task.id)

    assert not manager.can_remove(task.id)


def test_completed_task_can_be_removed(lifecycle):
    manager, _ = lifecycle

    task = Task(name="example")

    manager.register(task)
    manager.start(task.id)
    manager.complete(task.id)

    assert manager.can_remove(task.id)


def test_failed_task_can_be_removed(lifecycle):
    manager, _ = lifecycle

    task = Task(name="example")

    manager.register(task)
    manager.start(task.id)
    manager.fail(task.id, "error")

    assert manager.can_remove(task.id)


def test_cancelled_task_can_be_removed(lifecycle):
    manager, _ = lifecycle

    task = Task(name="example")

    manager.register(task)
    manager.start(task.id)
    manager.request_cancellation(task.id)
    manager.mark_cancelled(task.id)

    assert manager.can_remove(task.id)