"""Tests for conversion workspace execution."""

from unittest.mock import Mock

import pytest
from dataclasses import replace

from PySide6.QtCore import QMimeData, QUrl, QProcess
from PySide6.QtWidgets import QFileDialog, QApplication
from PySide6.QtGui import QDesktopServices

from xenon.core.capability_availability import (
    FFmpegCapabilityAvailability,
)
from xenon.core.conversion import (
    ConversionResult,
    StreamMode,
)
from xenon.core.event_types import (
    FFmpegCapabilitiesChanged,
)
from xenon.core.events import EventBus
from xenon.core.ffmpeg_capabilities import (
    FFmpegCapabilities,
    FormatCapability,
)
from xenon.core.tasks import (
    Task,
    TaskManager,
    TaskStatus,
)
from xenon.core.tool_availability import (
    ToolAvailabilityStatus,
)
from xenon.gui.pages.convert import ConvertPage
from xenon.services.conversion import ConversionService
from xenon.services.ffmpeg_capabilities import (
    FFmpegCapabilityService,
)
from xenon.tools.ffmpeg_locator import (
    FFmpegInstallation,
)


@pytest.fixture
def input_path(tmp_path):
    path = tmp_path / "input.mkv"

    path.write_bytes(b"input media")

    return path


@pytest.fixture
def execution(qt_app):
    event_bus = EventBus()

    manager = TaskManager(event_bus)

    service = Mock(spec=ConversionService)

    def submit(request):
        task = Task(
            name=f"Convert {request.input_path.name}"
        )

        manager.register(task)
        manager.start(task.id)

        return task

    service.submit.side_effect = submit

    page = ConvertPage(
        event_bus=event_bus,
        task_manager=manager,
        conversion_service=service,
    )

    yield page, manager, service

    page.dispose()
    page.close()
    page.deleteLater()

    manager.shutdown()


def begin_conversion(
    page,
    manager,
    input_path,
):
    page.select_file(input_path)
    page.start_conversion()

    task = manager.get(page._active_task_id)

    assert task is not None

    return task


def make_result(page):
    assert page.input_path is not None
    assert page.output_path is not None

    return ConversionResult(
        input_path=page.input_path,
        output_path=page.output_path,
        output_size=4_096,
        elapsed_time=2.5,
    )


def complete_conversion(page, manager, task):
    result = make_result(page)

    task.result = result

    manager.complete(task.id)

    return result


def make_drop_event(path):
    mime_data = QMimeData()

    mime_data.setUrls([
        QUrl.fromLocalFile(str(path))
    ])

    event = Mock()
    event.mimeData.return_value = mime_data

    return event


def test_initial_execution_state(execution):
    page, _, _ = execution

    assert not page.is_converting
    assert not page.is_busy
    assert page.conversion_result is None

    assert not page._convert_button.isEnabled()
    assert not page._cancel_button.isEnabled()

    assert page._progress_bar.isHidden()
    assert page._result_label.isHidden()


def test_valid_configuration_enables_conversion(
    execution,
    input_path,
):
    page, _, _ = execution

    page.select_file(input_path)

    assert page._convert_button.isEnabled()


def test_invalid_configuration_disables_conversion(
    execution,
    input_path,
):
    page, _, _ = execution

    page.select_file(input_path)

    page._video_panel.set_mode(StreamMode.DISCARD)
    page._audio_panel.set_mode(StreamMode.DISCARD)
    page._subtitle_panel.set_mode(StreamMode.DISCARD)

    assert not page._convert_button.isEnabled()


def test_corrected_configuration_enables_conversion(
    execution,
    input_path,
):
    page, _, _ = execution

    page.select_file(input_path)

    page._video_panel.set_mode(StreamMode.DISCARD)
    page._audio_panel.set_mode(StreamMode.DISCARD)
    page._subtitle_panel.set_mode(StreamMode.DISCARD)

    page._audio_panel.set_mode(StreamMode.COPY)

    assert page._convert_button.isEnabled()


def test_conversion_requires_input(execution):
    page, _, service = execution

    page.start_conversion()

    service.submit.assert_not_called()

    assert not page.is_busy


def test_start_conversion(
    execution,
    input_path,
):
    page, manager, service = execution

    page.select_file(input_path)

    expected = page.build_request()

    page.start_conversion()

    service.submit.assert_called_once_with(
        expected
    )

    assert page.is_converting

    task = manager.get(page._active_task_id)

    assert task is not None
    assert task.status == TaskStatus.RUNNING


def test_duplicate_conversion_prevented(
    execution,
    input_path,
):
    page, manager, service = execution

    begin_conversion(
        page,
        manager,
        input_path,
    )

    page.start_conversion()

    assert service.submit.call_count == 1


def test_submission_failure(
    execution,
    input_path,
):
    page, _, service = execution

    service.submit.side_effect = RuntimeError(
        "submission failed"
    )

    page.select_file(input_path)
    page.start_conversion()

    assert not page.is_busy
    assert page._convert_button.isEnabled()

    assert page._message_label.property("error") is True

    assert "submission failed" in (
        page._message_label.text()
    )


def test_submission_does_not_create_output(
    execution,
    input_path,
):
    page, manager, _ = execution

    begin_conversion(
        page,
        manager,
        input_path,
    )

    assert page.output_path is not None
    assert not page.output_path.exists()


