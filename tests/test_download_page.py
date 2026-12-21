"""Tests for the remote media download workspace."""

import time

from threading import Event
from unittest.mock import Mock

import pytest

from PySide6.QtCore import Qt

from xenon.core.errors import (
    OperationCancelledError,
    YtDlpExtractionError,
)
from xenon.core.events import EventBus
from xenon.core.remote_media import (
    RemoteFormat,
    RemoteMediaInfo,
)
from xenon.core.tasks import TaskManager, TaskStatus
from xenon.core.download import DownloadResult
from xenon.engines.download import DownloadEngine
from xenon.services.download import DownloadService
from xenon.engines.ytdlp import YtDlpEngine
from xenon.gui.pages.download import DownloadPage
from xenon.services.remote_extraction import (
    RemoteExtractionService,
)


URL = "https://example.com/media"
OTHER_URL = "https://example.com/other"


@pytest.fixture
def media_info():
    return RemoteMediaInfo(
        url=URL,
        media_id="example",
        title="Example media",
        formats=(
            RemoteFormat(
                format_id="18",
                extension="mp4",
                video_codec="avc1",
                audio_codec="mp4a.40.2",
            ),
        ),
    )


@pytest.fixture
def engine(media_info):
    engine = Mock(spec=YtDlpEngine)
    engine.extract.return_value = media_info

    return engine


@pytest.fixture
def event_bus():
    return EventBus()


@pytest.fixture
def manager(event_bus, qtbot):
    manager = TaskManager(
        event_bus=event_bus,
        max_thread_count=2,
    )

    yield manager

    assert manager.shutdown(timeout=5000)

    qtbot.waitUntil(
        lambda: all(
            manager.can_remove(task.id)
            for task in manager.get_all()
        ),
        timeout=5000,
    )


@pytest.fixture
def service(engine, manager):
    return RemoteExtractionService(
        engine=engine,
        task_manager=manager,
    )


@pytest.fixture
def download_engine():
    engine = Mock(spec=DownloadEngine)
    def download(request, *, is_cancelled, on_progress):
        on_progress(50)
        return DownloadResult(request.url, request.output_path, 1024, 1.0)
    engine.download.side_effect = download
    return engine


@pytest.fixture
def download_service(download_engine, manager):
    return DownloadService(download_engine, manager)


@pytest.fixture
def page(event_bus, manager, service, download_service, qtbot):
    page = DownloadPage(
        event_bus=event_bus,
        task_manager=manager,
        extraction_service=service,
        download_service=download_service,
    )

    yield page

    page.dispose()

    qtbot.waitUntil(
        lambda: all(manager.can_remove(task.id) for task in manager.get_all()),
        timeout=5000,
    )

    page.close()
    page.deleteLater()


def wait_for_idle(qtbot, page, manager):
    qtbot.waitUntil(
        lambda: (
            not page.is_extracting
            and not manager.get_all()
        ),
        timeout=5000,
    )


def wait_for_cancellation(is_cancelled):
    deadline = time.monotonic() + 5.0

    while not is_cancelled():
        if time.monotonic() >= deadline:
            raise TimeoutError(
                "Cancellation was not requested."
            )

        time.sleep(0.01)


def test_initial_state(page):
    assert page.url == ""
    assert page.media_info is None

    assert not page.is_extracting
    assert not page.media_ready


def test_initial_controls(page):
    assert page._url_field.isEnabled()
    assert not page._extract_button.isEnabled()

    assert not (
        page._cancel_extraction_button.isEnabled()
    )

    assert page._extraction_progress.isHidden()


def test_initial_status(page):
    assert page._extraction_status.text() == (
        "enter a media URL to begin"
    )

    assert (
        page._extraction_status.property("error")
        is False
    )


def test_set_url(page):
    page.set_url(URL)

    assert page.url == URL
    assert page._url_field.text() == URL

    assert page._extract_button.isEnabled()


def test_set_url_does_not_start_extraction(
    page,
    engine,
):
    page.set_url(URL)

    assert not page.is_extracting

    engine.extract.assert_not_called()


def test_url_changed_signal(page):
    callback = Mock()

    page.url_changed.connect(callback)

    page.set_url(URL)

    callback.assert_called_once_with(URL)


def test_unchanged_url_emits_nothing(page):
    page.set_url(URL)

    callback = Mock()

    page.url_changed.connect(callback)

    page.set_url(URL)

    callback.assert_not_called()


@pytest.mark.parametrize(
    "url",
    [
        "",
        "example.com/media",
        "ftp://example.com/media",
        "file:///C:/media.mp4",
        "https://",
        "https://example.com/a b",
        "https://user:password@example.com/media",
        "https://example.com:0/media",
    ],
)
def test_invalid_url_disables_extraction(
    page,
    engine,
    url,
):
    page.set_url(url)

    assert not page._extract_button.isEnabled()

    page.start_extraction()

    engine.extract.assert_not_called()


@pytest.mark.parametrize(
    "url",
    [
        "http://example.com/media",
        "https://example.com/media",
        "https://example.com:8443/media",
        "https://example.com/media?q=example",
    ],
)
def test_valid_url_enables_extraction(page, url):
    page.set_url(url)

    assert page._extract_button.isEnabled()

    assert page._extraction_status.text() == (
        "ready to extract"
    )


