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