def test_new_destination_does_not_prompt(
    execution,
    input_path,
    monkeypatch,
):
    page, manager, service = execution

    confirm = Mock()

    monkeypatch.setattr(
        page,
        "_confirm_overwrite",
        confirm,
    )

    begin_conversion(
        page,
        manager,
        input_path,
    )

    confirm.assert_not_called()

    request = service.submit.call_args.args[0]

    assert not request.overwrite


def test_existing_destination_requires_confirmation(
    execution,
    input_path,
    tmp_path,
    monkeypatch,
):
    page, _, service = execution

    page.select_file(input_path)

    destination = tmp_path / "existing.mp4"
    destination.write_bytes(b"original")

    page.set_output_path(destination)

    confirm = Mock(return_value=False)

    monkeypatch.setattr(
        page,
        "_confirm_overwrite",
        confirm,
    )

    page.start_conversion()

    confirm.assert_called_once_with(destination)
    service.submit.assert_not_called()

    assert destination.read_bytes() == b"original"

    assert not page.is_busy
    assert page._convert_button.isEnabled()


def test_confirmed_overwrite(
    execution,
    input_path,
    tmp_path,
    monkeypatch,
):
    page, _, service = execution

    page.select_file(input_path)

    destination = tmp_path / "existing.mp4"
    destination.write_bytes(b"original")

    page.set_output_path(destination)

    monkeypatch.setattr(
        page,
        "_confirm_overwrite",
        Mock(return_value=True),
    )

    page.start_conversion()

    request = service.submit.call_args.args[0]

    assert request.overwrite
    assert request.output_path == destination

    assert destination.read_bytes() == b"original"


def test_overwrite_permission_not_persistent(
    execution,
    input_path,
    tmp_path,
    monkeypatch,
):
    page, manager, service = execution

    page.select_file(input_path)

    destination = tmp_path / "existing.mp4"
    destination.write_bytes(b"original")

    page.set_output_path(destination)

    confirm = Mock(
        side_effect=[True, False]
    )

    monkeypatch.setattr(
        page,
        "_confirm_overwrite",
        confirm,
    )

    page.start_conversion()

    task = manager.get(page._active_task_id)

    assert task is not None

    complete_conversion(page, manager, task)

    page.start_conversion()

    assert confirm.call_count == 2
    assert service.submit.call_count == 1


def test_overwrite_dialog_prevents_reentrant_submission(
    execution,
    input_path,
    tmp_path,
    monkeypatch,
):
    page, _, service = execution

    page.select_file(input_path)

    destination = tmp_path / "existing.mp4"
    destination.write_bytes(b"original")

    page.set_output_path(destination)

    def confirm(path):
        assert page.is_busy

        page.start_conversion()

        service.submit.assert_not_called()

        return True

    monkeypatch.setattr(
        page,
        "_confirm_overwrite",
        confirm,
    )

    page.start_conversion()

    service.submit.assert_called_once()


def test_destination_becomes_directory(
    execution,
    input_path,
):
    page, _, service = execution

    page.select_file(input_path)

    assert page.output_path is not None

    page.output_path.mkdir()

    page.start_conversion()

    service.submit.assert_not_called()

    assert page._message_label.property("error") is True

    assert not page.is_busy


def test_configuration_locked_during_conversion(
    execution,
    input_path,
):
    page, manager, _ = execution

    begin_conversion(
        page,
        manager,
        input_path,
    )

    for control in (
        page._input_browse_button,
        page._container_combo,
        page._output_browse_button,
        page._reset_output_button,
        page._video_panel,
        page._audio_panel,
        page._subtitle_panel,
        page._preserve_metadata,
        page._convert_button,
        page._capability_refresh_button,
    ):
        assert not control.isEnabled()

    assert page._cancel_button.isEnabled()
    assert not page.acceptDrops()


def test_input_cannot_change_during_conversion(
    execution,
    input_path,
    tmp_path,
):
    page, manager, _ = execution

    begin_conversion(
        page,
        manager,
        input_path,
    )

    another = tmp_path / "another.mkv"
    another.write_bytes(b"another")

    page.select_file(another)

    assert page.input_path == input_path


def test_output_cannot_change_during_conversion(
    execution,
    input_path,
    tmp_path,
):
    page, manager, _ = execution

    begin_conversion(
        page,
        manager,
        input_path,
    )

    original = page.output_path

    page.set_output_path(
        tmp_path / "another.mp4"
    )

    assert page.output_path == original


def test_output_cannot_reset_during_conversion(
    execution,
    input_path,
    tmp_path,
):
    page, _, _ = execution

    page.select_file(input_path)

    destination = tmp_path / "custom.mp4"

    page.set_output_path(destination)
    page.start_conversion()
    page.reset_output_path()

    assert page.output_path == destination
    assert page.output_is_custom


def test_drop_ignored_during_conversion(
    execution,
    input_path,
    tmp_path,
):
    page, manager, _ = execution

    begin_conversion(
        page,
        manager,
        input_path,
    )

    another = tmp_path / "another.mkv"
    another.write_bytes(b"another")

    event = make_drop_event(another)

    page.dropEvent(event)

    event.ignore.assert_called_once()

    assert page.input_path == input_path


