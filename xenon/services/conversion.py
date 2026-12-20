"""Application service for media conversion."""

from collections.abc import Callable

from xenon.core.conversion import (
    ConversionRequest,
    ConversionResult,
)
from xenon.core.tasks import Task, TaskManager
from xenon.core.workers import TaskContext
from xenon.engines.ffmpeg import FFmpegEngine


class ConversionService:
    """Coordinates synchronous and background conversions."""

    def __init__(
        self,
        engine: FFmpegEngine,
        task_manager: TaskManager,
    ) -> None:
        self._engine = engine
        self._task_manager = task_manager

    def convert(
        self,
        request: ConversionRequest,
        *,
        is_cancelled: Callable[[], bool] | None = None,
        on_progress: Callable[[float], None] | None = None,
    ) -> ConversionResult:
        """Convert media synchronously."""

        return self._engine.convert(
            request,
            is_cancelled=is_cancelled,
            on_progress=on_progress,
        )

    def submit(
        self,
        request: ConversionRequest,
    ) -> Task:
        """Submit a conversion to the task manager."""

        return self._task_manager.submit(
            f"Convert {request.input_path.name}",
            self._execute,
            request,
        )

    def _execute(
        self,
        context: TaskContext,
        request: ConversionRequest,
    ) -> ConversionResult:
        return self.convert(
            request,
            is_cancelled=lambda: context.is_cancelled,
            on_progress=context.report_progress,
        )