"""Background task definitions and lifecycle management."""

from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum, auto
from uuid import uuid4

from xenon.core.events import EventBus
from xenon.core.event_types import (
    TaskFinished,
    TaskProgressChanged,
    TaskStarted,
    TaskStateChanged
)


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



class TaskManager:
    """Tracks and coordinates application tasks."""

    def __init__(self, event_bus: EventBus) -> None:
        self._event_bus = event_bus
        self._tasks: dict[str, Task] = {}

    def register(self, task: Task) -> None:
        if task.id in self._tasks:
            raise ValueError(f"Task already registered: {task.id}")

        self._tasks[task.id] = task

    def get(self, task_id: str) -> Task | None:
        return self._tasks.get(task_id)

    def get_all(self) -> tuple[Task, ...]:
        return tuple(self._tasks.values())

    def remove(self, task_id: str) -> Task | None:
        task = self._tasks.get(task_id)

        if task is None:
            return None

        if not task.is_finished:
            raise RuntimeError("Cannot remove an unfinished task.")

        return self._tasks.pop(task_id)

    def start(self, task_id: str) -> None:
        task = self._get_required(task_id)
        previous_status = task.status

        task.start()

        self._event_bus.publish(
            TaskStateChanged(
                task_id=task.id,
                previous_status=previous_status.name,
                current_status=task.status.name,
            )
        )
        self._event_bus.publish(TaskStarted(task_id=task.id))

    def set_progress(self, task_id: str, percentage: float) -> None:
        task = self._get_required(task_id)
        task.set_progress(percentage)

        self._event_bus.publish(
            TaskProgressChanged(
                task_id=task.id,
                progress=percentage,
            )
        )

    def complete(self, task_id: str) -> None:
        self._finish(task_id, TaskStatus.COMPLETED)

    def fail(self, task_id: str, error: str) -> None:
        task = self._get_required(task_id)
        previous_status = task.status

        task.fail(error)

        self._publish_state_change(task, previous_status)
        self._publish_finished(task)

    def request_cancellation(self, task_id: str) -> None:
        task = self._get_required(task_id)
        previous_status = task.status

        task.request_cancellation()

        self._publish_state_change(task, previous_status)

        if task.is_finished:
            self._publish_finished(task)

    def mark_cancelled(self, task_id: str) -> None:
        self._finish(task_id, TaskStatus.CANCELLED)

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
