"""Tests for the media inspection page."""

from pathlib import Path
from unittest.mock import Mock

import pytest
import warnings
import json

from PySide6.QtCore import QMimeData, QPoint, QPointF, Qt, QUrl
from PySide6.QtGui import (
    QDragEnterEvent,
    QDragLeaveEvent,
    QDropEvent,
)

from xenon.core.events import EventBus
from xenon.core.media import MediaFormat, MediaInfo
from xenon.core.tasks import Task, TaskManager
from xenon.gui.pages.inspect import InspectPage
from xenon.services.media_probe import MediaProbeService


@pytest.fixture
def inspection(qt_app):
    event_bus = EventBus()
    manager = TaskManager(event_bus)

    service = Mock(spec=MediaProbeService)

    def submit(path):
        task = Task(name=f"Inspect {path.name}")

        manager.register(task)
        manager.start(task.id)

        return task

    service.submit.side_effect = submit

    page = InspectPage(
        event_bus=event_bus,
        task_manager=manager,
        media_probe_service=service,
    )

    yield page, manager, service

    page.dispose()
    page.close()
    page.deleteLater()

    manager.shutdown()


def begin_inspection(page, manager):
    page.select_file(Path("example.mkv"))
    page.start_inspection()

    return manager.get(page._active_task_id)


def make_media():
    return MediaInfo(
        format=MediaFormat(
            filename="example.mkv",
            format_name="matroska",
        ),
        streams=(),
    )


def test_initial_state(inspection):
    page, _, _ = inspection

    assert page.selected_path is None
    assert not page.is_inspecting
    assert page._browse_button.isEnabled()
    assert not page._inspect_button.isEnabled()
    assert not page._cancel_button.isEnabled()


def test_select_file(inspection):
    page, _, _ = inspection

    path = Path("example.mkv")

    page.select_file(path)

    assert page.selected_path == path
    assert page._path_field.text() == str(path)
    assert page._inspect_button.isEnabled()


def test_inspection_requires_file(inspection):
    page, _, service = inspection

    page.start_inspection()

    service.submit.assert_not_called()


def test_start_inspection(inspection):
    page, manager, service = inspection

    task = begin_inspection(page, manager)

    service.submit.assert_called_once_with(
        Path("example.mkv")
    )

    assert task is not None
    assert page.is_inspecting
    assert not page._browse_button.isEnabled()
    assert not page._inspect_button.isEnabled()
    assert page._cancel_button.isEnabled()
    assert not page._progress_bar.isHidden()


def test_duplicate_inspection_is_prevented(inspection):
    page, manager, service = inspection

    begin_inspection(page, manager)

    page.start_inspection()

    assert service.submit.call_count == 1


def test_file_cannot_change_during_inspection(inspection):
    page, manager, _ = inspection

    begin_inspection(page, manager)

    page.select_file(Path("another.mkv"))

    assert page.selected_path == Path("example.mkv")


def test_successful_inspection(inspection):
    page, manager, _ = inspection

    task = begin_inspection(page, manager)

    task.result = make_media()

    manager.complete(task.id)

    assert not page.is_inspecting
    assert page._details.topLevelItemCount() == 1

    assert page._message_label.text() == (
        "inspection complete"
    )

    assert page._browse_button.isEnabled()
    assert page._inspect_button.isEnabled()
    assert not page._cancel_button.isEnabled()
    assert page._progress_bar.isHidden()


def test_failed_inspection(inspection):
    page, manager, _ = inspection

    task = begin_inspection(page, manager)

    manager.fail(task.id, "invalid media")

    assert not page.is_inspecting
    assert page._message_label.text() == "invalid media"
    assert page._message_label.property("error") is True
    assert page._details.topLevelItemCount() == 0


def test_cancel_inspection(inspection):
    page, manager, _ = inspection

    task = begin_inspection(page, manager)

    page.cancel_inspection()

    assert page.is_inspecting
    assert not page._cancel_button.isEnabled()

    assert page._message_label.text() == (
        "cancelling inspection..."
    )

    manager.mark_cancelled(task.id)

    assert not page.is_inspecting

    assert page._message_label.text() == (
        "inspection cancelled"
    )


