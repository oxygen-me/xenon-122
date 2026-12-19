"""Qt background task workers."""

import logging

from collections.abc import Callable
from threading import Event
from typing import Any

from PySide6.QtCore import QObject, QRunnable, Signal

from xenon.core.errors import OperationCancelledError


logger = logging.getLogger(__name__)


class TaskContext:
    """Provides an operation with progress and cancellation controls."""

    def __init__(
        self,
        cancellation_event: Event,
        progress_callback: Callable[[float], None],
    ) -> None:
        self._cancellation_event = cancellation_event
        self._progress_callback = progress_callback

    @property
    def is_cancelled(self) -> bool:
        return self._cancellation_event.is_set()

    def report_progress(self, percentage: float) -> None:
        if not 0.0 <= percentage <= 100.0:
            raise ValueError("Progress must be between 0 and 100.")

        self._progress_callback(percentage)

    def raise_if_cancelled(self) -> None:
        if self.is_cancelled:
            raise OperationCancelledError("Task was cancelled.")



class WorkerSignals(QObject):
    """Signals emitted by a background task worker."""

    progress = Signal(str, float)
    completed = Signal(str, object)
    failed = Signal(str, str)
    cancelled = Signal(str)
    finished = Signal(str)


class TaskWorker(QRunnable):
    """Executes an operation in a background thread."""

    def __init__(
        self,
        task_id: str,
        function: Callable[..., Any],
        args: tuple,
        kwargs: dict[str, Any],
        cancellation_event: Event,
    ) -> None:
        super().__init__()

        self.task_id = task_id
        self.function = function
        self.args = args
        self.kwargs = kwargs
        self.cancellation_event = cancellation_event

        self.signals = WorkerSignals()

    def run(self) -> None:
        context = TaskContext(
            cancellation_event=self.cancellation_event,
            progress_callback=lambda percentage: (
                self.signals.progress.emit(self.task_id, percentage)
            ),
        )

        try:
            context.raise_if_cancelled()

            result = self.function(
                context,
                *self.args,
                **self.kwargs,
            )

        except OperationCancelledError:
            self.signals.cancelled.emit(self.task_id)

        except Exception as error:
            logger.exception("Background task failed.")
            self.signals.failed.emit(self.task_id, str(error))

        else:
            self.signals.completed.emit(self.task_id, result)

        finally:
            self.signals.finished.emit(self.task_id)