def test_browse_ignored_during_conversion(
    execution,
    input_path,
    monkeypatch,
):
    page, manager, _ = execution

    begin_conversion(
        page,
        manager,
        input_path,
    )

    open_dialog = Mock()
    save_dialog = Mock()

    monkeypatch.setattr(
        QFileDialog,
        "getOpenFileName",
        open_dialog,
    )

    monkeypatch.setattr(
        QFileDialog,
        "getSaveFileName",
        save_dialog,
    )

    page._browse_input()
    page._browse_output()

    open_dialog.assert_not_called()
    save_dialog.assert_not_called()


def test_initial_progress_indeterminate(
    execution,
    input_path,
):
    page, manager, _ = execution

    begin_conversion(
        page,
        manager,
        input_path,
    )

    assert not page._progress_bar.isHidden()

    assert page._progress_bar.minimum() == 0
    assert page._progress_bar.maximum() == 0

    assert not page._progress_bar.isTextVisible()


def test_progress_becomes_determinate(
    execution,
    input_path,
):
    page, manager, _ = execution

    task = begin_conversion(
        page,
        manager,
        input_path,
    )

    manager.set_progress(task.id, 25.5)

    assert page._progress_bar.maximum() == 1_000
    assert page._progress_bar.value() == 255

    assert page._progress_bar.format() == "25.5%"
    assert page._progress_bar.isTextVisible()


def test_progress_updates(
    execution,
    input_path,
):
    page, manager, _ = execution

    task = begin_conversion(
        page,
        manager,
        input_path,
    )

    manager.set_progress(task.id, 10)
    manager.set_progress(task.id, 75)

    assert page._progress_bar.value() == 750
    assert page._progress_bar.format() == "75.0%"


def test_unrelated_progress_ignored(
    execution,
    input_path,
):
    page, manager, _ = execution

    task = begin_conversion(
        page,
        manager,
        input_path,
    )

    manager.set_progress(task.id, 20)

    unrelated = Task(name="unrelated")

    manager.register(unrelated)
    manager.start(unrelated.id)

    manager.set_progress(unrelated.id, 90)

    assert page._progress_bar.value() == 200


def test_progress_hidden_after_completion(
    execution,
    input_path,
):
    page, manager, _ = execution

    task = begin_conversion(
        page,
        manager,
        input_path,
    )

    complete_conversion(page, manager, task)

    assert page._progress_bar.isHidden()


def test_cancel_conversion(
    execution,
    input_path,
):
    page, manager, _ = execution

    task = begin_conversion(
        page,
        manager,
        input_path,
    )

    page.cancel_conversion()

    assert task.status == TaskStatus.CANCELLING

    assert page.is_converting
    assert not page._cancel_button.isEnabled()

    assert page._message_label.text() == (
        "cancelling conversion..."
    )


def test_cancelled_conversion_unlocks_configuration(
    execution,
    input_path,
):
    page, manager, _ = execution

    task = begin_conversion(
        page,
        manager,
        input_path,
    )

    page.cancel_conversion()

    manager.mark_cancelled(task.id)

    assert not page.is_busy

    assert page._convert_button.isEnabled()
    assert page._input_browse_button.isEnabled()
    assert page._video_panel.isEnabled()

    assert page._progress_bar.isHidden()
    assert page.conversion_result is None

    assert page._message_label.text() == (
        "conversion cancelled"
    )


def test_external_cancellation_updates_page(
    execution,
    input_path,
):
    page, manager, _ = execution

    task = begin_conversion(
        page,
        manager,
        input_path,
    )

    manager.request_cancellation(task.id)

    assert not page._cancel_button.isEnabled()

    assert page._message_label.text() == (
        "cancelling conversion..."
    )


def test_cancel_without_active_conversion(execution):
    page, _, _ = execution

    page.cancel_conversion()

    assert not page.is_busy


def test_cancellation_does_not_unlock_early(
    execution,
    input_path,
):
    page, manager, _ = execution

    begin_conversion(
        page,
        manager,
        input_path,
    )

    page.cancel_conversion()

    assert page.is_busy
    assert not page._input_browse_button.isEnabled()
    assert not page._convert_button.isEnabled()

    assert not page._progress_bar.isHidden()


def test_successful_conversion(
    execution,
    input_path,
):
    page, manager, _ = execution

    task = begin_conversion(
        page,
        manager,
        input_path,
    )

    result = complete_conversion(
        page,
        manager,
        task,
    )

    assert not page.is_busy

    assert page.conversion_result == result

    assert page._message_label.text() == (
        "conversion complete"
    )

    assert page._convert_button.isEnabled()
    assert not page._cancel_button.isEnabled()

    assert not page._result_label.isHidden()


def test_result_summary(
    execution,
    input_path,
):
    page, manager, _ = execution

    task = begin_conversion(
        page,
        manager,
        input_path,
    )

    result = complete_conversion(
        page,
        manager,
        task,
    )

    summary = page._result_label.text()

    assert str(result.output_path) in summary
    assert "4.00 KiB" in summary
    assert "2.50 s" in summary

def test_failed_conversion(
    execution,
    input_path,
):
    page, manager, _ = execution

    task = begin_conversion(
        page,
        manager,
        input_path,
    )

    manager.fail(
        task.id,
        "conversion failed",
    )

    assert not page.is_busy
    assert page.conversion_result is None

    assert page._result_label.isHidden()
    assert page._progress_bar.isHidden()

    assert page._message_label.property("error") is True

    assert page._message_label.text() == (
        "conversion failed"
    )