def test_invalid_url_status(page):
    page.set_url("ftp://example.com/media")

    assert (
        page._extraction_status.property("error")
        is True
    )

    assert page._extraction_status.text() == (
        "Only HTTP and HTTPS URLs are supported."
    )


def test_valid_url_clears_validation_error(page):
    page.set_url("invalid")
    page.set_url(URL)

    assert (
        page._extraction_status.property("error")
        is False
    )


def test_clear_url_restores_initial_status(page):
    page.set_url(URL)
    page.set_url("")

    assert page._extraction_status.text() == (
        "enter a media URL to begin"
    )

    assert not page._extract_button.isEnabled()


def test_start_extraction(page, manager, qtbot):
    page.set_url(URL)
    page.start_extraction()

    assert page.is_extracting
    assert not page.media_ready

    assert page._url_field.isEnabled()
    assert not page._extract_button.isEnabled()

    assert (
        page._cancel_extraction_button.isEnabled()
    )

    assert not page._extraction_progress.isHidden()

    assert page._extraction_status.text() == (
        "extracting remote media..."
    )

    wait_for_idle(qtbot, page, manager)


def test_extract_button_starts_extraction(
    page,
    manager,
    engine,
    qtbot,
):
    page.set_url(URL)
    page._extract_button.click()

    wait_for_idle(qtbot, page, manager)

    assert engine.extract.call_count == 1
    assert page.media_ready


def test_return_pressed_starts_extraction(
    page,
    manager,
    engine,
    qtbot,
):
    page.set_url(URL)

    page._url_field.returnPressed.emit()

    wait_for_idle(qtbot, page, manager)

    assert engine.extract.call_count == 1
    assert page.media_ready


def test_successful_extraction(
    page,
    manager,
    media_info,
    qtbot,
):
    page.set_url(URL)
    page.start_extraction()

    wait_for_idle(qtbot, page, manager)

    assert page.media_info is media_info
    assert page.media_ready

    assert page._extract_button.isEnabled()

    assert not (
        page._cancel_extraction_button.isEnabled()
    )

    assert page._extraction_progress.isHidden()

    assert page._extraction_status.text() == (
        "extraction complete: 1 format available"
    )


def test_success_emits_media_changed(
    page,
    manager,
    media_info,
    qtbot,
):
    callback = Mock()

    page.media_changed.connect(callback)

    page.set_url(URL)
    page.start_extraction()

    wait_for_idle(qtbot, page, manager)

    callback.assert_called_once_with(media_info)


def test_empty_format_inventory(
    page,
    manager,
    engine,
    qtbot,
):
    engine.extract.return_value = RemoteMediaInfo(
        url=URL,
        media_id="example",
        title="Example media",
    )

    page.set_url(URL)
    page.start_extraction()

    wait_for_idle(qtbot, page, manager)

    assert page.media_ready

    assert page._extraction_status.text() == (
        "extraction complete: 0 formats available"
    )


def test_edit_url_invalidates_result(
    page,
    manager,
    qtbot,
):
    page.set_url(URL)
    page.start_extraction()

    wait_for_idle(qtbot, page, manager)

    assert page.media_ready

    page.set_url(OTHER_URL)

    assert page.media_info is None
    assert not page.media_ready

    assert page._extract_button.isEnabled()


def test_invalidation_emits_media_changed(
    page,
    manager,
    qtbot,
):
    page.set_url(URL)
    page.start_extraction()

    wait_for_idle(qtbot, page, manager)

    callback = Mock()

    page.media_changed.connect(callback)

    page.set_url(OTHER_URL)

    callback.assert_called_once_with(None)


def test_extraction_failure(
    page,
    manager,
    engine,
    qtbot,
):
    engine.extract.side_effect = YtDlpExtractionError(
        "Extraction failed."
    )

    page.set_url(URL)
    page.start_extraction()

    wait_for_idle(qtbot, page, manager)

    assert page.media_info is None
    assert not page.media_ready

    assert page._extract_button.isEnabled()

    assert page._extraction_status.text() == (
        "Extraction failed."
    )

    assert (
        page._extraction_status.property("error")
        is True
    )


def test_retry_after_failure(
    page,
    manager,
    engine,
    media_info,
    qtbot,
):
    engine.extract.side_effect = [
        YtDlpExtractionError("Extraction failed."),
        media_info,
    ]

    page.set_url(URL)
    page.start_extraction()

    wait_for_idle(qtbot, page, manager)

    page._extract_button.click()

    wait_for_idle(qtbot, page, manager)

    assert page.media_info is media_info
    assert page.media_ready

    assert engine.extract.call_count == 2

    assert (
        page._extraction_status.property("error")
        is False
    )


def test_submission_failure(
    page,
    service,
    monkeypatch,
):
    monkeypatch.setattr(
        service,
        "submit",
        Mock(
            side_effect=RuntimeError(
                "Submission failed."
            )
        ),
    )

    page.set_url(URL)
    page.start_extraction()

    assert not page.is_extracting
    assert not page.media_ready

    assert page._extract_button.isEnabled()

    assert page._extraction_status.text() == (
        "Submission failed."
    )


def test_duplicate_extraction_is_prevented(
    page,
    manager,
    engine,
    qtbot,
):
    page.set_url(URL)

    page.start_extraction()
    page.start_extraction()

    wait_for_idle(qtbot, page, manager)

    assert engine.extract.call_count == 1