def test_unrelated_task_is_ignored(inspection):
    page, manager, _ = inspection

    active_task = begin_inspection(page, manager)

    unrelated = Task(name="unrelated")

    manager.register(unrelated)
    manager.start(unrelated.id)
    manager.complete(unrelated.id)

    assert page.is_inspecting
    assert page._active_task_id == active_task.id


def test_invalid_result(inspection):
    page, manager, _ = inspection

    task = begin_inspection(page, manager)

    task.result = "unexpected result"

    manager.complete(task.id)

    assert not page.is_inspecting
    assert page._message_label.property("error") is True
    assert page._details.topLevelItemCount() == 0


def test_selecting_new_file_clears_results(inspection):
    page, manager, _ = inspection

    task = begin_inspection(page, manager)

    task.result = make_media()

    manager.complete(task.id)

    page.select_file(Path("another.mkv"))

    assert page._details.topLevelItemCount() == 0
    assert page.selected_path == Path("another.mkv")


def test_submission_failure(inspection):
    page, _, service = inspection

    service.submit.side_effect = RuntimeError(
        "submission failed"
    )

    page.select_file(Path("example.mkv"))
    page.start_inspection()

    assert not page.is_inspecting
    assert page._inspect_button.isEnabled()
    assert page._message_label.property("error") is True

    assert "submission failed" in (
        page._message_label.text()
    )


def test_dispose(inspection):
    page, _, _ = inspection

    page.dispose()

    assert all(
        not subscription.active
        for subscription in page._subscriptions
    )


def test_export_initially_disabled(inspection):
    page, _, _ = inspection

    assert not page._export_button.isEnabled()


def test_export_enabled_after_completion(inspection):
    page, manager, _ = inspection

    task = begin_inspection(page, manager)
    task.result = make_media()

    manager.complete(task.id)

    assert page._export_button.isEnabled()


def test_export_disabled_after_file_change(inspection):
    page, manager, _ = inspection

    task = begin_inspection(page, manager)
    task.result = make_media()

    manager.complete(task.id)

    page.select_file(Path("another.mkv"))

    assert not page._export_button.isEnabled()


def test_export_json(inspection, tmp_path):
    page, manager, _ = inspection

    task = begin_inspection(page, manager)
    task.result = make_media()

    manager.complete(task.id)

    destination = tmp_path / "inspection.json"

    page.export_results(destination)

    data = json.loads(
        destination.read_text(encoding="utf-8")
    )

    assert data["format"]["filename"] == "example.mkv"


def test_export_text(inspection, tmp_path):
    page, manager, _ = inspection

    task = begin_inspection(page, manager)
    task.result = make_media()

    manager.complete(task.id)

    destination = tmp_path / "inspection.txt"

    page.export_results(destination)

    text = destination.read_text(encoding="utf-8")

    assert "container" in text
    assert "file: example.mkv" in text


def test_export_without_results(inspection, tmp_path):
    page, _, _ = inspection

    with pytest.raises(RuntimeError):
        page.export_results(
            tmp_path / "inspection.json"
        )


def test_export_unsupported_format(inspection, tmp_path):
    page, manager, _ = inspection

    task = begin_inspection(page, manager)
    task.result = make_media()

    manager.complete(task.id)

    with pytest.raises(ValueError):
        page.export_results(
            tmp_path / "inspection.xml"
        )


def test_export_cannot_overwrite_source(
    inspection,
    tmp_path,
):
    page, manager, _ = inspection

    source = tmp_path / "example.json"
    source.write_text("original", encoding="utf-8")

    page.select_file(source)
    page.start_inspection()

    task = manager.get(page._active_task_id)
    task.result = make_media()

    manager.complete(task.id)

    with pytest.raises(ValueError):
        page.export_results(source)

    assert source.read_text(encoding="utf-8") == "original"


def test_drop_local_file(inspection, tmp_path):
    page, _, _ = inspection

    path = tmp_path / "example.mkv"
    path.touch()

    mime_data = QMimeData()

    mime_data.setUrls([
        QUrl.fromLocalFile(str(path))
    ])

    assert page._get_dropped_file(mime_data) == path


def test_drop_directory(inspection, tmp_path):
    page, _, _ = inspection

    mime_data = QMimeData()

    mime_data.setUrls([
        QUrl.fromLocalFile(str(tmp_path))
    ])

    assert page._get_dropped_file(mime_data) is None


