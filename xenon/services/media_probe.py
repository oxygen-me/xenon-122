"""Synchronous and asynchronous media inspection services."""

from collections.abc import Callable
from pathlib import Path

from xenon.core.media import MediaInfo
from xenon.core.tasks import Task, TaskManager
from xenon.core.workers import TaskContext
from xenon.engines.ffprobe import FFprobeEngine


class MediaProbeService:
    """Provides application-level media inspection operations."""

    def __init__(
        self,
        engine: FFprobeEngine,
        task_manager: TaskManager,
    ) -> None:
        self._engine = engine
        self._task_manager = task_manager

    def probe(
        self,
        path: Path,
        *,
        is_cancelled: Callable[[], bool] | None = None,
    ) -> MediaInfo:
        """Inspect a media file synchronously."""

        return self._engine.probe(
            path,
            is_cancelled=is_cancelled,
        )

    def submit(self, path: Path) -> Task:
        """Submit a background media inspection task."""

        return self._task_manager.submit(
            f"Inspect {path.name}",
            self._execute,
            path,
        )

    def _execute(
        self,
        context: TaskContext,
        path: Path,
    ) -> MediaInfo:
        return self.probe(
            path,
            is_cancelled=lambda: context.is_cancelled,
        )