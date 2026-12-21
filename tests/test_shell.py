"""Tests for application shell integration."""

from unittest.mock import Mock

import pytest

from PySide6.QtGui import QCloseEvent

from xenon.core.capability_availability import (
    FFmpegCapabilityAvailability,
)
from xenon.services.torrent import TorrentService
from xenon.core.events import EventBus
from xenon.core.tasks import Task, TaskManager
from xenon.core.tool_availability import FFmpegAvailability
from xenon.gui.navigation import PageId
from xenon.services.download import DownloadService
from xenon.services.remote_extraction import RemoteExtractionService
from xenon.gui.pages.download import DownloadPage
from xenon.gui.pages.convert import ConvertPage
from xenon.gui.shell import Shell
from xenon.services.conversion import ConversionService
from xenon.services.ffmpeg_availability import (
    FFmpegAvailabilityService,
)
from xenon.services.ffmpeg_capabilities import (
    FFmpegCapabilityService,
)
from xenon.services.media_probe import MediaProbeService

from xenon.core.tool_availability import YtDlpAvailability
from xenon.services.ytdlp_availability import (
    YtDlpAvailabilityService,
)


@pytest.fixture
def shell_context(qt_app):
    event_bus = EventBus()
    manager = TaskManager(event_bus)

    media_probe_service = Mock(
        spec=MediaProbeService
    )

    availability_service = Mock(
        spec=FFmpegAvailabilityService
    )

    availability_service.availability = (
        FFmpegAvailability()
    )

    availability_service.shutdown.return_value = True

    capability_service = Mock(
        spec=FFmpegCapabilityService
    )

    capability_service.availability = (
        FFmpegCapabilityAvailability()
    )

    capability_service.shutdown.return_value = True

    conversion_service = Mock(
        spec=ConversionService
    )

    ytdlp_availability_service = Mock(
        spec=YtDlpAvailabilityService
    )

    ytdlp_availability_service.availability = (
        YtDlpAvailability()
    )

    ytdlp_availability_service.shutdown.return_value = True

    torrent_service = Mock(spec=TorrentService)
    torrent_service.snapshots.return_value = ()
    torrent_service.pending_ids.return_value = frozenset()

    shell = Shell(
        event_bus=event_bus,
        task_manager=manager,
        media_probe_service=media_probe_service,
        ffmpeg_availability_service=availability_service,
        ffmpeg_capability_service=capability_service,
        conversion_service=conversion_service,
        ytdlp_availability_service=ytdlp_availability_service,
        extraction_service=Mock(spec=RemoteExtractionService),
        download_service=Mock(spec=DownloadService),
        torrent_service=torrent_service,
    )

    yield (
        shell,
        manager,
        availability_service,
        capability_service,
        conversion_service,
    )

    availability_service.shutdown.side_effect = None
    availability_service.shutdown.return_value = True

    capability_service.shutdown.side_effect = None
    capability_service.shutdown.return_value = True

    ytdlp_availability_service.shutdown.side_effect = None
    ytdlp_availability_service.shutdown.return_value = True

    shell.close()
    shell.deleteLater()

    manager.shutdown()


def test_conversion_page_registered(shell_context):
    shell, *_ = shell_context

    assert shell._workspace.has_page(PageId.CONVERT)


def test_registered_conversion_page_type(shell_context):
    shell, *_ = shell_context

    assert isinstance(
        shell._convert_page,
        ConvertPage,
    )


def test_conversion_service_injected(shell_context):
    shell, _, _, _, service = shell_context

    assert (
        shell._convert_page._conversion_service
        is service
    )


def test_capability_service_injected(shell_context):
    shell, _, _, service, _ = shell_context

    assert (
        shell._convert_page._capability_service
        is service
    )


def test_task_manager_shared(shell_context):
    shell, manager, *_ = shell_context

    assert (
        shell._convert_page._task_manager
        is manager
    )


def test_existing_pages_remain_registered(shell_context):
    shell, *_ = shell_context

    for page_id in (
        PageId.HOME,
        PageId.INSPECT,
        PageId.TASKS,
    ):
        assert shell._workspace.has_page(page_id)


