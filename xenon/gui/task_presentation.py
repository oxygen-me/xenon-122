"""Presentation helpers for background tasks."""

from xenon.core.tasks import Task, TaskStatus


def format_task_status(status: TaskStatus) -> str:
    return status.name.lower()


def format_task_progress(task: Task) -> str:
    if task.status == TaskStatus.COMPLETED:
        return "100%"

    if task.status == TaskStatus.PENDING:
        return "—"

    if task.progress is None:
        return "—"

    return f"{task.progress:.1f}".removesuffix(".0") + "%"


def can_cancel_task(task: Task) -> bool:
    return task.status == TaskStatus.RUNNING