def test_invalid_conversion_result(
    execution,
    input_path,
):
    page, manager, _ = execution

    task = begin_conversion(
        page,
        manager,
        input_path,
    )

    task.result = "unexpected result"

    manager.complete(task.id)

    assert not page.is_busy
    assert page.conversion_result is None

    assert page._message_label.property("error") is True


def test_new_input_clears_result(
    execution,
    input_path,
    tmp_path,
):
    page, manager, _ = execution

    task = begin_conversion(
        page,
        manager,
        input_path,
    )

    complete_conversion(page, manager, task)

    another = tmp_path / "another.mkv"
    another.write_bytes(b"another")

    page.select_file(another)

    assert page.conversion_result is None
    assert page._result_label.isHidden()


def test_configuration_change_clears_result(
    execution,
    input_path,
):
    page, manager, _ = execution

    task = begin_conversion(
        page,
        manager,
        input_path,
    )

    complete_conversion(page, manager, task)

    page._preserve_metadata.setChecked(False)

    assert page.conversion_result is None
    assert page._result_label.isHidden()


def test_new_conversion_clears_previous_result(
    execution,
    input_path,
):
    page, manager, _ = execution

    task = begin_conversion(
        page,
        manager,
        input_path,
    )

    complete_conversion(page, manager, task)

    page.start_conversion()

    assert page.is_converting

    assert page.conversion_result is None
    assert page._result_label.isHidden()


def test_unrelated_completion_ignored(
    execution,
    input_path,
):
    page, manager, _ = execution

    task = begin_conversion(
        page,
        manager,
        input_path,
    )

    unrelated = Task(name="unrelated")

    manager.register(unrelated)
    manager.start(unrelated.id)
    manager.complete(unrelated.id)

    assert page.is_converting
    assert page._active_task_id == task.id


def test_completion_after_cancellation_request(
    execution,
    input_path,
):
    page, manager, _ = execution

    task = begin_conversion(
        page,
        manager,
        input_path,
    )

    page.cancel_conversion()

    result = complete_conversion(
        page,
        manager,
        task,
    )

    assert not page.is_busy
    assert page.conversion_result == result

    assert page._message_label.text() == (
        "conversion complete"
    )


@pytest.fixture
def capability_execution(qt_app, tmp_path):
    event_bus = EventBus()

    manager = TaskManager(event_bus)

    conversion_service = Mock(
        spec=ConversionService
    )

    capability_service = Mock(
        spec=FFmpegCapabilityService
    )

    installation = FFmpegInstallation(
        directory=tmp_path,
        ffmpeg_path=tmp_path / "ffmpeg.exe",
        ffprobe_path=tmp_path / "ffprobe.exe",
        source="path",
    )

    capabilities = FFmpegCapabilities(
        muxers=(
            FormatCapability(
                names=("mp4",),
                description="MP4",
            ),
        ),
    )

    capability_service.availability = (
        FFmpegCapabilityAvailability(
            status=ToolAvailabilityStatus.AVAILABLE,
            installation=installation,
            capabilities=capabilities,
        )
    )

    def submit(request):
        task = Task(name="conversion")

        manager.register(task)
        manager.start(task.id)

        return task

    conversion_service.submit.side_effect = submit

    page = ConvertPage(
        event_bus=event_bus,
        task_manager=manager,
        conversion_service=conversion_service,
        capability_service=capability_service,
    )

    yield (
        page,
        manager,
        conversion_service,
        capability_service,
        event_bus,
    )

    page.dispose()
    page.close()
    page.deleteLater()

    manager.shutdown()


def test_unavailable_capabilities_disable_conversion(
    capability_execution,
    input_path,
):
    (
        page,
        _,
        _,
        capability_service,
        event_bus,
    ) = capability_execution

    page.select_file(input_path)

    assert page._convert_button.isEnabled()

    capability_service.availability = (
        FFmpegCapabilityAvailability(
            status=ToolAvailabilityStatus.UNAVAILABLE,
        )
    )

    event_bus.publish(
        FFmpegCapabilitiesChanged()
    )

    assert not page._convert_button.isEnabled()


def test_capability_refresh_blocked_during_conversion(
    capability_execution,
    input_path,
):
    (
        page,
        manager,
        _,
        capability_service,
        _,
    ) = capability_execution

    begin_conversion(
        page,
        manager,
        input_path,
    )

    page._refresh_capabilities()

    capability_service.refresh.assert_not_called()


def test_capability_changes_deferred_during_conversion(
    capability_execution,
    input_path,
):
    (
        page,
        manager,
        _,
        capability_service,
        event_bus,
    ) = capability_execution

    begin_conversion(
        page,
        manager,
        input_path,
    )

    original = page._capability_status.text()

    capability_service.availability = (
        FFmpegCapabilityAvailability(
            status=ToolAvailabilityStatus.UNAVAILABLE,
        )
    )

    event_bus.publish(
        FFmpegCapabilitiesChanged()
    )

    assert page._capabilities_pending

    assert page._capability_status.text() == original

    assert page.is_converting


