"""Background task definitions and lifecycle management."""

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum, auto
from threading import Event
from typing import Any
from uuid import uuid4

from PySide6.QtCore import QObject, QThreadPool, Qt, Slot, QThread

from xenon.core.events import EventBus
from xenon.core.event_types import (
    TaskFinished,
    TaskProgressChanged,
    TaskStarted,
    TaskStateChanged,
    TaskRegistered,
    TaskRemoved,
    TaskWorkerReleased,
)
from xenon.core.workers import TaskWorker


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class TaskStatus(Enum):
    PENDING = auto()
    RUNNING = auto()
    CANCELLING = auto()
    COMPLETED = auto()
    FAILED = auto()
    CANCELLED = auto()


@dataclass
class Task:
    """Represents an individual application operation."""

    name: str
    id: str = field(default_factory=lambda: str(uuid4()))
    result: Any = field(default=None, init=False, repr=False)

    _status: TaskStatus = field(
        default=TaskStatus.PENDING,
        init=False,
        repr=False,
    )

    @property
    def status(self) -> TaskStatus:
        return self._status

    progress: float | None = field(default=None, init=False)
    error: str | None = field(default=None, init=False)

    created_at: datetime = field(default_factory=utc_now, init=False)
    started_at: datetime | None = field(default=None, init=False)
    finished_at: datetime | None = field(default=None, init=False)

    @property
    def is_finished(self) -> bool:
        return self.status in {
            TaskStatus.COMPLETED,
            TaskStatus.FAILED,
            TaskStatus.CANCELLED,
        }

    def start(self) -> None:
        self._transition(TaskStatus.RUNNING)
        self.started_at = utc_now()

    def set_progress(self, percentage: float) -> None:
        if self.status not in {
            TaskStatus.RUNNING,
            TaskStatus.CANCELLING,
        }:
            raise RuntimeError("Cannot update progress for an inactive task.")

        if not 0.0 <= percentage <= 100.0:
            raise ValueError("Progress must be between 0 and 100.")

        self.progress = percentage

    def complete(self) -> None:
        self._transition(TaskStatus.COMPLETED)
        self.progress = 100.0
        self.finished_at = utc_now()

    def fail(self, error: str) -> None:
        if not error:
            raise ValueError("A failure message is required.")

        self._transition(TaskStatus.FAILED)
        self.error = error
        self.finished_at = utc_now()

    def request_cancellation(self) -> None:
        if self.status == TaskStatus.PENDING:
            self._transition(TaskStatus.CANCELLED)
            self.finished_at = utc_now()
            return

        self._transition(TaskStatus.CANCELLING)

    def mark_cancelled(self) -> None:
        self._transition(TaskStatus.CANCELLED)
        self.finished_at = utc_now()

    def _transition(self, new_status: TaskStatus) -> None:
        allowed_transitions = {
            TaskStatus.PENDING: {
                TaskStatus.RUNNING,
                TaskStatus.CANCELLED,
            },
            TaskStatus.RUNNING: {
                TaskStatus.CANCELLING,
                TaskStatus.COMPLETED,
                TaskStatus.FAILED,
            },
            TaskStatus.CANCELLING: {
                TaskStatus.CANCELLED,
                TaskStatus.COMPLETED,
                TaskStatus.FAILED,
            },
            TaskStatus.COMPLETED: set(),
            TaskStatus.FAILED: set(),
            TaskStatus.CANCELLED: set(),
        }

        if new_status not in allowed_transitions[self.status]:
            raise RuntimeError(
                f"Invalid task transition: "
                f"{self.status.name} -> {new_status.name}"
            )

        self._status = new_status