def test_cancel_extraction(
    page,
    manager,
    engine,
    qtbot,
):
    started = Event()

    def extract(url, *, is_cancelled):
        started.set()

        wait_for_cancellation(is_cancelled)

        raise OperationCancelledError(
            "Extraction cancelled."
        )

    engine.extract.side_effect = extract

    page.set_url(URL)
    page.start_extraction()

    qtbot.waitUntil(started.is_set, timeout=5000)

    page._cancel_extraction_button.click()

    assert page.is_extracting

    assert not (
        page._cancel_extraction_button.isEnabled()
    )

    assert page._extraction_status.text() == (
        "cancelling extraction..."
    )

    wait_for_idle(qtbot, page, manager)

    assert not page.media_ready
    assert page._extract_button.isEnabled()

    assert page._extraction_status.text() == (
        "Extraction cancelled."
    )

    assert (
        page._extraction_status.property("error")
        is False
    )


def test_edit_url_during_extraction(
    page,
    manager,
    engine,
    qtbot,
):
    started = Event()

    def extract(url, *, is_cancelled):
        started.set()

        wait_for_cancellation(is_cancelled)

        raise OperationCancelledError(
            "Extraction cancelled."
        )

    engine.extract.side_effect = extract

    page.set_url(URL)
    page.start_extraction()

    qtbot.waitUntil(started.is_set, timeout=5000)

    page.set_url(OTHER_URL)

    assert page.url == OTHER_URL
    assert not page.is_extracting

    assert page.media_info is None
    assert page._extract_button.isEnabled()

    wait_for_idle(qtbot, page, manager)

    assert page._extraction_status.text() == (
        "ready to extract"
    )


def test_superseded_success_does_not_update_page(
    page,
    manager,
    engine,
    media_info,
    qtbot,
):
    started = Event()
    release = Event()

    replacement = RemoteMediaInfo(
        url=OTHER_URL,
        media_id="replacement",
        title="Replacement media",
    )

    def extract(url, *, is_cancelled):
        if url == URL:
            started.set()

            if not release.wait(timeout=5.0):
                raise TimeoutError(
                    "Extraction was not released."
                )

            assert is_cancelled()

            return media_info

        return replacement

    engine.extract.side_effect = extract

    page.set_url(URL)
    page.start_extraction()

    try:
        qtbot.waitUntil(
            started.is_set,
            timeout=5000,
        )

        page.set_url(OTHER_URL)
        page.start_extraction()

        qtbot.waitUntil(
            lambda: page.media_info is replacement,
            timeout=5000,
        )

    finally:
        release.set()

    wait_for_idle(qtbot, page, manager)

    assert page.media_info is replacement
    assert page.url == OTHER_URL


def test_error_text_is_plain_text(
    page,
    manager,
    engine,
    qtbot,
):
    message = "<b>Extraction failed.</b>"

    engine.extract.side_effect = YtDlpExtractionError(
        message
    )

    page.set_url(URL)
    page.start_extraction()

    wait_for_idle(qtbot, page, manager)

    assert page._extraction_status.text() == message

    assert page._extraction_status.textFormat() == (
        Qt.TextFormat.PlainText
    )


def test_dispose_idle_page(page, engine):
    page.dispose()
    page.dispose()

    page.set_url(URL)
    page.start_extraction()
    page.cancel_extraction()

    assert page.url == ""
    assert not page.media_ready

    assert not page._url_field.isEnabled()
    assert not page._extract_button.isEnabled()

    engine.extract.assert_not_called()


def test_dispose_active_page(
    page,
    manager,
    engine,
    qtbot,
):
    started = Event()

    def extract(url, *, is_cancelled):
        started.set()

        wait_for_cancellation(is_cancelled)

        raise OperationCancelledError(
            "Extraction cancelled."
        )

    engine.extract.side_effect = extract

    page.set_url(URL)
    page.start_extraction()

    qtbot.waitUntil(started.is_set, timeout=5000)

    callback = Mock()

    page.media_changed.connect(callback)

    page.dispose()

    wait_for_idle(qtbot, page, manager)

    assert page.media_info is None
    assert not page.media_ready

    assert not page._url_field.isEnabled()
    assert not page._extract_button.isEnabled()

    assert not (
        page._cancel_extraction_button.isEnabled()
    )

    assert page._extraction_progress.isHidden()

    callback.assert_not_called()


def extract_media(page, manager, qtbot):
    page.set_url(URL)
    page.start_extraction()

    wait_for_idle(qtbot, page, manager)


def test_media_sections_initially_hidden(page):
    assert page._media_section.isHidden()
    assert page._formats_section.isHidden()

    assert page._formats_table.rowCount() == 0


def test_media_sections_shown_after_extraction(
    page,
    manager,
    qtbot,
):
    extract_media(page, manager, qtbot)

    assert not page._media_section.isHidden()
    assert not page._formats_section.isHidden()


