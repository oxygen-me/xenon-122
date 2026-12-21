"""Application service for remote media downloads."""

from collections.abc import Callable

from xenon.core.download import (
    DownloadRequest,
    DownloadResult,
)
from xenon.core.tasks import Task, TaskManager
from xenon.core.workers import TaskContext
from xenon.engines.download import DownloadEngine


class DownloadService:
    """Coordinates synchronous and background downloads."""

    def __init__(
        self,
        engine: DownloadEngine,
        task_manager: TaskManager,
    ) -> None:
        self._engine = engine
        self._task_manager = task_manager

    def download(
        self,
        request: DownloadRequest,
        *,
        is_cancelled: Callable[[], bool] | None = None,
        on_progress: Callable[[float], None] | None = None,
    ) -> DownloadResult:
        """Download media synchronously."""
        return self._engine.download(
            request,
            is_cancelled=is_cancelled,
            on_progress=on_progress,
        )

    def submit(
        self,
        request: DownloadRequest,
    ) -> Task:
        """Submit a download to the task manager."""
        return self._task_manager.submit(
            f"Download {request.output_path.name}",
            self._execute,
            request,
        )

    def _execute(
        self,
        context: TaskContext,
        request: DownloadRequest,
    ) -> DownloadResult:
        """Execute a download within a task context."""
        return self.download(
            request,
            is_cancelled=lambda: context.is_cancelled,
            on_progress=context.report_progress,
        )