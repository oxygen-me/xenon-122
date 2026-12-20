"""Tests for the application home page."""

import pytest

from unittest.mock import Mock

from xenon.services.ffmpeg_availability import (
    FFmpegAvailabilityService,
)
from xenon.tools.ffmpeg_locator import FFmpegLocator

from xenon.core.events import EventBus
from xenon.core.tasks import Task, TaskManager
from xenon.gui.navigation import PageId
from xenon.gui.pages.home import HomePage


@pytest.fixture
def home_page(qt_app):
    event_bus = EventBus()
    manager = TaskManager(event_bus)
    locator = Mock(spec=FFmpegLocator)
    locator.locate.return_value = None

    availability_service = FFmpegAvailabilityService(
        event_bus=event_bus,
        locator=locator,
    )

    page = HomePage(
        event_bus=event_bus,
        task_manager=manager,
        ffmpeg_availability_service=availability_service,
    )

    yield page, manager

    page.dispose()
    page.close()
    page.deleteLater()

    availability_service.shutdown()
    manager.shutdown()


def create_task(manager, name="example"):
    task = Task(name=name)

    manager.register(task)
    manager.start(task.id)

    return task


def test_initial_metrics(home_page):
    page, _ = home_page

    assert page._active_card.value == "0"
    assert page._completed_card.value == "0"
    assert page._failed_card.value == "0"


def test_initial_recent_activity(home_page):
    page, _ = home_page

    assert page._recent_tree.topLevelItemCount() == 0
    assert page._recent_tree.isHidden()
    assert not page._empty_label.isHidden()


def test_pending_task_updates_metrics(home_page):
    page, manager = home_page

    task = Task(name="pending")
    manager.register(task)

    assert page._active_card.value == "1"


def test_running_task_updates_metrics(home_page):
    page, manager = home_page

    create_task(manager)

    assert page._active_card.value == "1"


def test_completed_task_updates_metrics(home_page):
    page, manager = home_page

    task = create_task(manager)

    manager.complete(task.id)

    assert page._active_card.value == "0"
    assert page._completed_card.value == "1"


def test_failed_task_updates_metrics(home_page):
    page, manager = home_page

    task = create_task(manager)

    manager.fail(task.id, "error")

    assert page._active_card.value == "0"
    assert page._failed_card.value == "1"


def test_cancelled_task_updates_metrics(home_page):
    page, manager = home_page

    task = create_task(manager)

    manager.request_cancellation(task.id)
    manager.mark_cancelled(task.id)

    assert page._active_card.value == "0"
    assert page._completed_card.value == "0"
    assert page._failed_card.value == "0"


def test_task_removal_updates_metrics(home_page):
    page, manager = home_page

    task = create_task(manager)

    manager.complete(task.id)
    manager.remove(task.id)

    assert page._completed_card.value == "0"


def test_recent_activity_populated(home_page):
    page, manager = home_page

    create_task(manager, "inspect example.wav")

    assert page._recent_tree.topLevelItemCount() == 1

    item = page._recent_tree.topLevelItem(0)

    assert item.text(0) == "inspect example.wav"
    assert item.text(1) == "running"

    assert not page._recent_tree.isHidden()
    assert page._empty_label.isHidden()


def test_recent_activity_status_updates(home_page):
    page, manager = home_page

    task = create_task(manager)

    manager.complete(task.id)

    item = page._recent_tree.topLevelItem(0)

    assert item.text(1) == "completed"


def test_recent_activity_limit(home_page):
    page, manager = home_page

    for index in range(8):
        create_task(manager, f"task {index}")

    assert page._recent_tree.topLevelItemCount() == 5


def test_recent_activity_order(home_page):
    page, manager = home_page

    create_task(manager, "first")
    create_task(manager, "second")
    create_task(manager, "third")

    names = [
        page._recent_tree.topLevelItem(index).text(0)
        for index in range(3)
    ]

    assert names == [
        "third",
        "second",
        "first",
    ]


def test_removing_last_task_restores_empty_state(
    home_page,
):
    page, manager = home_page

    task = create_task(manager)

    manager.complete(task.id)
    manager.remove(task.id)

    assert page._recent_tree.topLevelItemCount() == 0
    assert page._recent_tree.isHidden()
    assert not page._empty_label.isHidden()


def test_inspect_navigation(home_page):
    page, _ = home_page

    received = []

    page.page_requested.connect(received.append)

    page._inspect_button.click()

    assert received == [PageId.INSPECT]


def test_convert_navigation(home_page):
    page, _ = home_page

    received = []

    page.page_requested.connect(received.append)

    page._convert_button.click()

    assert received == [PageId.CONVERT]


def test_view_all_navigation(home_page):
    page, _ = home_page

    received = []

    page.page_requested.connect(received.append)

    page._view_all_button.click()

    assert received == [PageId.TASKS]


def test_existing_tasks_are_loaded(qt_app):
    event_bus = EventBus()
    manager = TaskManager(event_bus)

    locator = Mock(spec=FFmpegLocator)
    locator.locate.return_value = None

    availability_service = FFmpegAvailabilityService(
        event_bus=event_bus,
        locator=locator,
    )

    task = create_task(manager)

    manager.complete(task.id)

    page = HomePage(
        event_bus=event_bus,
        task_manager=manager,
        ffmpeg_availability_service=availability_service,
    )

    try:
        assert page._completed_card.value == "1"

        assert (
            page._recent_tree.topLevelItemCount()
            == 1
        )

    finally:
        page.dispose()
        page.close()
        page.deleteLater()

        manager.shutdown()
        availability_service.shutdown()


def test_progress_does_not_refresh_home(
    home_page,
    monkeypatch,
):
    page, manager = home_page

    task = create_task(manager)

    calls = []

    monkeypatch.setattr(
        page,
        "refresh",
        lambda: calls.append(True),
    )

    manager.set_progress(task.id, 50)

    assert calls == []


def test_dispose(home_page):
    page, _ = home_page

    page.dispose()

    assert all(
        not subscription.active
        for subscription in page._subscriptions
    )


def test_conversion_quick_action_text(home_page):
    page, _ = home_page

    assert page._convert_button.text() == "convert media"


def test_conversion_quick_action_enabled(home_page):
    page, _ = home_page

    assert page._convert_button.isEnabled()


def test_quick_actions(home_page):
    page, _ = home_page

    from PySide6.QtWidgets import QPushButton

    actions = {
        button.text()
        for button in page.findChildren(QPushButton)
        if button.property("homeAction")
    }

    assert actions == {
        "inspect media",
        "convert media",
    }