def test_metadata_presentation(
    page,
    manager,
    engine,
    qtbot,
):
    engine.extract.return_value = RemoteMediaInfo(
        url=URL,
        media_id="example-id",
        title="Example title",
        uploader="Example uploader",
        duration=3723.5,
        extractor="example",
        is_live=False,
    )

    extract_media(page, manager, qtbot)

    expected = {
        "title": "Example title",
        "uploader": "Example uploader",
        "duration": "01:02:03",
        "extractor": "example",
        "media_id": "example-id",
        "live_status": "not live",
        "format_count": "0",
    }

    for key, value in expected.items():
        assert (
            page._metadata_fields[key].text()
            == value
        )


def test_unknown_metadata(
    page,
    manager,
    engine,
    qtbot,
):
    engine.extract.return_value = RemoteMediaInfo(
        url=URL,
        media_id="example",
        title="Example media",
    )

    extract_media(page, manager, qtbot)

    for key in (
        "uploader",
        "duration",
        "extractor",
        "live_status",
    ):
        assert (
            page._metadata_fields[key].text()
            == "unknown"
        )


def test_extractor_key_fallback(
    page,
    manager,
    engine,
    qtbot,
):
    engine.extract.return_value = RemoteMediaInfo(
        url=URL,
        media_id="example",
        title="Example media",
        extractor_key="ExampleExtractor",
    )

    extract_media(page, manager, qtbot)

    assert (
        page._metadata_fields["extractor"].text()
        == "ExampleExtractor"
    )


def test_remote_metadata_is_plain_text(
    page,
    manager,
    engine,
    qtbot,
):
    title = "<b>Example title</b>"

    engine.extract.return_value = RemoteMediaInfo(
        url=URL,
        media_id="example",
        title=title,
    )

    extract_media(page, manager, qtbot)

    field = page._metadata_fields["title"]

    assert field.text() == title

    assert field.textFormat() == (
        Qt.TextFormat.PlainText
    )


@pytest.mark.parametrize(
    "duration, expected",
    [
        (None, "unknown"),
        (0, "00:00:00"),
        (59.9, "00:00:59"),
        (60, "00:01:00"),
        (3600, "01:00:00"),
        (90061, "25:01:01"),
    ],
)
def test_format_duration(duration, expected):
    assert (
        DownloadPage._format_duration(duration)
        == expected
    )


@pytest.mark.parametrize(
    "is_live, live_status, expected",
    [
        (None, None, "unknown"),
        (True, None, "live"),
        (False, None, "not live"),
        (True, "is_live", "is live"),
        (False, "was_live", "was live"),
        (False, "not_live", "not live"),
    ],
)
def test_format_live_status(
    is_live,
    live_status,
    expected,
):
    media = RemoteMediaInfo(
        url=URL,
        media_id="example",
        title="Example media",
        is_live=is_live,
        live_status=live_status,
    )

    assert (
        DownloadPage._format_live_status(media)
        == expected
    )


def test_format_inventory_columns(page):
    table = page._formats_table

    assert table.columnCount() == 11

    assert table.horizontalHeaderItem(0).text() == "ID"

    assert table.horizontalHeaderItem(10).text() == "DRM"


def test_format_inventory_row(
    page,
    manager,
    engine,
    qtbot,
):
    engine.extract.return_value = RemoteMediaInfo(
        url=URL,
        media_id="example",
        title="Example media",
        formats=(
            RemoteFormat(
                format_id="137",
                extension="mp4",
                video_codec="avc1",
                audio_codec="mp4a.40.2",
                width=1920,
                height=1080,
                frame_rate=59.94,
                audio_bit_rate=128,
                audio_channels=2,
                file_size=1048576,
                has_drm=False,
            ),
        ),
    )

    extract_media(page, manager, qtbot)

    table = page._formats_table

    assert table.rowCount() == 1

    expected = (
        "137",
        "video + audio",
        "mp4",
        "avc1",
        "mp4a.40.2",
        "1920 × 1080",
        "59.94",
        "128 kb/s",
        "2",
        "1.00 MiB",
        "not reported",
    )

    actual = tuple(
        table.item(0, column).text()
        for column in range(table.columnCount())
    )

    assert actual == expected


def test_format_identity_preserved(
    page,
    manager,
    qtbot,
):
    extract_media(page, manager, qtbot)

    table = page._formats_table

    for column in range(table.columnCount()):
        assert table.item(0, column).data(
            Qt.ItemDataRole.UserRole
        ) == "18"


def test_inventory_preserves_extractor_order(
    page,
    manager,
    engine,
    qtbot,
):
    format_ids = ("251", "18", "137")

    engine.extract.return_value = RemoteMediaInfo(
        url=URL,
        media_id="example",
        title="Example media",
        formats=tuple(
            RemoteFormat(format_id=format_id)
            for format_id in format_ids
        ),
    )

    extract_media(page, manager, qtbot)

    actual = tuple(
        page._formats_table.item(row, 0).text()
        for row in range(3)
    )

    assert actual == format_ids


def test_inventory_is_read_only(page):
    from PySide6.QtWidgets import QAbstractItemView

    assert page._formats_table.editTriggers() == (
        QAbstractItemView.EditTrigger.NoEditTriggers
    )


def test_empty_inventory(
    page,
    manager,
    engine,
    qtbot,
):
    engine.extract.return_value = RemoteMediaInfo(
        url=URL,
        media_id="example",
        title="Example media",
    )

    extract_media(page, manager, qtbot)

    assert page._formats_table.rowCount() == 0

    assert not page._formats_section.isHidden()