def test_deferred_capabilities_applied_after_completion(
    capability_execution,
    input_path,
):
    (
        page,
        manager,
        _,
        capability_service,
        event_bus,
    ) = capability_execution

    task = begin_conversion(
        page,
        manager,
        input_path,
    )

    capability_service.availability = (
        FFmpegCapabilityAvailability(
            status=ToolAvailabilityStatus.UNAVAILABLE,
        )
    )

    event_bus.publish(
        FFmpegCapabilitiesChanged()
    )

    complete_conversion(page, manager, task)

    assert not page._capabilities_pending

    assert "unavailable" in (
        page._capability_status.text()
    )

    assert not page._convert_button.isEnabled()

    assert page.conversion_result is not None


def test_dispose_releases_task_subscriptions(execution):
    page, _, _ = execution

    subscriptions = page._task_subscriptions

    assert len(subscriptions) == 3

    page.dispose()

    assert all(
        not subscription.active
        for subscription in subscriptions
    )


def test_disposed_page_ignores_task_events(
    execution,
    input_path,
):
    page, manager, _ = execution

    task = begin_conversion(
        page,
        manager,
        input_path,
    )

    page.dispose()

    manager.set_progress(task.id, 50)

    assert page._progress_bar.maximum() == 0

    manager.complete(task.id)

    assert page.conversion_result is None


def test_execution_dispose_is_idempotent(execution):
    page, _, _ = execution

    page.dispose()
    page.dispose()

    assert page._task_subscriptions == ()


@pytest.fixture
def completed_output(execution, input_path):
    page, manager, service = execution

    task = begin_conversion(
        page,
        manager,
        input_path,
    )

    destination = page.output_path

    assert destination is not None

    destination.write_bytes(
        b"\x00" * 4096
    )

    result = complete_conversion(
        page,
        manager,
        task,
    )

    return page, manager, service, result


def test_initial_result_actions(execution):
    page, _, _ = execution

    assert page._result_actions.isHidden()

    assert not page._open_output_button.isEnabled()
    assert not page._reveal_output_button.isEnabled()
    assert not page._copy_output_button.isEnabled()


def test_running_conversion_result_actions(
    execution,
    input_path,
):
    page, manager, _ = execution

    begin_conversion(
        page,
        manager,
        input_path,
    )

    assert page._result_actions.isHidden()

    assert not page._open_output_button.isEnabled()
    assert not page._reveal_output_button.isEnabled()
    assert not page._copy_output_button.isEnabled()


def test_completed_output_actions(
    completed_output,
):
    page, _, _, _ = completed_output

    assert not page._result_actions.isHidden()

    assert page._open_output_button.isEnabled()
    assert page._reveal_output_button.isEnabled()
    assert page._copy_output_button.isEnabled()


def test_missing_completed_output_actions(
    execution,
    input_path,
):
    page, manager, _ = execution

    task = begin_conversion(
        page,
        manager,
        input_path,
    )

    complete_conversion(
        page,
        manager,
        task,
    )

    assert not page._result_actions.isHidden()

    assert not page._open_output_button.isEnabled()
    assert not page._reveal_output_button.isEnabled()
    assert page._copy_output_button.isEnabled()


def test_removed_output_refreshes_actions(
    completed_output,
):
    page, _, _, result = completed_output

    result.output_path.unlink()

    page._refresh_result_actions()

    assert not page._open_output_button.isEnabled()
    assert not page._reveal_output_button.isEnabled()
    assert page._copy_output_button.isEnabled()


def test_open_completed_output(
    completed_output,
    monkeypatch,
):
    page, _, _, result = completed_output

    open_url = Mock(return_value=True)

    monkeypatch.setattr(
        QDesktopServices,
        "openUrl",
        open_url,
    )

    page._open_output_button.click()

    open_url.assert_called_once_with(
        QUrl.fromLocalFile(
            str(result.output_path)
        )
    )

    assert page._message_label.text() == (
        "output file open requested"
    )


def test_open_output_failure(
    completed_output,
    monkeypatch,
):
    page, _, _, _ = completed_output

    monkeypatch.setattr(
        QDesktopServices,
        "openUrl",
        Mock(return_value=False),
    )

    page._open_output()

    assert page._message_label.property(
        "error"
    ) is True

    assert "Unable to open" in (
        page._message_label.text()
    )


def test_open_removed_output(
    completed_output,
    monkeypatch,
):
    page, _, _, result = completed_output

    result.output_path.unlink()

    open_url = Mock()

    monkeypatch.setattr(
        QDesktopServices,
        "openUrl",
        open_url,
    )

    page._open_output()

    open_url.assert_not_called()

    assert page._message_label.property(
        "error"
    ) is True

    assert not page._open_output_button.isEnabled()


def test_open_without_result(
    execution,
    monkeypatch,
):
    page, _, _ = execution

    open_url = Mock()

    monkeypatch.setattr(
        QDesktopServices,
        "openUrl",
        open_url,
    )

    page._open_output()

    open_url.assert_not_called()


def test_reveal_completed_output(
    completed_output,
    monkeypatch,
):
    page, _, _, result = completed_output

    launch = Mock(
        return_value=(True, 1234)
    )

    monkeypatch.setattr(
        QProcess,
        "startDetached",
        launch,
    )

    page._reveal_output_button.click()

    launch.assert_called_once_with(
        "explorer.exe",
        [
            "/select,",
            str(result.output_path),
        ],
    )

    assert page._message_label.text() == (
        "output location open requested"
    )