def test_drop_remote_url(inspection):
    page, _, _ = inspection

    mime_data = QMimeData()

    mime_data.setUrls([
        QUrl("https://example.com/video.mp4")
    ])

    assert page._get_dropped_file(mime_data) is None


def test_drop_multiple_files(inspection, tmp_path):
    page, _, _ = inspection

    first = tmp_path / "first.mkv"
    second = tmp_path / "second.mkv"

    first.touch()
    second.touch()

    mime_data = QMimeData()

    mime_data.setUrls([
        QUrl.fromLocalFile(str(first)),
        QUrl.fromLocalFile(str(second)),
    ])

    assert page._get_dropped_file(mime_data) is None


def test_drop_plain_text(inspection):
    page, _, _ = inspection

    mime_data = QMimeData()
    mime_data.setText("example.mkv")

    assert page._get_dropped_file(mime_data) is None


def test_drop_nonexistent_file(inspection, tmp_path):
    page, _, _ = inspection

    mime_data = QMimeData()

    mime_data.setUrls([
        QUrl.fromLocalFile(
            str(tmp_path / "missing.mkv")
        )
    ])

    assert page._get_dropped_file(mime_data) is None


def make_drop_mime(path):
    mime_data = QMimeData()

    mime_data.setUrls([
        QUrl.fromLocalFile(str(path))
    ])

    return mime_data


def make_drag_event(mime_data):
    with warnings.catch_warnings():
        warnings.filterwarnings(
            "ignore",
            message=r".*QDragEnterEvent\.QDragEnterEvent.*",
            category=DeprecationWarning,
        )

        return QDragEnterEvent(
            QPoint(10, 10),
            Qt.DropAction.CopyAction,
            mime_data,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
        )


def test_valid_drag_activates_overlay(
    inspection,
    tmp_path,
):
    page, _, _ = inspection

    path = tmp_path / "example.mkv"
    path.touch()

    mime_data = make_drop_mime(path)
    event = make_drag_event(mime_data)

    page.dragEnterEvent(event)

    assert event.isAccepted()
    assert not page._drop_overlay.isHidden()


def test_invalid_drag_does_not_activate_overlay(
    inspection,
):
    page, _, _ = inspection

    mime_data = QMimeData()
    mime_data.setText("invalid")

    event = make_drag_event(mime_data)

    page.dragEnterEvent(event)

    assert not event.isAccepted()
    assert page._drop_overlay.isHidden()


def test_drag_leave_hides_overlay(inspection):
    page, _, _ = inspection

    page._drop_overlay.activate()

    page.dragLeaveEvent(QDragLeaveEvent())

    assert page._drop_overlay.isHidden()


def test_drop_hides_overlay_and_selects_file(
    inspection,
    tmp_path,
):
    page, _, _ = inspection

    path = tmp_path / "example.mkv"
    path.touch()

    mime_data = make_drop_mime(path)

    page._drop_overlay.activate()

    event = QDropEvent(
        QPointF(10, 10),
        Qt.DropAction.CopyAction,
        mime_data,
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier,
    )

    page.dropEvent(event)

    assert event.isAccepted()
    assert page._drop_overlay.isHidden()
    assert page.selected_path == path


def test_busy_page_rejects_drag(
    inspection,
    tmp_path,
):
    page, manager, _ = inspection

    begin_inspection(page, manager)

    path = tmp_path / "example.mkv"
    path.touch()

    mime_data = make_drop_mime(path)
    event = make_drag_event(mime_data)

    page.dragEnterEvent(event)

    assert not event.isAccepted()
    assert page._drop_overlay.isHidden()


def test_external_cancellation_updates_inspector(
    inspection,
):
    page, manager, _ = inspection

    task = begin_inspection(page, manager)

    manager.request_cancellation(task.id)

    assert page.is_inspecting
    assert not page._cancel_button.isEnabled()

    assert page._message_label.text() == (
        "cancelling inspection..."
    )


def test_unrelated_cancellation_is_ignored(
    inspection,
):
    page, manager, _ = inspection

    begin_inspection(page, manager)

    unrelated = Task(name="unrelated")

    manager.register(unrelated)
    manager.start(unrelated.id)
    manager.request_cancellation(unrelated.id)

    assert page._cancel_button.isEnabled()

    assert page._message_label.text() == (
        "inspecting media..."
    )