def test_format_summary(
    page,
    manager,
    engine,
    qtbot,
):
    engine.extract.return_value = RemoteMediaInfo(
        url=URL,
        media_id="example",
        title="Example media",
        formats=(
            RemoteFormat(
                format_id="combined",
                video_codec="h264",
                audio_codec="aac",
            ),
            RemoteFormat(
                format_id="video",
                video_codec="h264",
                audio_codec="none",
            ),
            RemoteFormat(
                format_id="audio",
                video_codec="none",
                audio_codec="aac",
            ),
            RemoteFormat(
                format_id="unknown",
            ),
        ),
    )

    extract_media(page, manager, qtbot)

    assert page._format_summary.text() == (
        "1 combined · 1 video only"
        " · 1 audio only · 1 unknown"
    )


@pytest.mark.parametrize(
    "video, audio, expected",
    [
        ("h264", "aac", "video + audio"),
        ("h264", "none", "video only"),
        ("none", "aac", "audio only"),
        ("h264", None, "unknown"),
        (None, None, "unknown"),
    ],
)
def test_format_stream_type(video, audio, expected):
    format_info = RemoteFormat(
        format_id="example",
        video_codec=video,
        audio_codec=audio,
    )

    assert (
        DownloadPage._format_stream_type(format_info)
        == expected
    )


@pytest.mark.parametrize(
    "codec, expected",
    [
        (None, "unknown"),
        ("none", "—"),
        ("avc1", "avc1"),
    ],
)
def test_format_codec(codec, expected):
    assert DownloadPage._format_codec(codec) == expected


@pytest.mark.parametrize(
    "exact, approximate, expected",
    [
        (None, None, "unknown"),
        (0, None, "0 B"),
        (512, None, "512 B"),
        (1024, None, "1.00 KiB"),
        (1048576, None, "1.00 MiB"),
        (1073741824, None, "1.00 GiB"),
        (None, 1048576, "~1.00 MiB"),
        (1024, 1048576, "1.00 KiB"),
    ],
)
def test_format_size(exact, approximate, expected):
    format_info = RemoteFormat(
        format_id="example",
        file_size=exact,
        approximate_file_size=approximate,
    )

    assert (
        DownloadPage._format_size(format_info)
        == expected
    )


@pytest.mark.parametrize(
    "has_drm, expected",
    [
        (True, "reported"),
        (False, "not reported"),
        (None, "unknown"),
    ],
)
def test_format_drm(has_drm, expected):
    format_info = RemoteFormat(
        format_id="example",
        has_drm=has_drm,
    )

    assert (
        DownloadPage._format_drm(format_info)
        == expected
    )


def test_audio_only_inventory_row(page):
    format_info = RemoteFormat(
        format_id="audio",
        video_codec="none",
        audio_codec="opus",
        audio_bit_rate=128,
        audio_channels=2,
    )

    row = page._format_inventory_row(format_info)

    assert row[1] == "audio only"
    assert row[3] == "—"
    assert row[5] == "—"
    assert row[6] == "—"
    assert row[7] == "128 kb/s"
    assert row[8] == "2"


def test_video_only_inventory_row(page):
    format_info = RemoteFormat(
        format_id="video",
        video_codec="h264",
        audio_codec="none",
        width=1920,
        height=1080,
    )

    row = page._format_inventory_row(format_info)

    assert row[1] == "video only"
    assert row[4] == "—"
    assert row[5] == "1920 × 1080"
    assert row[7] == "—"
    assert row[8] == "—"


def test_unknown_inventory_row(page):
    row = page._format_inventory_row(
        RemoteFormat(format_id="example")
    )

    assert row[0] == "example"

    assert all(
        value == "unknown"
        for value in row[1:]
    )


def test_url_change_clears_presentation(
    page,
    manager,
    qtbot,
):
    extract_media(page, manager, qtbot)

    assert page._formats_table.rowCount() == 1

    page.set_url(OTHER_URL)

    assert page._media_section.isHidden()
    assert page._formats_section.isHidden()

    assert page._formats_table.rowCount() == 0
    assert page._format_summary.text() == ""

    assert all(
        field.text() == "unknown"
        for field in page._metadata_fields.values()
    )


def test_reextraction_clears_previous_presentation(
    page,
    manager,
    qtbot,
):
    extract_media(page, manager, qtbot)

    page.start_extraction()

    assert page._media_section.isHidden()
    assert page._formats_section.isHidden()
    assert page._formats_table.rowCount() == 0

    wait_for_idle(qtbot, page, manager)

    assert page._formats_table.rowCount() == 1


def test_reextraction_failure_clears_presentation(
    page,
    manager,
    engine,
    qtbot,
):
    extract_media(page, manager, qtbot)

    engine.extract.side_effect = YtDlpExtractionError(
        "Extraction failed."
    )

    page.start_extraction()

    wait_for_idle(qtbot, page, manager)

    assert page._media_section.isHidden()
    assert page._formats_section.isHidden()
    assert page._formats_table.rowCount() == 0


