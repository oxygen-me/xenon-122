"""Tests for the background tasks page."""

import pytest

from xenon.core.events import EventBus
from xenon.core.tasks import (
    Task,
    TaskManager,
    TaskStatus,
)
from xenon.gui.pages.tasks import TasksPage


@pytest.fixture
def tasks_page(qt_app):
    event_bus = EventBus()
    manager = TaskManager(event_bus)

    page = TasksPage(
        event_bus=event_bus,
        task_manager=manager,
    )

    yield page, manager

    page.dispose()
    page.close()
    page.deleteLater()

    manager.shutdown()


def create_task(manager, name="example"):
    task = Task(name=name)

    manager.register(task)
    manager.start(task.id)

    return task


def select_task(page, task):
    page._tree.setCurrentItem(
        page._items[task.id]
    )


def test_initial_state(tasks_page):
    page, _ = tasks_page

    assert page._tree.topLevelItemCount() == 0

    assert page._summary.text() == (
        "0 active · 0 finished"
    )

    assert not page._cancel_button.isEnabled()
    assert not page._remove_button.isEnabled()
    assert not page._clear_button.isEnabled()


def test_started_task_appears(tasks_page):
    page, manager = tasks_page

    task = create_task(manager)

    assert page._tree.topLevelItemCount() == 1

    item = page._items[task.id]

    assert item.text(0) == "example"
    assert item.text(1) == "running"

    assert page._summary.text() == (
        "1 active · 0 finished"
    )


def test_progress_updates(tasks_page):
    page, manager = tasks_page

    task = create_task(manager)

    manager.set_progress(task.id, 65)

    assert page._items[task.id].text(2) == "65%"


def test_completion_updates(tasks_page):
    page, manager = tasks_page

    task = create_task(manager)

    manager.complete(task.id)

    item = page._items[task.id]

    assert item.text(1) == "completed"
    assert item.text(2) == "100%"

    assert page._summary.text() == (
        "0 active · 1 finished"
    )


def test_failure_updates(tasks_page):
    page, manager = tasks_page

    task = create_task(manager)

    manager.fail(task.id, "operation failed")

    assert page._items[task.id].text(1) == "failed"


def test_selected_failure_displays_error(tasks_page):
    page, manager = tasks_page

    task = create_task(manager)

    manager.fail(task.id, "operation failed")

    select_task(page, task)

    assert page._error_label.text() == (
        "operation failed"
    )

    assert not page._error_label.isHidden()


def test_running_task_controls(tasks_page):
    page, manager = tasks_page

    task = create_task(manager)

    select_task(page, task)

    assert page._cancel_button.isEnabled()
    assert not page._remove_button.isEnabled()


def test_completed_task_controls(tasks_page):
    page, manager = tasks_page

    task = create_task(manager)

    manager.complete(task.id)

    select_task(page, task)

    assert not page._cancel_button.isEnabled()
    assert page._remove_button.isEnabled()
    assert page._clear_button.isEnabled()


def test_cancel_selected(tasks_page):
    page, manager = tasks_page

    task = create_task(manager)

    select_task(page, task)

    page.cancel_selected()

    assert task.status == TaskStatus.CANCELLING
    assert not page._cancel_button.isEnabled()


def test_remove_selected(tasks_page):
    page, manager = tasks_page

    task = create_task(manager)

    manager.complete(task.id)

    select_task(page, task)

    page.remove_selected()

    assert manager.get(task.id) is None
    assert task.id not in page._items

    assert page._tree.topLevelItemCount() == 0


def test_clear_finished(tasks_page):
    page, manager = tasks_page

    running = create_task(manager, "running")
    completed = create_task(manager, "completed")
    failed = create_task(manager, "failed")

    manager.complete(completed.id)
    manager.fail(failed.id, "error")

    page.clear_finished()

    assert manager.get(running.id) is running
    assert manager.get(completed.id) is None
    assert manager.get(failed.id) is None

    assert page._tree.topLevelItemCount() == 1


def test_progress_preserves_item(tasks_page):
    page, manager = tasks_page

    task = create_task(manager)

    original = page._items[task.id]

    manager.set_progress(task.id, 50)

    assert page._items[task.id] is original


def test_progress_preserves_selection(tasks_page):
    page, manager = tasks_page

    task = create_task(manager)

    select_task(page, task)

    manager.set_progress(task.id, 50)

    assert page.selected_task is task


def test_refresh_removes_stale_items(tasks_page):
    page, manager = tasks_page

    task = create_task(manager)

    manager.complete(task.id)
    manager.remove(task.id)

    page.refresh()

    assert task.id not in page._items


def test_existing_tasks_are_loaded(qt_app):
    event_bus = EventBus()
    manager = TaskManager(event_bus)

    task = create_task(manager)

    page = TasksPage(
        event_bus=event_bus,
        task_manager=manager,
    )

    try:
        assert task.id in page._items
        assert page._tree.topLevelItemCount() == 1

    finally:
        page.dispose()
        page.close()
        page.deleteLater()
        manager.shutdown()


def test_dispose(tasks_page):
    page, _ = tasks_page

    page.dispose()

    assert all(
        not subscription.active
        for subscription in page._subscriptions
    )


def test_registered_pending_task_appears(tasks_page):
    page, manager = tasks_page

    task = Task(name="pending example")
    manager.register(task)

    assert task.id in page._items

    assert page._items[task.id].text(1) == (
        "pending"
    )

    assert page._summary.text() == (
        "1 active · 0 finished"
    )


def test_external_removal_updates_page(tasks_page):
    page, manager = tasks_page

    task = create_task(manager)

    manager.complete(task.id)
    manager.remove(task.id)

    assert task.id not in page._items

    assert page._tree.topLevelItemCount() == 0

    assert page._summary.text() == (
        "0 active · 0 finished"
    )


def test_progress_does_not_recalculate_controls(
    tasks_page,
    monkeypatch,
):
    page, manager = tasks_page

    task = create_task(manager)

    calls = []

    monkeypatch.setattr(
        page,
        "_update_controls",
        lambda: calls.append(True),
    )

    manager.set_progress(task.id, 50)

    assert calls == []
    assert page._items[task.id].text(2) == "50%"