class TaskManager(QObject):
    """Tracks and executes application tasks."""

    def __init__(
        self,
        event_bus: EventBus,
        max_thread_count: int | None = None,
    ) -> None:
        super().__init__()

        self._event_bus = event_bus
        self._tasks: dict[str, Task] = {}
        self._workers: dict[str, TaskWorker] = {}
        self._cancellation_events: dict[str, Event] = {}

        self._thread_pool = QThreadPool(self)

        if max_thread_count is not None:
            self._thread_pool.setMaxThreadCount(max_thread_count)

    def register(self, task: Task) -> None:
        self._assert_thread()
        if task.id in self._tasks:
            raise ValueError(f"Task already registered: {task.id}")

        self._tasks[task.id] = task
        self._event_bus.publish(
            TaskRegistered(task_id=task.id)
        )

    def get(self, task_id: str) -> Task | None:
        return self._tasks.get(task_id)

    def get_all(self) -> tuple[Task, ...]:
        return tuple(self._tasks.values())

    def remove(self, task_id: str) -> Task | None:
        self._assert_thread()
        task = self._tasks.get(task_id)

        if task is None:
            return None

        if not task.is_finished:
            raise RuntimeError("Cannot remove an unfinished task.")

        if task_id in self._workers:
            raise RuntimeError("Cannot remove a task while its worker is active.")

        removed = self._tasks.pop(task_id)

        self._event_bus.publish(
            TaskRemoved(task_id=task_id)
        )

        return removed

    def submit(
        self,
        name: str,
        function: Callable[..., Any],
        *args: Any,
        **kwargs: Any,
    ) -> Task:
        self._assert_thread()
        task = Task(name=name)
        self.register(task)

        cancellation_event = Event()
        self._cancellation_events[task.id] = cancellation_event

        worker = TaskWorker(
            task_id=task.id,
            function=function,
            args=args,
            kwargs=kwargs,
            cancellation_event=cancellation_event,
        )

        worker.signals.progress.connect(
            self._on_worker_progress,
            Qt.ConnectionType.QueuedConnection,
        )
        worker.signals.completed.connect(
            self._on_worker_completed,
            Qt.ConnectionType.QueuedConnection,
        )
        worker.signals.failed.connect(
            self._on_worker_failed,
            Qt.ConnectionType.QueuedConnection,
        )
        worker.signals.cancelled.connect(
            self._on_worker_cancelled,
            Qt.ConnectionType.QueuedConnection,
        )
        worker.signals.finished.connect(
            self._on_worker_finished,
            Qt.ConnectionType.QueuedConnection,
        )

        self._workers[task.id] = worker

        self.start(task.id)
        self._thread_pool.start(worker)

        return task

    def start(self, task_id: str) -> None:
        self._assert_thread()
        task = self._get_required(task_id)
        previous_status = task.status

        task.start()

        self._publish_state_change(task, previous_status)
        self._event_bus.publish(TaskStarted(task_id=task.id))

    def set_progress(self, task_id: str, percentage: float) -> None:
        self._assert_thread()
        task = self._get_required(task_id)
        task.set_progress(percentage)

        self._event_bus.publish(
            TaskProgressChanged(
                task_id=task.id,
                progress=percentage,
            )
        )

    def complete(self, task_id: str) -> None:
        self._assert_thread()
        self._finish(task_id, TaskStatus.COMPLETED)

    def fail(self, task_id: str, error: str) -> None:
        self._assert_thread()
        task = self._get_required(task_id)
        previous_status = task.status

        task.fail(error)

        self._publish_state_change(task, previous_status)
        self._publish_finished(task)

    def request_cancellation(self, task_id: str) -> None:
        self._assert_thread()
        task = self._get_required(task_id)
        previous_status = task.status

        task.request_cancellation()

        cancellation_event = self._cancellation_events.get(task_id)

        if cancellation_event is not None:
            cancellation_event.set()

        self._publish_state_change(task, previous_status)

        if task.is_finished:
            self._publish_finished(task)

    def mark_cancelled(self, task_id: str) -> None:
        self._assert_thread()
        self._finish(task_id, TaskStatus.CANCELLED)

    def shutdown(self, timeout: int = -1) -> bool:
        """Request cancellation and wait for workers to finish.

        Args:
            timeout: Maximum wait in milliseconds.
                -1 means wait indefinitely.

        Returns:
            True if all workers have finished, otherwise False.
        """
        self._assert_thread()

        for task_id, cancellation_event in tuple(
                self._cancellation_events.items()
        ):
            task = self._tasks.get(task_id)

            if task is None or task.is_finished:
                continue

            if task.status == TaskStatus.RUNNING:
                self.request_cancellation(task_id)

            cancellation_event.set()

        return self._thread_pool.waitForDone(timeout)

    def _finish(self, task_id: str, status: TaskStatus) -> None:
        task = self._get_required(task_id)
        previous_status = task.status

        if status == TaskStatus.COMPLETED:
            task.complete()
        elif status == TaskStatus.CANCELLED:
            task.mark_cancelled()
        else:
            raise ValueError(f"Unsupported finish status: {status}")

        self._publish_state_change(task, previous_status)
        self._publish_finished(task)

    def _publish_state_change(
        self,
        task: Task,
        previous_status: TaskStatus,
    ) -> None:
        self._event_bus.publish(
            TaskStateChanged(
                task_id=task.id,
                previous_status=previous_status.name,
                current_status=task.status.name,
            )
        )

    def _publish_finished(self, task: Task) -> None:
        self._event_bus.publish(
            TaskFinished(
                task_id=task.id,
                status=task.status.name,
                error=task.error,
            )
        )

    def _get_required(self, task_id: str) -> Task:
        task = self.get(task_id)

        if task is None:
            raise KeyError(f"Unknown task: {task_id}")

        return task

    def _assert_thread(self) -> None:
        if QThread.currentThread() != self.thread():
            raise RuntimeError(
                "TaskManager methods must be called from its owning thread."
            )

    def _cleanup_worker(self, task_id: str) -> None:
        worker = self._workers.pop(task_id, None)
        self._cancellation_events.pop(task_id, None)

        if worker is not None:
            self._event_bus.publish(
                TaskWorkerReleased(task_id=task_id)
            )

    @Slot(str, float)
    def _on_worker_progress(
        self,
        task_id: str,
        percentage: float,
    ) -> None:
        task = self.get(task_id)

        if task is None or task.is_finished:
            return

        self.set_progress(task_id, percentage)

    @Slot(str, object)
    def _on_worker_completed(
        self,
        task_id: str,
        result: Any,
    ) -> None:
        task = self.get(task_id)

        if task is None or task.is_finished:
            return

        task.result = result
        self.complete(task_id)

    @Slot(str)
    def _on_worker_failed(self, task_id: str, error: str) -> None:
        task = self.get(task_id)

        if task is None or task.is_finished:
            return

        self.fail(task_id, error)

    @Slot(str)
    def _on_worker_cancelled(self, task_id: str) -> None:
        task = self.get(task_id)

        if task is None or task.is_finished:
            return

        if task.status == TaskStatus.RUNNING:
            previous_status = task.status
            task.request_cancellation()
            self._publish_state_change(task, previous_status)

        self.mark_cancelled(task_id)

    @Slot(str)
    def _on_worker_finished(self, task_id: str) -> None:
        self._cleanup_worker(task_id)

    def can_remove(self, task_id: str) -> bool:
        """Return whether a task can safely be removed."""

        task = self.get(task_id)

        return (
                task is not None
                and task.is_finished
                and task_id not in self._workers
        )