def test_replacement_inventory_does_not_append(
    page,
    manager,
    engine,
    qtbot,
):
    extract_media(page, manager, qtbot)

    engine.extract.return_value = RemoteMediaInfo(
        url=OTHER_URL,
        media_id="replacement",
        title="Replacement media",
        formats=(
            RemoteFormat(format_id="first"),
            RemoteFormat(format_id="second"),
        ),
    )

    page.set_url(OTHER_URL)
    page.start_extraction()

    wait_for_idle(qtbot, page, manager)

    table = page._formats_table

    assert table.rowCount() == 2
    assert table.item(0, 0).text() == "first"
    assert table.item(1, 0).text() == "second"

    assert (
        page._metadata_fields["title"].text()
        == "Replacement media"
    )


def test_dispose_clears_presentation(
    page,
    manager,
    qtbot,
):
    extract_media(page, manager, qtbot)

    page.dispose()

    assert page._media_section.isHidden()
    assert page._formats_section.isHidden()
    assert page._formats_table.rowCount() == 0

def test_selection_initially_hidden(page):
    assert page.selection is None
    assert page._selection_section.isHidden()


def test_selection_automatic(page, manager, qtbot):
    extract_media(page, manager, qtbot)
    assert not page._selection_section.isHidden()
    assert page.selection is not None
    assert page.selection.format_ids == ("18",)
    assert page.selection.container.extension == ".mp4"


def test_manual_selection_requires_explicit_choice(page, manager, qtbot):
    extract_media(page, manager, qtbot)
    page._method_combo.setCurrentIndex(1)
    assert page.selection is None
    page._primary_combo.setCurrentIndex(page._primary_combo.findData("18"))
    assert page.selection is not None
    assert page.selection.format_ids == ("18",)


def test_selection_invalidated_by_url(page, manager, qtbot):
    extract_media(page, manager, qtbot)
    page.set_url(OTHER_URL)
    assert page.selection is None
    assert page._selection_section.isHidden()


def test_selection_disposed(page, manager, qtbot):
    extract_media(page, manager, qtbot)
    page.dispose()
    assert page.selection is None


def test_selection_pair(page, manager, engine, qtbot):
    engine.extract.return_value = RemoteMediaInfo(
        url=URL, media_id="pair", title="Pair", formats=(
            RemoteFormat(format_id="v", extension="mp4", video_codec="h264", audio_codec="none", file_size=1024),
            RemoteFormat(format_id="a", extension="m4a", video_codec="none", audio_codec="aac", file_size=1024),
        ),
    )
    extract_media(page, manager, qtbot)
    assert page.selection is not None
    assert page.selection.requires_merge
    page._method_combo.setCurrentIndex(1)
    page._composition_combo.setCurrentIndex(1)
    page._primary_combo.setCurrentIndex(page._primary_combo.findData("v"))
    assert page.selection is None
    page._audio_combo.setCurrentIndex(page._audio_combo.findData("a"))
    assert page.selection is not None
    assert page.selection.format_ids == ("v", "a")
    assert "~2.00 KiB" in page._selection_summary.text()


@pytest.mark.parametrize("index", [1, 2])
def test_selection_single_stream_rejects_combined(page, manager, qtbot, index):
    extract_media(page, manager, qtbot)
    page._mode_combo.setCurrentIndex(index)
    assert page.selection is None


def test_selection_incompatible_container(page, manager, qtbot):
    extract_media(page, manager, qtbot)
    page._method_combo.setCurrentIndex(1)
    page._primary_combo.setCurrentIndex(page._primary_combo.findData("18"))
    page._container_combo.setCurrentIndex(page._container_combo.findData(".webm"))
    assert page.selection is None
    assert "incompatible" in page._selection_summary.text()
    assert page._formats_table.rowCount() == 1


def test_selection_remux(page, manager, qtbot):
    extract_media(page, manager, qtbot)
    page._container_combo.setCurrentIndex(page._container_combo.findData(".mkv"))
    assert page.selection is not None
    assert page.selection.requires_remux
    assert "remux" in page._selection_summary.text()


@pytest.fixture
def destination_page(page, manager, qtbot, tmp_path):
    extract_media(page, manager, qtbot)
    page._directory_field.setText(str(tmp_path))
    return page


def test_destination_initial(page):
    assert page._destination_section.isHidden()
    assert page.download_request is None
    assert not page.download_ready


def test_destination_request(destination_page, tmp_path):
    page = destination_page
    request = page.download_request
    assert request is not None
    assert request.output_path == tmp_path.resolve() / "Example media.mp4"
    assert request.url == URL
    assert request.format_ids == ("18",)
    assert not request.overwrite
    assert page.download_ready
    assert not page._destination_section.isHidden()


@pytest.mark.parametrize("name", ["", ".", "..", "CON", "NUL.txt", "a/b", "a\\b", "a:b", "a.", "a "])
def test_destination_invalid_filename(destination_page, name):
    destination_page._filename_field.setText(name)
    assert destination_page.download_request is None
    assert not destination_page.download_ready


@pytest.mark.parametrize("title, expected", [("a/b:c", "a_b_c"), ("CON", "media"), ("...", "media"), ("Example. ", "Example")])
def test_destination_suggest_filename(page, title, expected):
    assert page._suggest_filename(title) == expected


def test_destination_container_change(destination_page, tmp_path):
    page = destination_page
    page._filename_field.setText("custom")
    page._container_combo.setCurrentIndex(page._container_combo.findData(".mkv"))
    request = page.download_request
    assert request is not None
    assert request.output_path == tmp_path.resolve() / "custom.mkv"
    assert page._extension_label.text() == ".mkv"


