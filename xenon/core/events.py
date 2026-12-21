"""Application event bus."""

import logging

from collections import defaultdict
from collections.abc import Callable
from typing import Any, TypeVar

from xenon.core.event_types import Event


logger = logging.getLogger(__name__)

E = TypeVar("E", bound=Event)


class Subscription:
    """Represents an active EventBus subscription."""

    def __init__(
        self,
        event_bus: "EventBus",
        event_type: type[Event],
        subscription_id: int,
    ) -> None:
        self._event_bus = event_bus
        self._event_type = event_type
        self._subscription_id = subscription_id
        self._active = True

    @property
    def active(self) -> bool:
        return self._active

    def cancel(self) -> None:
        if not self._active:
            return

        self._event_bus._unsubscribe(
            self._event_type,
            self._subscription_id,
        )

        self._active = False


class EventBus:
    """Synchronous, typed publish-subscribe event system."""

    def __init__(self) -> None:
        self._subscribers: dict[
            type[Event],
            dict[int, Callable[[Any], None]],
        ] = defaultdict(dict)

        self._next_id = 0

    def subscribe(
        self,
        event_type: type[E],
        callback: Callable[[E], None],
    ) -> Subscription:
        subscription_id = self._next_id
        self._next_id += 1

        self._subscribers[event_type][subscription_id] = callback

        return Subscription(
            self,
            event_type,
            subscription_id,
        )

    def publish(self, event: Event) -> None:
        event_type = type(event)

        subscription_ids = tuple(
            self._subscribers.get(event_type, ())
        )

        for subscription_id in subscription_ids:
            callback = self._subscribers.get(
                event_type,
                {},
            ).get(subscription_id)

            if callback is None:
                continue

            try:
                callback(event)

            except Exception:
                logger.exception(
                    "Subscriber failed while handling event %s",
                    event_type.__name__,
                )

    def _unsubscribe(
        self,
        event_type: type[Event],
        subscription_id: int,
    ) -> None:
        subscribers = self._subscribers.get(event_type)

        if subscribers is None:
            return

        subscribers.pop(subscription_id, None)

        if not subscribers:
            self._subscribers.pop(event_type, None)