def test_unimplemented_pages_not_registered(shell_context):
    shell, *_ = shell_context

    for page_id in (
        PageId.LIBRARY,
        PageId.SETTINGS,
    ):
        assert not shell._workspace.has_page(page_id)


def test_capability_discovery_is_lazy(shell_context):
    _, _, _, service, _ = shell_context

    service.check.assert_not_called()
    service.refresh.assert_not_called()


def test_conversion_navigation_checks_capabilities(
    shell_context,
):
    shell, _, _, service, _ = shell_context

    shell.navigate(PageId.CONVERT)

    service.check.assert_called_once_with()


def test_home_navigation_does_not_check_capabilities(
    shell_context,
):
    shell, _, _, service, _ = shell_context

    shell.navigate(PageId.HOME)

    service.check.assert_not_called()


def test_inspect_navigation_does_not_check_capabilities(
    shell_context,
):
    shell, _, _, service, _ = shell_context

    shell.navigate(PageId.INSPECT)

    service.check.assert_not_called()


def test_home_conversion_quick_action(shell_context):
    shell, _, _, service, _ = shell_context

    shell._home_page._convert_button.click()

    service.check.assert_called_once_with()


def test_sidebar_conversion_navigation(shell_context):
    shell, _, _, service, _ = shell_context

    shell._sidebar.page_requested.emit(
        PageId.CONVERT
    )

    service.check.assert_called_once_with()


def test_conversion_page_persists_across_navigation(
    shell_context,
    tmp_path,
):
    shell, *_ = shell_context

    page = shell._convert_page

    path = tmp_path / "input.mkv"
    path.write_bytes(b"media")

    shell.navigate(PageId.CONVERT)

    page.select_file(path)

    shell.navigate(PageId.HOME)
    shell.navigate(PageId.CONVERT)

    assert shell._convert_page is page
    assert page.input_path == path.resolve()


def test_unregistered_navigation_ignored(shell_context):
    shell, _, _, service, _ = shell_context

    shell.navigate(PageId.LIBRARY)

    service.check.assert_not_called()


def test_shutdown_stops_availability_service(
    shell_context,
):
    shell, _, service, _, _ = shell_context

    event = QCloseEvent()

    shell.closeEvent(event)

    service.shutdown.assert_called_once_with(
        timeout=0
    )

    assert event.isAccepted()


def test_shutdown_stops_capability_service(
    shell_context,
):
    shell, _, _, service, _ = shell_context

    event = QCloseEvent()

    shell.closeEvent(event)

    service.shutdown.assert_called_once_with(
        timeout=0
    )

    assert event.isAccepted()


def test_shutdown_disposes_conversion_page(
    shell_context,
):
    shell, *_ = shell_context

    subscriptions = (
        shell._convert_page._task_subscriptions
    )

    capability_subscription = (
        shell._convert_page._capability_subscription
    )

    shell.closeEvent(QCloseEvent())

    assert all(
        not subscription.active
        for subscription in subscriptions
    )

    assert not capability_subscription.active


def test_shutdown_waits_for_capability_discovery(
    shell_context,
):
    shell, _, _, service, _ = shell_context

    service.shutdown.return_value = False

    event = QCloseEvent()

    shell.closeEvent(event)

    assert not event.isAccepted()
    assert shell._shutdown_timer.isActive()
    assert shell._closing


def test_shutdown_completes_after_discovery_stops(
    shell_context,
):
    shell, _, _, service, _ = shell_context

    service.shutdown.side_effect = [
        False,
        True,
    ]

    first = QCloseEvent()
    second = QCloseEvent()

    shell.closeEvent(first)
    shell.closeEvent(second)

    assert not first.isAccepted()
    assert second.isAccepted()

    assert not shell._shutdown_timer.isActive()


def test_shutdown_attempts_both_discovery_services(
    shell_context,
):
    (
        shell,
        _,
        availability_service,
        capability_service,
        _,
    ) = shell_context

    availability_service.shutdown.return_value = False

    event = QCloseEvent()

    shell.closeEvent(event)

    availability_service.shutdown.assert_called_once_with(
        timeout=0
    )

    capability_service.shutdown.assert_called_once_with(
        timeout=0
    )

    assert not event.isAccepted()