def test_destination_existing_file(destination_page, tmp_path):
    page = destination_page
    (tmp_path / "Example media.mp4").write_bytes(b"existing")
    assert page.download_request is None
    page._overwrite_checkbox.setChecked(True)
    request = page.download_request
    assert request is not None
    assert request.overwrite
    page._overwrite_checkbox.setChecked(False)
    assert page.download_request is None


def test_destination_existing_directory(destination_page, tmp_path):
    (tmp_path / "Example media.mp4").mkdir()
    destination_page._overwrite_checkbox.setChecked(True)
    assert destination_page.download_request is None


@pytest.mark.parametrize("directory", ["", "relative"])
def test_destination_invalid_directory(destination_page, directory):
    destination_page._directory_field.setText(directory)
    assert destination_page.download_request is None


def test_destination_missing_directory(destination_page, tmp_path):
    destination_page._directory_field.setText(str(tmp_path / "missing"))
    assert destination_page.download_request is None


def test_destination_invalid_selection(destination_page):
    destination_page._method_combo.setCurrentIndex(1)
    assert destination_page.download_request is None


def test_destination_invalidation(destination_page):
    page = destination_page
    page._overwrite_checkbox.setChecked(True)
    page.set_url(OTHER_URL)
    assert page.download_request is None
    assert page._destination_section.isHidden()
    assert not page._overwrite_checkbox.isChecked()
    assert page._filename_field.text() == ""


def test_destination_dispose(destination_page):
    destination_page.dispose()
    assert destination_page.download_request is None
    assert destination_page._destination_section.isHidden()


def test_destination_browse(destination_page, tmp_path, monkeypatch):
    from xenon.gui.pages.download import QFileDialog

    folder = tmp_path / "chosen"
    folder.mkdir()
    monkeypatch.setattr(QFileDialog, "getExistingDirectory", lambda *args: str(folder))
    destination_page._browse_directory_button.click()
    request = destination_page.download_request
    assert request is not None
    assert request.output_path.parent == folder.resolve()


def test_destination_browse_cancel(destination_page, monkeypatch):
    from xenon.gui.pages.download import QFileDialog

    previous = destination_page._directory_field.text()
    monkeypatch.setattr(QFileDialog, "getExistingDirectory", lambda *args: "")
    destination_page._browse_directory_button.click()
    assert destination_page._directory_field.text() == previous


def wait_download(qtbot, page, manager):
    qtbot.waitUntil(lambda: not page.is_downloading and all(
        manager.can_remove(task.id) for task in manager.get_all()
    ), timeout=5000)


def test_execution_initial(page):
    assert not page.is_downloading
    assert page.download_result is None
    assert page._execution_section.isHidden()
    assert not page._download_button.isEnabled()


def test_execution_success(destination_page, manager, qtbot, download_engine):
    page = destination_page
    request = page.download_request
    assert page._download_button.isEnabled()
    page._download_button.click()
    wait_download(qtbot, page, manager)
    assert page.download_result is not None
    assert request is not None
    assert page.download_result.output_path == request.output_path
    assert page._download_progress.value() == 100
    assert page._download_status.text() == "download complete"
    assert manager.get_all()[0].status == TaskStatus.COMPLETED
    assert download_engine.download.call_count == 1


def test_execution_invalid_destination(destination_page, download_engine, tmp_path):
    (tmp_path / "Example media.mp4").write_bytes(b"existing")
    destination_page.start_download()
    download_engine.download.assert_not_called()
    assert not destination_page._download_button.isEnabled()


def test_execution_failure(destination_page, manager, qtbot, download_engine):
    download_engine.download.side_effect = RuntimeError("<b>failed</b>")
    destination_page.start_download()
    wait_download(qtbot, destination_page, manager)
    assert destination_page.download_result is None
    assert destination_page._result_section.isHidden()
    assert destination_page._download_status.text() == "<b>failed</b>"
    assert destination_page._download_button.isEnabled()
    assert manager.get_all()[0].status == TaskStatus.FAILED


def test_execution_submission_failure(destination_page, download_service, monkeypatch):
    monkeypatch.setattr(download_service, "submit", Mock(side_effect=RuntimeError("submit failed")))
    destination_page.start_download()
    assert not destination_page.is_downloading
    assert destination_page._download_status.text() == "submit failed"
    assert destination_page._download_button.isEnabled()


@pytest.mark.parametrize("dispose", [False, True])
def test_execution_cancellation(destination_page, manager, qtbot, download_engine, dispose):
    page = destination_page
    started = Event()
    def download(request, *, is_cancelled, on_progress):
        on_progress(35)
        started.set()
        wait_for_cancellation(is_cancelled)
        raise OperationCancelledError("cancelled")
    download_engine.download.side_effect = download
    page.start_download()
    qtbot.waitUntil(started.is_set, timeout=5000)
    qtbot.waitUntil(lambda: page._download_progress.value() == 35, timeout=5000)
    assert not page._url_field.isEnabled()
    assert not page._selection_section.isEnabled()
    assert not page._destination_section.isEnabled()
    page.start_download()
    page.set_url(OTHER_URL)
    assert page.url == URL
    if dispose:
        page.dispose()
    else:
        page.cancel_download()
        assert page._download_status.text() == "cancelling download..."
        assert not page._cancel_download_button.isEnabled()
    wait_download(qtbot, page, manager)
    assert manager.get_all()[0].status == TaskStatus.CANCELLED
    assert download_engine.download.call_count == 1
    assert page.download_result is None
    if not dispose:
        assert page._download_status.text() == "download cancelled"
        assert page._url_field.isEnabled()
        assert page._selection_section.isEnabled()
        assert page._destination_section.isEnabled()


