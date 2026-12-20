"""Tests for application status presentation."""

import pytest

from xenon.core.events import EventBus
from xenon.core.tasks import Task, TaskManager
from xenon.gui.components.status_bar import StatusBar


@pytest.fixture
def status_bar(qt_app):
    event_bus = EventBus()
    task_manager = TaskManager(event_bus)

    widget = StatusBar(
        event_bus=event_bus,
        task_manager=task_manager,
    )

    yield widget, task_manager

    widget.dispose()
    widget.close()
    widget.deleteLater()

    task_manager.shutdown()


def test_initial_message(status_bar):
    widget, _ = status_bar

    assert widget.message == "ready"


def test_set_message(status_bar):
    widget, _ = status_bar

    widget.set_message("inspecting media")

    assert widget.message == "inspecting media"


def test_clear_message(status_bar):
    widget, _ = status_bar

    widget.set_message("inspecting media")
    widget.clear_message()

    assert widget.message == "ready"


def test_initial_task_count(status_bar):
    widget, _ = status_bar

    assert widget.active_task_count == 0
    assert widget._tasks_button.text() == "0 active tasks"


def test_running_task_updates_count(status_bar):
    widget, manager = status_bar

    task = Task(name="example")
    manager.register(task)
    manager.start(task.id)

    assert widget.active_task_count == 1
    assert widget._tasks_button.text() == "1 active task"


def test_completed_task_updates_count(status_bar):
    widget, manager = status_bar

    task = Task(name="example")
    manager.register(task)
    manager.start(task.id)
    manager.complete(task.id)

    assert widget.active_task_count == 0
    assert widget._tasks_button.text() == "0 active tasks"


def test_failed_task_updates_count(status_bar):
    widget, manager = status_bar

    task = Task(name="example")
    manager.register(task)
    manager.start(task.id)
    manager.fail(task.id, "example error")

    assert widget.active_task_count == 0
    assert widget._tasks_button.text() == "0 active tasks"


def test_cancelling_task_remains_active(status_bar):
    widget, manager = status_bar

    task = Task(name="example")
    manager.register(task)
    manager.start(task.id)
    manager.request_cancellation(task.id)

    assert widget.active_task_count == 1
    assert widget._tasks_button.text() == "1 active task"


def test_cancelled_task_updates_count(status_bar):
    widget, manager = status_bar

    task = Task(name="example")
    manager.register(task)
    manager.start(task.id)
    manager.request_cancellation(task.id)
    manager.mark_cancelled(task.id)

    assert widget.active_task_count == 0
    assert widget._tasks_button.text() == "0 active tasks"


def test_multiple_active_tasks(status_bar):
    widget, manager = status_bar

    for index in range(3):
        task = Task(name=f"example {index}")
        manager.register(task)
        manager.start(task.id)

    assert widget.active_task_count == 3
    assert widget._tasks_button.text() == "3 active tasks"


def test_tasks_requested_signal(status_bar):
    widget, _ = status_bar

    received = []

    widget.tasks_requested.connect(
        lambda: received.append(True)
    )

    widget._tasks_button.click()

    assert received == [True]


def test_tasks_availability(status_bar):
    widget, _ = status_bar

    widget.set_tasks_available(False)

    assert not widget._tasks_button.isEnabled()

    widget.set_tasks_available(True)

    assert widget._tasks_button.isEnabled()


def test_dispose_cancels_subscription(status_bar):
    widget, _ = status_bar

    widget.dispose()

    assert all(
        not subscription.active
        for subscription in widget._subscriptions
    )


def test_pending_task_updates_count(status_bar):
    widget, manager = status_bar

    task = Task(name="example")
    manager.register(task)

    assert widget.active_task_count == 1

    assert widget._tasks_button.text() == (
        "1 active task"
    )