def test_shutdown_defers_page_disposal(shell_context):
    shell, _, _, service, _ = shell_context

    service.shutdown.return_value = False

    subscriptions = (
        shell._convert_page._task_subscriptions
    )

    shell.closeEvent(QCloseEvent())

    assert all(
        subscription.active
        for subscription in subscriptions
    )


def test_navigation_blocked_during_shutdown(
    shell_context,
):
    shell, _, _, service, _ = shell_context

    service.shutdown.return_value = False

    shell.closeEvent(QCloseEvent())

    shell.navigate(PageId.CONVERT)

    service.check.assert_not_called()


def test_shutdown_disables_navigation(shell_context):
    shell, *_ = shell_context

    shell.closeEvent(QCloseEvent())

    assert not shell._sidebar.isEnabled()
    assert not shell._workspace.isEnabled()


def test_conversion_task_updates_home_metrics(
    shell_context,
    tmp_path,
):
    shell, manager, _, _, _ = shell_context

    task = Task(name="Convert input.mkv")

    manager.register(task)
    manager.start(task.id)

    assert shell._home_page._active_card.value == "1"

    manager.complete(task.id)

    assert shell._home_page._active_card.value == "0"
    assert shell._home_page._completed_card.value == "1"


def test_shutdown_waits_for_task_manager(
    shell_context,
    monkeypatch,
):
    shell, manager, *_ = shell_context

    with monkeypatch.context() as patch:
        shutdown = Mock(return_value=False)

        patch.setattr(
            manager,
            "shutdown",
            shutdown,
        )

        event = QCloseEvent()

        shell.closeEvent(event)

        shutdown.assert_called_once_with(timeout=0)

        assert not event.isAccepted()
        assert shell._shutdown_timer.isActive()

        assert not shell._convert_page._disposed


def test_shutdown_checks_discovery_while_tasks_running(
    shell_context,
    monkeypatch,
):
    (
        shell,
        manager,
        availability_service,
        capability_service,
        _,
    ) = shell_context

    with monkeypatch.context() as patch:
        patch.setattr(
            manager,
            "shutdown",
            Mock(return_value=False),
        )

        event = QCloseEvent()

        shell.closeEvent(event)

        availability_service.shutdown.assert_called_once_with(
            timeout=0
        )

        capability_service.shutdown.assert_called_once_with(
            timeout=0
        )

        assert not event.isAccepted()


def test_shutdown_disposes_page_after_tasks_stop(
    shell_context,
    monkeypatch,
):
    shell, manager, *_ = shell_context

    with monkeypatch.context() as patch:
        shutdown = Mock(
            side_effect=[False, True]
        )

        patch.setattr(
            manager,
            "shutdown",
            shutdown,
        )

        first = QCloseEvent()
        second = QCloseEvent()

        shell.closeEvent(first)

        assert not first.isAccepted()
        assert not shell._convert_page._disposed

        shell.closeEvent(second)

        assert second.isAccepted()
        assert shell._convert_page._disposed

        assert not shell._shutdown_timer.isActive()

        assert shutdown.call_count == 2


def test_shutdown_releases_conversion_subscriptions(
    shell_context,
):
    shell, *_ = shell_context

    page = shell._convert_page

    event = QCloseEvent()

    shell.closeEvent(event)

    assert event.isAccepted()

    assert page._disposed

    assert page._task_subscriptions == ()

    assert page._capability_subscription is None

    assert not page._capabilities_pending


def test_ytdlp_availability_service_injected(
    shell_context,
):
    shell, *_ = shell_context

    assert isinstance(
        shell._ytdlp_availability_service,
        YtDlpAvailabilityService,
    )


def test_ytdlp_discovery_not_started_during_construction(
    shell_context,
):
    shell, *_ = shell_context

    service = shell._ytdlp_availability_service

    service.check.assert_not_called()
    service.refresh.assert_not_called()


