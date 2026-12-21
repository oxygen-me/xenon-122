"""Tests for media-aware conversion configuration."""

from unittest.mock import Mock

import pytest

from xenon.core.conversion import StreamMode
from xenon.core.errors import ValidationError
from xenon.core.events import EventBus

from xenon.core.media import (
    AudioStream,
    MediaFormat,
    MediaInfo,
    SubtitleStream,
    VideoStream,
)

from xenon.core.tasks import (
    Task,
    TaskManager,
    TaskStatus,
)

from xenon.gui.pages.convert import ConvertPage
from xenon.services.conversion import ConversionService
from xenon.services.media_probe import MediaProbeService


@pytest.fixture
def inspection(qt_app):
    event_bus = EventBus()
    manager = TaskManager(event_bus)

    probe_service = Mock(spec=MediaProbeService)
    conversion_service = Mock(spec=ConversionService)

    def submit(path):
        task = Task(name=f"Inspect {path.name}")

        manager.register(task)
        manager.start(task.id)

        return task

    probe_service.submit.side_effect = submit

    page = ConvertPage(
        event_bus=event_bus,
        task_manager=manager,
        conversion_service=conversion_service,
        media_probe_service=probe_service,
    )

    yield (
        page,
        manager,
        probe_service,
        conversion_service,
    )

    page.dispose()
    page.close()
    page.deleteLater()

    manager.shutdown()


@pytest.fixture
def input_path(tmp_path):
    path = tmp_path / "input.mkv"
    path.write_bytes(b"media")

    return path


def make_media(
    *,
    video=True,
    audio=True,
    subtitles=False,
):
    streams = []

    if video:
        streams.append(
            VideoStream(
                index=len(streams),
                codec_type="video",
                codec_name="h264",
                width=1920,
                height=1080,
            )
        )

    if audio:
        streams.append(
            AudioStream(
                index=len(streams),
                codec_type="audio",
                codec_name="aac",
                sample_rate=48_000,
                channels=2,
            )
        )

    if subtitles:
        streams.append(
            SubtitleStream(
                index=len(streams),
                codec_type="subtitle",
                codec_name="subrip",
            )
        )

    return MediaInfo(
        format=MediaFormat(
            filename="input.mkv",
            format_name="matroska",
            duration=10.0,
        ),
        streams=tuple(streams),
    )


def complete_probe(page, manager, media):
    task = manager.get(page._probe_task_id)

    assert task is not None

    task.result = media

    manager.complete(task.id)

    return task


def test_initial_inspection_state(inspection):
    page, *_ = inspection

    assert page.media_info is None
    assert not page.media_ready
    assert not page.is_inspecting
    assert not page._convert_button.isEnabled()
    assert page._probe_progress.isHidden()


def test_select_input_submits_inspection(
    inspection,
    input_path,
):
    page, _, service, _ = inspection

    page.select_file(input_path)

    service.submit.assert_called_once_with(
        input_path.resolve()
    )

    assert page.is_inspecting


def test_inspection_displays_progress(
    inspection,
    input_path,
):
    page, *_ = inspection

    page.select_file(input_path)

    assert not page._probe_progress.isHidden()


def test_inspection_allows_input_replacement(
    inspection,
    input_path,
):
    page, *_ = inspection

    page.select_file(input_path)

    assert page._input_browse_button.isEnabled()
    assert page.acceptDrops()


def test_inspection_disables_stream_controls(
    inspection,
    input_path,
):
    page, *_ = inspection

    page.select_file(input_path)

    assert not page._video_panel.isEnabled()
    assert not page._audio_panel.isEnabled()
    assert not page._subtitle_panel.isEnabled()


def test_inspection_blocks_request(
    inspection,
    input_path,
):
    page, *_ = inspection

    page.select_file(input_path)

    with pytest.raises(
        ValidationError,
        match="inspection must complete",
    ):
        page.build_request()


def test_inspection_blocks_conversion_submission(
    inspection,
    input_path,
):
    page, _, _, service = inspection

    page.select_file(input_path)
    page.start_conversion()

    service.submit.assert_not_called()


def test_successful_inspection(
    inspection,
    input_path,
):
    page, manager, *_ = inspection

    page.select_file(input_path)

    media = make_media()

    complete_probe(page, manager, media)

    assert page.media_info is media
    assert page.media_ready
    assert not page.is_inspecting
    assert page._probe_progress.isHidden()


def test_inspection_enables_conversion(
    inspection,
    input_path,
):
    page, manager, *_ = inspection

    page.select_file(input_path)

    complete_probe(
        page,
        manager,
        make_media(),
    )

    assert page._convert_button.isEnabled()


