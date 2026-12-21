"""Remote media extraction lifecycle management."""

from PySide6.QtCore import QObject, Signal

from xenon.core.event_types import (
    TaskFinished,
    TaskStateChanged,
    TaskWorkerReleased,
)
from xenon.core.events import EventBus
from xenon.core.remote_media import RemoteMediaInfo
from xenon.core.tasks import TaskManager, TaskStatus
from xenon.services.remote_extraction import (
    RemoteExtractionService,
)


class RemoteExtractionController(QObject):
    """Manages the current remote media extraction request."""

    changed = Signal()

    def __init__(
        self,
        event_bus: EventBus,
        task_manager: TaskManager,
        extraction_service: RemoteExtractionService,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)

        self._task_manager = task_manager
        self._extraction_service = extraction_service

        self._url: str | None = None
        self._media_info: RemoteMediaInfo | None = None
        self._error: str | None = None

        self._active_task_id: str | None = None
        self._owned_task_ids: set[str] = set()

        self._starting = False
        self._disposed = False

        self._subscriptions = (
            event_bus.subscribe(
                TaskFinished,
                self._on_task_finished,
            ),
            event_bus.subscribe(
                TaskStateChanged,
                self._on_task_state_changed,
            ),
            event_bus.subscribe(
                TaskWorkerReleased,
                self._on_worker_released,
            ),
        )

    @property
    def url(self) -> str | None:
        return self._url

    @property
    def media_info(self) -> RemoteMediaInfo | None:
        return self._media_info

    @property
    def error(self) -> str | None:
        return self._error

    @property
    def active_task_id(self) -> str | None:
        return self._active_task_id

    @property
    def is_extracting(self) -> bool:
        return (
            self._starting
            or self._active_task_id is not None
        )

    @property
    def is_cancelling(self) -> bool:
        if self._active_task_id is None:
            return False

        task = self._task_manager.get(
            self._active_task_id
        )

        return (
            task is not None
            and task.status == TaskStatus.CANCELLING
        )

    @property
    def is_ready(self) -> bool:
        return (
            not self.is_extracting
            and self._media_info is not None
        )

    def start(self, url: str) -> None:
        """Start extraction, superseding the previous request."""

        if self._disposed or self._starting:
            return

        self._starting = True

        try:
            self._invalidate()

            self._url = url

            task = self._extraction_service.submit(url)

            self._owned_task_ids.add(task.id)
            self._active_task_id = task.id

        except Exception as error:
            self._error = (
                str(error)
                or type(error).__name__
            )

        finally:
            self._starting = False

        self.changed.emit()

    def retry(self) -> None:
        """Retry the current URL."""

        if (
            self._disposed
            or self.is_extracting
            or self._url is None
        ):
            return

        self.start(self._url)

    def cancel(self) -> None:
        """Request cancellation of the current extraction."""

        if self._disposed:
            return

        self._cancel_task(self._active_task_id)

    def clear(self) -> None:
        """Invalidate the current selection and extraction."""

        if self._disposed or self._starting:
            return

        self._url = None
        self._invalidate()

        self.changed.emit()

    def _invalidate(self) -> None:
        task_id = self._active_task_id

        self._active_task_id = None
        self._media_info = None
        self._error = None

        self._cancel_task(task_id)

    def _cancel_task(
        self,
        task_id: str | None,
    ) -> None:
        if task_id is None:
            return

        task = self._task_manager.get(task_id)

        if (
            task is not None
            and task.status == TaskStatus.RUNNING
        ):
            self._task_manager.request_cancellation(
                task_id
            )

    def _on_task_finished(
        self,
        event: TaskFinished,
    ) -> None:
        if (
            self._disposed
            or event.task_id != self._active_task_id
        ):
            return

        task = self._task_manager.get(event.task_id)

        self._active_task_id = None
        self._media_info = None
        self._error = None

        if task is None:
            self._error = (
                "Extraction result is unavailable."
            )

        elif task.status == TaskStatus.COMPLETED:
            if isinstance(task.result, RemoteMediaInfo):
                self._media_info = task.result

            else:
                self._error = (
                    "Extraction returned an invalid result."
                )

        elif task.status == TaskStatus.CANCELLED:
            self._error = "Extraction cancelled."

        elif task.status == TaskStatus.FAILED:
            self._error = (
                task.error or "Extraction failed."
            )

        else:
            self._error = (
                "Unexpected extraction state."
            )

        self.changed.emit()

    def _on_task_state_changed(
        self,
        event: TaskStateChanged,
    ) -> None:
        if (
            self._disposed
            or event.task_id != self._active_task_id
        ):
            return

        if event.current_status == "CANCELLING":
            self.changed.emit()

    def _on_worker_released(
        self,
        event: TaskWorkerReleased,
    ) -> None:
        if event.task_id not in self._owned_task_ids:
            return

        if self._task_manager.can_remove(event.task_id):
            self._task_manager.remove(event.task_id)

        self._owned_task_ids.discard(event.task_id)

        if self._disposed:
            self._release_subscriptions_if_idle()

    def _release_subscriptions_if_idle(self) -> None:
        if self._owned_task_ids:
            return

        for subscription in self._subscriptions:
            subscription.cancel()

        self._subscriptions = ()

    def dispose(self) -> None:
        """Cancel extraction and release external subscriptions."""

        if self._disposed:
            return

        self._disposed = True
        self._url = None

        self._invalidate()

        for task_id in tuple(self._owned_task_ids):
            self._cancel_task(task_id)

        self._release_subscriptions_if_idle()