def test_reveal_output_failure(
    completed_output,
    monkeypatch,
):
    page, _, _, _ = completed_output

    monkeypatch.setattr(
        QProcess,
        "startDetached",
        Mock(return_value=(False, 0)),
    )

    page._reveal_output()

    assert page._message_label.property(
        "error"
    ) is True

    assert "Unable to launch" in (
        page._message_label.text()
    )


def test_reveal_removed_output(
    completed_output,
    monkeypatch,
):
    page, _, _, result = completed_output

    result.output_path.unlink()

    launch = Mock()

    monkeypatch.setattr(
        QProcess,
        "startDetached",
        launch,
    )

    page._reveal_output()

    launch.assert_not_called()

    assert page._message_label.property(
        "error"
    ) is True

    assert not page._reveal_output_button.isEnabled()


def test_reveal_without_result(
    execution,
    monkeypatch,
):
    page, _, _ = execution

    launch = Mock()

    monkeypatch.setattr(
        QProcess,
        "startDetached",
        launch,
    )

    page._reveal_output()

    launch.assert_not_called()


def test_copy_completed_output_path(
    completed_output,
    monkeypatch,
):
    page, _, _, result = completed_output

    clipboard = Mock()

    monkeypatch.setattr(
        QApplication,
        "clipboard",
        Mock(return_value=clipboard),
    )

    page._copy_output_button.click()

    clipboard.setText.assert_called_once_with(
        str(result.output_path)
    )

    assert page._message_label.text() == (
        "output path copied"
    )


def test_copy_removed_output_path(
    completed_output,
    monkeypatch,
):
    page, _, _, result = completed_output

    result.output_path.unlink()

    clipboard = Mock()

    monkeypatch.setattr(
        QApplication,
        "clipboard",
        Mock(return_value=clipboard),
    )

    page._copy_output_path()

    clipboard.setText.assert_called_once_with(
        str(result.output_path)
    )


def test_copy_without_result(
    execution,
    monkeypatch,
):
    page, _, _ = execution

    clipboard = Mock()

    monkeypatch.setattr(
        QApplication,
        "clipboard",
        Mock(return_value=clipboard),
    )

    page._copy_output_path()

    clipboard.setText.assert_not_called()

def test_configuration_change_hides_result_actions(
    completed_output,
):
    page, _, _, _ = completed_output

    page._preserve_metadata.setChecked(False)

    assert page.conversion_result is None
    assert page._result_actions.isHidden()

    assert not page._open_output_button.isEnabled()
    assert not page._reveal_output_button.isEnabled()
    assert not page._copy_output_button.isEnabled()


def test_new_input_hides_result_actions(
    completed_output,
    tmp_path,
):
    page, _, _, _ = completed_output

    another = tmp_path / "another.mkv"
    another.write_bytes(b"another")

    page.select_file(another)

    assert page.conversion_result is None
    assert page._result_actions.isHidden()


def test_new_destination_hides_result_actions(
    completed_output,
    tmp_path,
):
    page, _, _, _ = completed_output

    page.set_output_path(
        tmp_path / "another.mp4"
    )

    assert page.conversion_result is None
    assert page._result_actions.isHidden()


def test_new_conversion_hides_result_actions(
    completed_output,
    monkeypatch,
):
    page, _, _, _ = completed_output

    monkeypatch.setattr(
        page,
        "_confirm_overwrite",
        Mock(return_value=True),
    )

    page.start_conversion()

    assert page.is_converting
    assert page.conversion_result is None
    assert page._result_actions.isHidden()


def test_failed_conversion_has_no_result_actions(
    execution,
    input_path,
):
    page, manager, _ = execution

    task = begin_conversion(
        page,
        manager,
        input_path,
    )

    manager.fail(
        task.id,
        "conversion failed",
    )

    assert page._result_actions.isHidden()

    assert not page._open_output_button.isEnabled()
    assert not page._reveal_output_button.isEnabled()
    assert not page._copy_output_button.isEnabled()


def test_cancelled_conversion_has_no_result_actions(
    execution,
    input_path,
):
    page, manager, _ = execution

    task = begin_conversion(
        page,
        manager,
        input_path,
    )

    page.cancel_conversion()

    manager.mark_cancelled(task.id)

    assert page._result_actions.isHidden()

    assert not page._open_output_button.isEnabled()
    assert not page._reveal_output_button.isEnabled()
    assert not page._copy_output_button.isEnabled()


def test_unchanged_capabilities_preserve_result(
    capability_execution,
    input_path,
):
    (
        page,
        manager,
        _,
        _,
        event_bus,
    ) = capability_execution

    task = begin_conversion(
        page,
        manager,
        input_path,
    )

    result = complete_conversion(
        page,
        manager,
        task,
    )

    event_bus.publish(
        FFmpegCapabilitiesChanged()
    )

    assert page.conversion_result is result
    assert not page._result_actions.isHidden()


def test_unavailable_capabilities_preserve_result(
    capability_execution,
    input_path,
):
    (
        page,
        manager,
        _,
        capability_service,
        event_bus,
    ) = capability_execution

    task = begin_conversion(
        page,
        manager,
        input_path,
    )

    result = complete_conversion(
        page,
        manager,
        task,
    )

    capability_service.availability = (
        FFmpegCapabilityAvailability(
            status=ToolAvailabilityStatus.UNAVAILABLE,
        )
    )

    event_bus.publish(
        FFmpegCapabilitiesChanged()
    )

    assert page.conversion_result is result
    assert not page._convert_button.isEnabled()