def test_execution_late_cancellation(destination_page, manager, qtbot, download_engine):
    started = Event()
    def download(request, *, is_cancelled, on_progress):
        started.set()
        wait_for_cancellation(is_cancelled)
        return DownloadResult(request.url, request.output_path, 1024, 1.0)
    download_engine.download.side_effect = download
    destination_page.start_download()
    qtbot.waitUntil(started.is_set, timeout=5000)
    destination_page.cancel_download()
    wait_download(qtbot, destination_page, manager)
    assert destination_page.download_result is not None
    assert destination_page._download_status.text() == "download complete"


@pytest.fixture
def completed_page(destination_page, manager, qtbot):
    page = destination_page
    page.start_download()
    wait_download(qtbot, page, manager)
    assert page.download_result is not None
    return page


def test_result_initial(page):
    assert page._result_section.isHidden()
    assert not page._open_output_button.isEnabled()
    assert not page._reveal_output_button.isEnabled()


def test_result_summary(completed_page):
    page = completed_page
    result = page.download_result
    assert not page._result_section.isHidden()
    assert page._result_fields["filename"].text() == result.output_path.name
    assert page._result_fields["size"].text() == "1.00 KiB"
    assert page._result_fields["elapsed"].text() == "1.00 seconds"
    assert page._result_fields["path"].text() == str(result.output_path)
    assert all(field.textFormat() == Qt.TextFormat.PlainText
               for field in page._result_fields.values())


@pytest.mark.parametrize("size, expected", [
    (0, "0 B"), (1023, "1023 B"), (1024, "1.00 KiB"),
    (1024**2, "1.00 MiB"), (1024**3, "1.00 GiB"),
    (1024**4, "1.00 TiB"),
])
def test_result_size(size, expected):
    assert DownloadPage._format_result_size(size) == expected


@pytest.mark.parametrize("action", ["source", "extract", "dispose", "download"])
def test_result_invalidation(completed_page, action):
    page = completed_page
    if action == "source":
        page.set_url(OTHER_URL)
    elif action == "extract":
        page.start_extraction()
    elif action == "dispose":
        page.dispose()
    else:
        page.start_download()
    assert page.download_result is None
    assert page._result_section.isHidden()
    assert not page._open_output_button.isEnabled()
    assert not page._reveal_output_button.isEnabled()
    assert all(not field.text() for field in page._result_fields.values())


def test_result_preserved_on_configuration_edit(completed_page):
    page = completed_page
    result = page.download_result
    page._filename_field.setText("another")
    page._method_combo.setCurrentIndex(1)
    assert page.download_result is result
    assert not page._result_section.isHidden()


@pytest.mark.parametrize("action", ["open", "reveal"])
@pytest.mark.parametrize("outcome", ["success", "false", "exception", "missing", "directory"])
def test_result_desktop_action(completed_page, monkeypatch, action, outcome):
    from xenon.gui.pages.download import QDesktopServices, QProcess
    from PySide6.QtCore import QUrl

    page = completed_page
    path = page.download_result.output_path
    if outcome == "directory":
        path.mkdir()
    elif outcome != "missing":
        path.write_bytes(b"media")

    success = outcome == "success"
    launch = Mock(return_value=success if action == "open" else (success, 123))
    if outcome == "exception":
        launch.side_effect = OSError("launch failed")

    if action == "open":
        monkeypatch.setattr(QDesktopServices, "openUrl", launch)
        page._open_output_button.click()
    else:
        monkeypatch.setattr(QProcess, "startDetached", launch)
        page._reveal_output_button.click()

    if outcome in {"missing", "directory"}:
        launch.assert_not_called()
        assert "no longer available" in page._result_message.text()
    else:
        if action == "open":
            launch.assert_called_once_with(QUrl.fromLocalFile(str(path)))
        else:
            launch.assert_called_once_with("explorer.exe", ["/select,", str(path)])
        if success:
            assert "requested" in page._result_message.text()
        elif outcome == "exception":
            assert page._result_message.text() == "launch failed"
        else:
            assert "Unable" in page._result_message.text()

    assert page._download_status.text() == "download complete"
    assert page.download_result is not None
    assert not page._result_section.isHidden()


@pytest.mark.parametrize("yt_ready,ff_ready", [(False, False), (True, False), (False, True), (True, True)])
def test_dependency_readiness(page, manager, qtbot, yt_ready, ff_ready):
    page.set_url(URL)
    page.start_extraction()
    wait_for_idle(qtbot, page, manager)
    page._ytdlp_availability_service = Mock()
    page._ffmpeg_availability_service = Mock()
    page._ytdlp_availability_service.availability.is_available = yt_ready
    page._ffmpeg_availability_service.availability.is_available = ff_ready
    page._update_controls()
    assert page.extraction_dependencies_ready == yt_ready
    assert page.download_dependencies_ready == (yt_ready and ff_ready)
    assert page._extract_button.isEnabled() == yt_ready
