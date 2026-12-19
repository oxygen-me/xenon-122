
import pytest

from xenon.core.tasks import Task, TaskStatus


def test_task_initial_state() -> None:
    task = Task(name="Media conversion")

    assert task.status == TaskStatus.PENDING
    assert task.progress is None
    assert task.error is None
    assert task.started_at is None
    assert task.finished_at is None
    assert not task.is_finished


def test_task_ids_are_unique() -> None:
    first = Task(name="First")
    second = Task(name="Second")

    assert first.id != second.id


def test_task_can_start() -> None:
    task = Task(name="Media conversion")

    task.start()

    assert task.status == TaskStatus.RUNNING
    assert task.started_at is not None


def test_task_can_report_progress() -> None:
    task = Task(name="Media conversion")
    task.start()

    task.set_progress(45.5)

    assert task.progress == 45.5


@pytest.mark.parametrize("percentage", [-1, 101])
def test_invalid_progress_is_rejected(percentage: float) -> None:
    task = Task(name="Media conversion")
    task.start()

    with pytest.raises(ValueError):
        task.set_progress(percentage)


def test_task_can_complete() -> None:
    task = Task(name="Media conversion")
    task.start()
    task.complete()

    assert task.status == TaskStatus.COMPLETED
    assert task.progress == 100.0
    assert task.finished_at is not None
    assert task.is_finished


def test_task_can_fail() -> None:
    task = Task(name="Media conversion")
    task.start()
    task.fail("FFmpeg exited unexpectedly.")

    assert task.status == TaskStatus.FAILED
    assert task.error == "FFmpeg exited unexpectedly."
    assert task.finished_at is not None
    assert task.is_finished


def test_pending_task_can_be_cancelled() -> None:
    task = Task(name="Media conversion")

    task.request_cancellation()

    assert task.status == TaskStatus.CANCELLED
    assert task.finished_at is not None
    assert task.is_finished


def test_running_task_can_be_cancelled() -> None:
    task = Task(name="Media conversion")
    task.start()

    task.request_cancellation()

    assert task.status == TaskStatus.CANCELLING
    assert not task.is_finished

    task.mark_cancelled()

    assert task.status == TaskStatus.CANCELLED
    assert task.is_finished


def test_cancelling_task_can_complete() -> None:
    task = Task(name="Media conversion")
    task.start()
    task.request_cancellation()
    task.complete()

    assert task.status == TaskStatus.COMPLETED
    assert task.is_finished


def test_terminal_task_cannot_be_restarted() -> None:
    task = Task(name="Media conversion")
    task.start()
    task.complete()

    with pytest.raises(RuntimeError):
        task.start()


def test_task_cannot_fail_without_message() -> None:
    task = Task(name="Media conversion")
    task.start()

    with pytest.raises(ValueError):
        task.fail("")
