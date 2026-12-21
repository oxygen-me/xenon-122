"""Tests for subscription changes during event dispatch."""

from unittest.mock import Mock

from xenon.core.event_types import TaskStarted
from xenon.core.events import EventBus


def test_cancelled_subscriber_skipped_during_dispatch():
    bus = EventBus()

    callback = Mock()

    def cancel_subscriber(event):
        subscription.cancel()

    bus.subscribe(
        TaskStarted,
        cancel_subscriber,
    )

    subscription = bus.subscribe(
        TaskStarted,
        callback,
    )

    bus.publish(
        TaskStarted(task_id="task")
    )

    callback.assert_not_called()

    assert not subscription.active


def test_subscriber_can_cancel_itself():
    bus = EventBus()

    callback = Mock()

    def receive(event):
        callback(event)
        subscription.cancel()

    subscription = bus.subscribe(
        TaskStarted,
        receive,
    )

    event = TaskStarted(task_id="task")

    bus.publish(event)
    bus.publish(event)

    callback.assert_called_once_with(event)

    assert not subscription.active


def test_new_subscriber_waits_until_next_dispatch():
    bus = EventBus()

    callback = Mock()

    def register_subscriber(event):
        bus.subscribe(
            TaskStarted,
            callback,
        )

        subscription.cancel()

    subscription = bus.subscribe(
        TaskStarted,
        register_subscriber,
    )

    event = TaskStarted(task_id="task")

    bus.publish(event)

    callback.assert_not_called()

    bus.publish(event)

    callback.assert_called_once_with(event)


def test_cancelled_and_replaced_subscriber_waits():
    bus = EventBus()

    callback = Mock()

    def replace_subscriber(event):
        original.cancel()

        bus.subscribe(
            TaskStarted,
            callback,
        )

        replacement.cancel()

    replacement = bus.subscribe(
        TaskStarted,
        replace_subscriber,
    )

    original = bus.subscribe(
        TaskStarted,
        callback,
    )

    event = TaskStarted(task_id="task")

    bus.publish(event)

    callback.assert_not_called()

    bus.publish(event)

    callback.assert_called_once_with(event)


def test_subscriber_failure_does_not_stop_dispatch():
    bus = EventBus()

    failing = Mock(
        side_effect=RuntimeError("subscriber failed")
    )

    remaining = Mock()

    bus.subscribe(TaskStarted, failing)
    bus.subscribe(TaskStarted, remaining)

    event = TaskStarted(task_id="task")

    bus.publish(event)

    failing.assert_called_once_with(event)
    remaining.assert_called_once_with(event)


def test_publish_without_subscribers_does_not_store_type():
    bus = EventBus()

    bus.publish(
        TaskStarted(task_id="task")
    )

    assert TaskStarted not in bus._subscribers


def test_subscriber_order_preserved():
    bus = EventBus()

    calls = []

    for index in range(3):
        bus.subscribe(
            TaskStarted,
            lambda event, index=index: calls.append(index),
        )

    bus.publish(
        TaskStarted(task_id="task")
    )

    assert calls == [0, 1, 2]