@pytest.mark.parametrize(
    "video,audio,subtitles",
    [
        (True, True, False),
        (False, True, False),
        (True, False, False),
        (True, True, True),
        (False, False, True),
        (False, False, False),
    ],
)
def test_source_stream_defaults(
    inspection,
    input_path,
    video,
    audio,
    subtitles,
):
    page, manager, *_ = inspection

    page.select_file(input_path)

    complete_probe(
        page,
        manager,
        make_media(
            video=video,
            audio=audio,
            subtitles=subtitles,
        ),
    )

    for panel, present in (
        (page._video_panel, video),
        (page._audio_panel, audio),
        (page._subtitle_panel, subtitles),
    ):
        assert panel.mode == (
            StreamMode.COPY
            if present
            else StreamMode.DISCARD
        )

        assert panel.isEnabled() == present


def test_source_summary_displayed(
    inspection,
    input_path,
):
    page, manager, *_ = inspection

    page.select_file(input_path)

    complete_probe(
        page,
        manager,
        make_media(),
    )

    assert "h264" in page._video_source_label.text()

    assert (
        "1920 × 1080"
        in page._video_source_label.text()
    )

    assert "aac" in page._audio_source_label.text()

    assert page._subtitle_source_label.text() == (
        "No source streams."
    )


def test_empty_source_blocks_conversion(
    inspection,
    input_path,
):
    page, manager, *_ = inspection

    page.select_file(input_path)

    complete_probe(
        page,
        manager,
        make_media(
            video=False,
            audio=False,
        ),
    )

    assert not page._convert_button.isEnabled()


def test_missing_stream_cannot_be_encoded(
    inspection,
    input_path,
):
    page, manager, *_ = inspection

    page.select_file(input_path)

    complete_probe(
        page,
        manager,
        make_media(video=False),
    )

    page._video_panel.set_mode(
        StreamMode.ENCODE
    )

    with pytest.raises(
        ValidationError,
        match="no video",
    ):
        page.build_request()


def test_discarding_all_present_streams(
    inspection,
    input_path,
):
    page, manager, *_ = inspection

    page.select_file(input_path)

    complete_probe(
        page,
        manager,
        make_media(video=False),
    )

    page._audio_panel.set_mode(
        StreamMode.DISCARD
    )

    page._video_panel.set_mode(
        StreamMode.COPY
    )

    with pytest.raises(
        ValidationError,
        match="no output streams",
    ):
        page.build_request()


def test_replacement_cancels_previous_inspection(
    inspection,
    input_path,
    tmp_path,
):
    page, manager, *_ = inspection

    page.select_file(input_path)

    previous = manager.get(page._probe_task_id)

    second = tmp_path / "second.mkv"
    second.write_bytes(b"second media")

    page.select_file(second)

    assert previous.status == TaskStatus.CANCELLING
    assert page._probe_task_id != previous.id
    assert page.input_path == second.resolve()


def test_stale_inspection_result_ignored(
    inspection,
    input_path,
    tmp_path,
):
    page, manager, *_ = inspection

    page.select_file(input_path)

    previous = manager.get(page._probe_task_id)

    second = tmp_path / "second.mkv"
    second.write_bytes(b"second media")

    page.select_file(second)

    previous.result = make_media()

    manager.complete(previous.id)

    assert page.media_info is None
    assert page.is_inspecting


def test_stale_result_cannot_replace_current_media(
    inspection,
    input_path,
    tmp_path,
):
    page, manager, *_ = inspection

    page.select_file(input_path)

    previous = manager.get(page._probe_task_id)

    second = tmp_path / "second.mkv"
    second.write_bytes(b"second media")

    page.select_file(second)

    current = make_media(video=False)

    complete_probe(page, manager, current)

    previous.result = make_media()

    manager.complete(previous.id)

    assert page.media_info is current


def test_replacement_clears_source_summary(
    inspection,
    input_path,
    tmp_path,
):
    page, manager, *_ = inspection

    page.select_file(input_path)

    complete_probe(
        page,
        manager,
        make_media(),
    )

    second = tmp_path / "second.mkv"
    second.write_bytes(b"second media")

    page.select_file(second)

    assert page.media_info is None

    assert page._video_source_label.text() == (
        "Source not inspected."
    )


def test_invalid_replacement_preserves_media(
    inspection,
    input_path,
    tmp_path,
):
    page, manager, *_ = inspection

    page.select_file(input_path)

    media = make_media()

    complete_probe(page, manager, media)

    with pytest.raises(ValidationError):
        page.select_file(
            tmp_path / "missing.mkv"
        )

    assert page.media_info is media
    assert page.input_path == input_path.resolve()


def test_failed_inspection(
    inspection,
    input_path,
):
    page, manager, *_ = inspection

    page.select_file(input_path)

    manager.fail(
        page._probe_task_id,
        "Invalid media.",
    )

    assert not page.is_inspecting
    assert not page.media_ready

    assert page._probe_status.text() == (
        "Invalid media."
    )

    assert not page._retry_probe_button.isHidden()
    assert not page._convert_button.isEnabled()


