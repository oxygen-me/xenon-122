"""Background task definitions and lifecycle management."""

from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum, auto
from uuid import uuid4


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