@pytest.mark.parametrize(
    "page_id",
    [
        PageId.HOME,
        PageId.INSPECT,
        PageId.CONVERT,
        PageId.TASKS,
    ],
)
def test_navigation_does_not_start_ytdlp_discovery(
    shell_context,
    page_id,
):
    shell, *_ = shell_context

    service = shell._ytdlp_availability_service

    shell.navigate(page_id)

    service.check.assert_not_called()
    service.refresh.assert_not_called()


def test_shutdown_stops_ytdlp_availability_service(
    shell_context,
):
    shell, *_ = shell_context

    service = shell._ytdlp_availability_service

    event = QCloseEvent()

    shell.closeEvent(event)

    service.shutdown.assert_called_once_with(
        timeout=0
    )

    assert event.isAccepted()


def test_shutdown_waits_for_ytdlp_discovery(
    shell_context,
):
    shell, *_ = shell_context

    service = shell._ytdlp_availability_service

    service.shutdown.return_value = False

    event = QCloseEvent()

    shell.closeEvent(event)

    assert not event.isAccepted()
    assert shell._closing
    assert shell._shutdown_timer.isActive()

    assert not shell._sidebar.isEnabled()
    assert not shell._workspace.isEnabled()


def test_shutdown_completes_after_ytdlp_discovery(
    shell_context,
):
    shell, *_ = shell_context

    service = shell._ytdlp_availability_service

    service.shutdown.side_effect = [
        False,
        True,
    ]

    first = QCloseEvent()
    second = QCloseEvent()

    shell.closeEvent(first)

    assert not first.isAccepted()
    assert shell._shutdown_timer.isActive()

    shell.closeEvent(second)

    assert second.isAccepted()
    assert not shell._shutdown_timer.isActive()

    assert service.shutdown.call_count == 2


def test_ytdlp_shutdown_defers_page_disposal(
    shell_context,
):
    shell, *_ = shell_context

    service = shell._ytdlp_availability_service

    service.shutdown.return_value = False

    page = shell._convert_page

    subscriptions = page._task_subscriptions

    shell.closeEvent(QCloseEvent())

    assert not page._disposed

    assert all(
        subscription.active
        for subscription in subscriptions
    )

    assert page._capability_subscription.active


def test_ytdlp_shutdown_releases_page_subscriptions(
    shell_context,
):
    shell, *_ = shell_context

    service = shell._ytdlp_availability_service

    service.shutdown.side_effect = [
        False,
        True,
    ]

    page = shell._convert_page

    subscriptions = page._task_subscriptions

    capability_subscription = (
        page._capability_subscription
    )

    shell.closeEvent(QCloseEvent())

    assert not page._disposed

    event = QCloseEvent()

    shell.closeEvent(event)

    assert event.isAccepted()
    assert page._disposed

    assert all(
        not subscription.active
        for subscription in subscriptions
    )

    assert not capability_subscription.active


def test_ytdlp_shutdown_attempted_while_tasks_running(
    shell_context,
    monkeypatch,
):
    shell, manager, *_ = shell_context

    service = shell._ytdlp_availability_service

    with monkeypatch.context() as patch:
        patch.setattr(
            manager,
            "shutdown",
            Mock(return_value=False),
        )

        event = QCloseEvent()

        shell.closeEvent(event)

        service.shutdown.assert_called_once_with(
            timeout=0
        )

        assert not event.isAccepted()


@pytest.mark.parametrize(
    "service_index",
    [2, 3],
)
def test_ytdlp_shutdown_attempted_while_ffmpeg_running(
    shell_context,
    service_index,
):
    shell, *_ = shell_context

    ffmpeg_service = shell_context[service_index]

    ffmpeg_service.shutdown.return_value = False

    service = shell._ytdlp_availability_service

    event = QCloseEvent()

    shell.closeEvent(event)

    service.shutdown.assert_called_once_with(
        timeout=0
    )

    assert not event.isAccepted()