def test_retry_inspection(
    inspection,
    input_path,
):
    page, manager, service, _ = inspection

    page.select_file(input_path)

    manager.fail(
        page._probe_task_id,
        "Inspection failed.",
    )

    page._retry_probe_button.click()

    assert service.submit.call_count == 2
    assert page.is_inspecting
    assert page._retry_probe_button.isHidden()


def test_retry_success(
    inspection,
    input_path,
):
    page, manager, *_ = inspection

    page.select_file(input_path)

    manager.fail(
        page._probe_task_id,
        "Inspection failed.",
    )

    page._retry_probe_button.click()

    complete_probe(
        page,
        manager,
        make_media(),
    )

    assert page.media_ready
    assert page._convert_button.isEnabled()


def test_cancelled_inspection(
    inspection,
    input_path,
):
    page, manager, *_ = inspection

    page.select_file(input_path)

    task_id = page._probe_task_id

    manager.request_cancellation(task_id)
    manager.mark_cancelled(task_id)

    assert not page.is_inspecting
    assert not page.media_ready

    assert page._probe_status.text() == (
        "Inspection cancelled."
    )


def test_invalid_inspection_result(
    inspection,
    input_path,
):
    page, manager, *_ = inspection

    page.select_file(input_path)

    complete_probe(
        page,
        manager,
        "invalid result",
    )

    assert not page.media_ready
    assert not page._retry_probe_button.isHidden()


def test_inspection_submission_failure(
    inspection,
    input_path,
):
    page, _, service, _ = inspection

    service.submit.side_effect = RuntimeError(
        "Submission failed."
    )

    page.select_file(input_path)

    assert not page.is_inspecting
    assert not page.media_ready

    assert page._probe_status.text() == (
        "Submission failed."
    )


def test_duplicate_inspection_prevented(
    inspection,
    input_path,
):
    page, _, service, _ = inspection

    page.select_file(input_path)
    page._start_probe()

    service.submit.assert_called_once()


def test_dispose_cancels_inspection(
    inspection,
    input_path,
):
    page, manager, *_ = inspection

    page.select_file(input_path)

    task = manager.get(page._probe_task_id)

    page.dispose()

    assert task.status == TaskStatus.CANCELLING
    assert not page.is_inspecting


def test_dispose_unsubscribes_before_inspection_cancellation(
    inspection,
    input_path,
    monkeypatch,
):
    page, manager, *_ = inspection

    page.select_file(input_path)

    task_id = page._probe_task_id

    subscriptions = page._task_subscriptions

    original = manager.request_cancellation

    def cancel(task_id):
        assert all(
            not subscription.active
            for subscription in subscriptions
        )

        original(task_id)

    cancellation = Mock(side_effect=cancel)

    monkeypatch.setattr(
        manager,
        "request_cancellation",
        cancellation,
    )

    page.dispose()

    cancellation.assert_called_once_with(task_id)


def test_repeated_disposal_cancels_inspection_once(
    inspection,
    input_path,
    monkeypatch,
):
    page, manager, *_ = inspection

    page.select_file(input_path)

    task_id = page._probe_task_id

    cancellation = Mock(
        wraps=manager.request_cancellation
    )

    monkeypatch.setattr(
        manager,
        "request_cancellation",
        cancellation,
    )

    page.dispose()
    page.dispose()

    cancellation.assert_called_once_with(task_id)


def test_late_inspection_completion_after_disposal(
    inspection,
    input_path,
):
    page, manager, *_ = inspection

    page.select_file(input_path)

    task = manager.get(page._probe_task_id)

    assert task is not None

    page.dispose()

    task.result = make_media()

    manager.complete(task.id)

    assert task.status == TaskStatus.COMPLETED

    assert page.media_info is None
    assert not page.is_inspecting


def test_late_inspection_failure_after_disposal(
    inspection,
    input_path,
):
    page, manager, *_ = inspection

    page.select_file(input_path)

    task = manager.get(page._probe_task_id)

    assert task is not None

    page.dispose()

    manager.fail(
        task.id,
        "late inspection failure",
    )

    assert task.status == TaskStatus.FAILED

    assert page._probe_error is None
    assert page.media_info is None
    assert not page.is_inspecting


def test_repeated_disposal_does_not_refresh_source_summary(
    inspection,
    monkeypatch,
):
    page, *_ = inspection

    refresh = Mock(
        wraps=page._refresh_source_summary
    )

    monkeypatch.setattr(
        page,
        "_refresh_source_summary",
        refresh,
    )

    page.dispose()
    page.dispose()

    refresh.assert_called_once_with()