def test_removed_container_invalidates_result(
    capability_execution,
    input_path,
):
    (
        page,
        manager,
        _,
        capability_service,
        event_bus,
    ) = capability_execution

    task = begin_conversion(
        page,
        manager,
        input_path,
    )

    complete_conversion(
        page,
        manager,
        task,
    )

    availability = capability_service.availability

    capability_service.availability = replace(
        availability,
        capabilities=replace(
            availability.capabilities,
            muxers=(),
        ),
    )

    event_bus.publish(
        FFmpegCapabilitiesChanged()
    )

    assert page.conversion_result is None
    assert page._result_actions.isHidden()
    assert page._result_label.isHidden()

    assert page.output_path is None
    assert not page._convert_button.isEnabled()


def test_deferred_container_removal_invalidates_result(
    capability_execution,
    input_path,
):
    (
        page,
        manager,
        _,
        capability_service,
        event_bus,
    ) = capability_execution

    task = begin_conversion(
        page,
        manager,
        input_path,
    )

    availability = capability_service.availability

    capability_service.availability = replace(
        availability,
        capabilities=replace(
            availability.capabilities,
            muxers=(),
        ),
    )

    event_bus.publish(
        FFmpegCapabilitiesChanged()
    )

    assert page._capabilities_pending
    assert page.output_path is not None

    complete_conversion(
        page,
        manager,
        task,
    )

    assert not page._capabilities_pending
    assert not page.is_busy

    assert page.conversion_result is None
    assert page._result_actions.isHidden()
    assert page.output_path is None


def test_deferred_unchanged_capabilities_preserve_result(
    capability_execution,
    input_path,
):
    (
        page,
        manager,
        _,
        _,
        event_bus,
    ) = capability_execution

    task = begin_conversion(
        page,
        manager,
        input_path,
    )

    event_bus.publish(
        FFmpegCapabilitiesChanged()
    )

    assert page._capabilities_pending

    result = complete_conversion(
        page,
        manager,
        task,
    )

    assert not page._capabilities_pending
    assert page.conversion_result is result
    assert not page._result_actions.isHidden()


def test_control_update_validates_request_once(
    execution,
    input_path,
    monkeypatch,
):
    page, _, _ = execution

    page.select_file(input_path)

    build_request = Mock(
        wraps=page.build_request
    )

    monkeypatch.setattr(
        page,
        "build_request",
        build_request,
    )

    page._update_controls()

    build_request.assert_called_once_with()

    assert page._convert_button.isEnabled()


def test_invalid_control_update_validates_once(
    execution,
    input_path,
    monkeypatch,
):
    page, _, _ = execution

    page.select_file(input_path)

    page._video_panel.set_mode(
        StreamMode.DISCARD
    )

    page._audio_panel.set_mode(
        StreamMode.DISCARD
    )

    page._subtitle_panel.set_mode(
        StreamMode.DISCARD
    )

    build_request = Mock(
        wraps=page.build_request
    )

    monkeypatch.setattr(
        page,
        "build_request",
        build_request,
    )

    page._update_controls()

    build_request.assert_called_once_with()

    assert not page._convert_button.isEnabled()


def test_control_update_without_input_skips_validation(
    execution,
    monkeypatch,
):
    page, _, _ = execution

    build_request = Mock(
        wraps=page.build_request
    )

    monkeypatch.setattr(
        page,
        "build_request",
        build_request,
    )

    page._update_controls()

    build_request.assert_not_called()

    assert not page._convert_button.isEnabled()


def test_result_tracks_effective_configuration(
    execution,
    input_path,
):
    page, manager, _ = execution

    task = begin_conversion(
        page,
        manager,
        input_path,
    )

    complete_conversion(
        page,
        manager,
        task,
    )

    assert (
        page._result_configuration
        == page._configuration_snapshot()
    )


def test_inactive_video_bitrate_preserves_result(
    execution,
    input_path,
):
    page, manager, _ = execution

    task = begin_conversion(
        page,
        manager,
        input_path,
    )

    result = complete_conversion(
        page,
        manager,
        task,
    )

    assert page._video_panel.mode == StreamMode.COPY

    page._video_panel._bit_rate.setValue(2500)

    assert page.conversion_result is result
    assert not page._result_actions.isHidden()


def test_inactive_audio_bitrate_preserves_result(
    execution,
    input_path,
):
    page, manager, _ = execution

    task = begin_conversion(
        page,
        manager,
        input_path,
    )

    result = complete_conversion(
        page,
        manager,
        task,
    )

    assert page._audio_panel.mode == StreamMode.COPY

    page._audio_panel._bit_rate.setValue(192)

    assert page.conversion_result is result


def test_unchanged_configuration_preserves_result(
    execution,
    input_path,
):
    page, manager, _ = execution

    task = begin_conversion(
        page,
        manager,
        input_path,
    )

    result = complete_conversion(
        page,
        manager,
        task,
    )

    page._on_configuration_changed()

    assert page.conversion_result is result


