"""Synchronous and asynchronous remote media extraction."""

from collections.abc import Callable

from xenon.core.remote_media import RemoteMediaInfo
from xenon.core.tasks import Task, TaskManager
from xenon.core.workers import TaskContext
from xenon.engines.ytdlp import YtDlpEngine


class RemoteExtractionService:
    """Provides application-level remote media extraction."""

    def __init__(
        self,
        engine: YtDlpEngine,
        task_manager: TaskManager,
    ) -> None:
        self._engine = engine
        self._task_manager = task_manager

    def extract(
        self,
        url: str,
        *,
        is_cancelled: Callable[[], bool] | None = None,
    ) -> RemoteMediaInfo:
        """Extract remote media information synchronously."""

        return self._engine.extract(
            url,
            is_cancelled=is_cancelled,
        )

    def submit(self, url: str) -> Task:
        """Submit a background remote extraction task."""

        return self._task_manager.submit(
            "Extract remote media",
            self._execute,
            url,
        )

    def _execute(
        self,
        context: TaskContext,
        url: str,
    ) -> RemoteMediaInfo:
        return self.extract(
            url,
            is_cancelled=lambda: context.is_cancelled,
        )