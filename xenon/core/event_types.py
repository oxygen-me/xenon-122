"""application event definitions."""

from dataclasses import dataclass


class Event:
    """base class for application events."""


@dataclass(frozen=True)
class DownloadProgress(Event):
    task_id: str
    percentage: float
    status: str


@dataclass(frozen=True)
class TaskCompleted(Event):
    task_id: str


@dataclass(frozen=True)
class TaskFailed(Event):
    task_id: str
    error: str


@dataclass(frozen=True)
class TaskStarted(Event):
    task_id: str


@dataclass(frozen=True)
class TaskProgressChanged(Event):
    task_id: str
    progress: float


@dataclass(frozen=True)
class TaskStateChanged(Event):
    task_id: str
    previous_status: str
    current_status: str


@dataclass(frozen=True)
class TaskFinished(Event):
    task_id: str
    status: str
    error: str | None = None