def test_active_bitrate_change_invalidates_result(
    execution,
    input_path,
):
    page, manager, _ = execution

    page.select_file(input_path)

    panel = page._video_panel

    panel.set_mode(StreamMode.ENCODE)
    panel.set_encoder("libx264")
    panel._bit_rate.setValue(2500)

    page.start_conversion()

    task = manager.get(page._active_task_id)

    assert task is not None

    complete_conversion(
        page,
        manager,
        task,
    )

    panel._bit_rate.setValue(3000)

    assert page.conversion_result is None
    assert page._result_configuration is None
    assert page._result_actions.isHidden()


def test_metadata_change_clears_result_configuration(
    execution,
    input_path,
):
    page, manager, _ = execution

    task = begin_conversion(
        page,
        manager,
        input_path,
    )

    complete_conversion(
        page,
        manager,
        task,
    )

    page._preserve_metadata.setChecked(False)

    assert page.conversion_result is None
    assert page._result_configuration is None


def test_new_input_clears_result_configuration(
    execution,
    input_path,
    tmp_path,
):
    page, manager, _ = execution

    task = begin_conversion(
        page,
        manager,
        input_path,
    )

    complete_conversion(
        page,
        manager,
        task,
    )

    another = tmp_path / "another.mkv"
    another.write_bytes(b"another")

    page.select_file(another)

    assert page.conversion_result is None
    assert page._result_configuration is None


def test_same_destination_preserves_result(
    execution,
    input_path,
):
    page, manager, _ = execution

    task = begin_conversion(
        page,
        manager,
        input_path,
    )

    result = complete_conversion(
        page,
        manager,
        task,
    )

    page.set_output_path(result.output_path)

    assert page.conversion_result is result
    assert page.output_is_custom
    assert not page._result_actions.isHidden()


def test_same_custom_destination_preserves_result(
    execution,
    input_path,
    tmp_path,
):
    page, manager, _ = execution

    page.select_file(input_path)

    destination = tmp_path / "custom.mp4"

    page.set_output_path(destination)
    page.start_conversion()

    task = manager.get(page._active_task_id)

    assert task is not None

    result = complete_conversion(
        page,
        manager,
        task,
    )

    page.set_output_path(destination)

    assert page.conversion_result is result


def test_unchanged_suggestion_preserves_result(
    execution,
    input_path,
):
    page, manager, _ = execution

    task = begin_conversion(
        page,
        manager,
        input_path,
    )

    result = complete_conversion(
        page,
        manager,
        task,
    )

    page.reset_output_path()

    assert page.conversion_result is result


def test_reset_to_different_destination_clears_result(
    execution,
    input_path,
    tmp_path,
):
    page, manager, _ = execution

    page.select_file(input_path)

    page.set_output_path(
        tmp_path / "custom.mp4"
    )

    page.start_conversion()

    task = manager.get(page._active_task_id)

    assert task is not None

    complete_conversion(
        page,
        manager,
        task,
    )

    page.reset_output_path()

    assert page.conversion_result is None
    assert page._result_configuration is None
    assert page._result_actions.isHidden()


def test_capability_refresh_emits_configuration_once(
    capability_execution,
):
    page, _, _, _, event_bus = capability_execution

    callback = Mock()

    page.configuration_changed.connect(callback)

    event_bus.publish(
        FFmpegCapabilitiesChanged()
    )

    callback.assert_called_once_with()


def test_capability_refresh_updates_controls_once(
    capability_execution,
    monkeypatch,
):
    page, _, _, _, event_bus = capability_execution

    update = Mock(wraps=page._update_controls)

    monkeypatch.setattr(
        page,
        "_update_controls",
        update,
    )

    event_bus.publish(
        FFmpegCapabilitiesChanged()
    )

    update.assert_called_once_with()


def test_disposal_preserves_active_conversion_task(
    execution,
    input_path,
):
    page, manager, _ = execution

    task = begin_conversion(
        page,
        manager,
        input_path,
    )

    page.dispose()

    assert manager.get(task.id) is task

    assert task.status == TaskStatus.RUNNING

    manager.complete(task.id)

    assert task.status == TaskStatus.COMPLETED
    assert page.conversion_result is None


def test_disposal_releases_capability_subscription(
    capability_execution,
):
    page, *_ = capability_execution

    subscription = page._capability_subscription

    assert subscription is not None
    assert subscription.active

    page.dispose()

    assert not subscription.active

    assert page._capability_subscription is None


def test_disposed_page_ignores_capability_events(
    capability_execution,
    monkeypatch,
):
    page, _, _, _, event_bus = capability_execution

    page.dispose()

    refresh = Mock()

    monkeypatch.setattr(
        page,
        "_refresh_capability_state",
        refresh,
    )

    event_bus.publish(
        FFmpegCapabilitiesChanged()
    )

    refresh.assert_not_called()


def test_disposal_clears_deferred_capability_refresh(
    capability_execution,
    input_path,
):
    page, manager, _, _, event_bus = capability_execution

    task = begin_conversion(
        page,
        manager,
        input_path,
    )

    event_bus.publish(
        FFmpegCapabilitiesChanged()
    )

    assert page._capabilities_pending

    page.dispose()

    assert not page._capabilities_pending

    manager.complete(task.id)

    assert not page._capabilities_pending
    assert page.conversion_result is None


def test_disposal_is_marked_complete(execution):
    page, *_ = execution

    assert not page._disposed

    page.dispose()

    assert page._disposed