def test_all_shutdown_operations_attempted_when_ytdlp_busy(
    shell_context,
    monkeypatch,
):
    (
        shell,
        manager,
        availability_service,
        capability_service,
        _,
    ) = shell_context

    ytdlp_service = shell._ytdlp_availability_service

    ytdlp_service.shutdown.return_value = False

    with monkeypatch.context() as patch:
        task_shutdown = Mock(return_value=True)

        patch.setattr(
            manager,
            "shutdown",
            task_shutdown,
        )

        event = QCloseEvent()

        shell.closeEvent(event)

        for shutdown in (
            task_shutdown,
            availability_service.shutdown,
            capability_service.shutdown,
            ytdlp_service.shutdown,
        ):
            shutdown.assert_called_once_with(
                timeout=0
            )

        assert not event.isAccepted()

def test_download_page_registered_and_injected(shell_context):
    shell, manager, *_ = shell_context
    page = shell._download_page
    assert isinstance(page, DownloadPage)
    assert shell._workspace.has_page(PageId.DOWNLOAD)
    assert page._task_manager is manager
    assert page._download_service is shell._download_service


def test_download_navigation_checks_dependencies(shell_context):
    shell, _, ffmpeg, _, _ = shell_context
    shell.navigate(PageId.DOWNLOAD)
    shell._ytdlp_availability_service.check.assert_called_once_with()
    ffmpeg.check.assert_called_once_with()


def test_download_disposed_on_shutdown(shell_context):
    shell, *_ = shell_context
    shell.closeEvent(QCloseEvent())
    assert shell._download_page._disposed
    assert all(not sub.active for sub in shell._download_page._dependency_subscriptions)



def test_torrent_page_registered(shell_context):
    shell, *_ = shell_context
    assert shell._workspace.has_page(PageId.TORRENT)
    assert shell._torrent_timer.isActive()


def test_torrent_registration_dispatch(shell_context):
    shell, *_ = shell_context
    request = object()
    shell._torrent_page.registration_requested.emit(request)
    shell._torrent_service.register.assert_called_once_with(request)
    shell._torrent_service.action.assert_not_called()


def test_torrent_action_dispatch(shell_context):
    shell, *_ = shell_context
    shell._torrent_page.action_requested.emit("start", "id")
    shell._torrent_service.action.assert_called_once_with("start", "id")


def test_torrent_poll(shell_context):
    shell, *_ = shell_context
    shell._poll_torrents()
    shell._torrent_service.poll.assert_called_once_with()


def test_torrent_registration_error(shell_context):
    from xenon.core.errors import ValidationError
    shell, *_ = shell_context
    shell._torrent_service.register.side_effect = ValidationError("invalid torrent")
    shell._register_torrent(object())
    assert shell._torrent_page._operation_error.text() == "invalid torrent"


def test_torrent_shutdown(shell_context):
    shell, *_ = shell_context
    shell.closeEvent(QCloseEvent())
    assert not shell._torrent_timer.isActive()
    shell._torrent_service.close.assert_called_once_with()
    assert shell._torrent_page._disposed


def test_torrent_selection_dispatch(shell_context):
    shell, *_ = shell_context
    shell._torrent_page.selection_requested.emit("id", (0,))
    shell._torrent_service.select_files.assert_called_once_with("id", (0,))
    shell._torrent_service.action.assert_not_called()


@pytest.mark.parametrize("action", ["inspect", "convert"])
def test_library_dispatch(shell_context, tmp_path, monkeypatch, action):
    shell, *_ = shell_context
    path = tmp_path / "media.mp4"
    path.touch()
    library = Mock()
    monkeypatch.setattr(shell, "_library_page", library)
    target = shell._inspect_page if action == "inspect" else shell._convert_page
    select = Mock()
    monkeypatch.setattr(target, "select_file", select)
    start = Mock()
    if action == "inspect":
        monkeypatch.setattr(target, "start_inspection", start)
    getattr(shell, f"_{action}_library_file")(path)
    select.assert_called_once_with(path)
    assert shell._sidebar.current_page == (PageId.INSPECT if action == "inspect" else PageId.CONVERT)
    if action == "inspect":
        start.assert_called_once_with()
