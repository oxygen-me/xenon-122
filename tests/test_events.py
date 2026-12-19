import pytest

from xenon.core.events import EventBus
from xenon.core.event_types import (
    DownloadProgress,
    TaskFinished,
)


def test_subscriber_receives_event() -> None:
    event_bus = EventBus()
    received = []

    event_bus.subscribe(DownloadProgress, received.append)

    event = DownloadProgress("task-001", 50.0, "Downloading")
    event_bus.publish(event)

    assert received == [event]


def test_multiple_subscribers_receive_event() -> None:
    event_bus = EventBus()
    first = []
    second = []

    event_bus.subscribe(DownloadProgress, first.append)
    event_bus.subscribe(DownloadProgress, second.append)

    event = DownloadProgress("task-001", 50.0, "Downloading")
    event_bus.publish(event)

    assert first == [event]
    assert second == [event]


def test_cancel_subscription() -> None:
    event_bus = EventBus()
    received = []

    subscription = event_bus.subscribe(
        DownloadProgress,
        received.append,
    )

    subscription.cancel()

    event_bus.publish(
        DownloadProgress("task-001", 50.0, "Downloading")
    )

    assert received == []
    assert subscription.active is False


def test_cancel_subscription_is_idempotent() -> None:
    event_bus = EventBus()

    subscription = event_bus.subscribe(
        DownloadProgress,
        lambda event: None,
    )

    subscription.cancel()
    subscription.cancel()

    assert subscription.active is False


def test_event_types_are_isolated() -> None:
    event_bus = EventBus()
    received = []

    event_bus.subscribe(DownloadProgress, received.append)

    event_bus.publish(TaskFinished("task-001", "test", "pass"))

    assert received == []


def test_subscriber_exception_does_not_interrupt_dispatch(
    caplog: pytest.LogCaptureFixture,
) -> None:
    event_bus = EventBus()
    received = []

    def failing_subscriber(event: DownloadProgress) -> None:
        raise RuntimeError("Test exception")

    event_bus.subscribe(DownloadProgress, failing_subscriber)
    event_bus.subscribe(DownloadProgress, received.append)

    event_bus.publish(
        DownloadProgress("task-001", 50.0, "Downloading")
    )

    assert len(received) == 1
    assert "Subscriber failed" in caplog.text


def test_subscription_changes_during_dispatch() -> None:
    event_bus = EventBus()
    received = []

    def second_subscriber(event: DownloadProgress) -> None:
        received.append("second")

    def first_subscriber(event: DownloadProgress) -> None:
        received.append("first")
        event_bus.subscribe(DownloadProgress, second_subscriber)

    event_bus.subscribe(DownloadProgress, first_subscriber)

    event = DownloadProgress("task-001", 50.0, "Downloading")

    event_bus.publish(event)
    assert received == ["first"]

    event_bus.publish(event)
    assert received == ["first", "first", "second"]