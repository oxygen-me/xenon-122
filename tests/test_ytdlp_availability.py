"""Tests for asynchronous yt-dlp availability discovery."""

from threading import Event, Thread, get_ident
from time import monotonic
from unittest.mock import Mock

import pytest

from PySide6.QtCore import QEventLoop, QTimer

from xenon.core.event_types import (
    FFmpegAvailabilityChanged,
    YtDlpAvailabilityChanged,
)
from xenon.core.events import EventBus
from xenon.core.tool_availability import (
    ToolAvailabilityStatus,
)
from xenon.services.ytdlp_availability import (
    YtDlpAvailabilityService,
)
from xenon.tools.ytdlp_locator import (
    YtDlpInstallation,
    YtDlpLocator,
)


@pytest.fixture
def installation(tmp_path):
    return YtDlpInstallation(
        executable_path=tmp_path / "yt-dlp.exe",
        version="2026.01.15",
        source="managed",
    )


@pytest.fixture
def availability_service(qt_app):
    event_bus = EventBus()

    locator = Mock(spec=YtDlpLocator)
    locator.locate.return_value = None

    service = YtDlpAvailabilityService(
        event_bus=event_bus,
        locator=locator,
    )

    yield service, locator, event_bus

    service.shutdown()

    qt_app.processEvents()

    service.deleteLater()


def wait_until(predicate, timeout=5000):
    deadline = monotonic() + timeout / 1000

    while not predicate():
        if monotonic() >= deadline:
            pytest.fail(
                "Timed out waiting for yt-dlp discovery."
            )

        loop = QEventLoop()

        QTimer.singleShot(10, loop.quit)

        loop.exec()


def wait_for_discovery(service):
    wait_until(
        lambda: not service.availability.is_checking
    )


def test_initial_state(availability_service):
    service, locator, _ = availability_service

    assert (
        service.availability.status
        == ToolAvailabilityStatus.UNCHECKED
    )

    locator.locate.assert_not_called()


def test_check_starts_discovery(
    availability_service,
):
    service, _, _ = availability_service

    assert service.check()
    assert service.availability.is_checking

    wait_for_discovery(service)


def test_available_installation(
    availability_service,
    installation,
):
    service, locator, _ = availability_service

    locator.locate.return_value = installation

    service.check()

    wait_for_discovery(service)

    assert service.availability.is_available

    assert (
        service.availability.installation
        == installation
    )

    assert service.availability.error is None


def test_unavailable_installation(
    availability_service,
):
    service, locator, _ = availability_service

    locator.locate.return_value = None

    service.check()

    wait_for_discovery(service)

    assert (
        service.availability.status
        == ToolAvailabilityStatus.UNAVAILABLE
    )

    assert service.availability.installation is None
    assert service.availability.error is None


def test_discovery_exception(
    availability_service,
):
    service, locator, _ = availability_service

    locator.locate.side_effect = RuntimeError(
        "discovery failed"
    )

    service.check()

    wait_for_discovery(service)

    assert (
        service.availability.status
        == ToolAvailabilityStatus.ERROR
    )

    assert (
        service.availability.error
        == "discovery failed"
    )


def test_check_uses_cached_result(
    availability_service,
):
    service, locator, _ = availability_service

    assert service.check()

    wait_for_discovery(service)

    assert not service.check()

    locator.locate.assert_called_once()


def test_refresh_repeats_discovery(
    availability_service,
):
    service, locator, _ = availability_service

    service.check()

    wait_for_discovery(service)

    assert service.refresh()

    wait_for_discovery(service)

    assert locator.locate.call_count == 2


def test_refresh_updates_availability(
    availability_service,
    installation,
):
    service, locator, _ = availability_service

    service.check()

    wait_for_discovery(service)

    assert not service.availability.is_available

    locator.locate.return_value = installation

    service.refresh()

    wait_for_discovery(service)

    assert service.availability.is_available


def test_refresh_clears_previous_installation(
    availability_service,
    installation,
):
    service, locator, _ = availability_service

    locator.locate.return_value = installation

    service.check()

    wait_for_discovery(service)

    locator.locate.return_value = None

    service.refresh()

    assert service.availability.installation is None

    wait_for_discovery(service)

    assert service.availability.installation is None

    assert (
        service.availability.status
        == ToolAvailabilityStatus.UNAVAILABLE
    )


def test_refresh_recovers_from_error(
    availability_service,
    installation,
):
    service, locator, _ = availability_service

    locator.locate.side_effect = RuntimeError(
        "discovery failed"
    )

    service.check()

    wait_for_discovery(service)

    assert service.availability.error is not None

    locator.locate.side_effect = None
    locator.locate.return_value = installation

    assert service.refresh()
    assert service.availability.error is None

    wait_for_discovery(service)

    assert service.availability.is_available
    assert service.availability.error is None


def test_duplicate_discovery_rejected(
    availability_service,
):
    service, locator, _ = availability_service

    release = Event()

    def discover():
        if not release.wait(timeout=5):
            raise TimeoutError(
                "Test worker timed out."
            )

        return None

    locator.locate.side_effect = discover

    try:
        assert service.check()

        assert not service.check()
        assert not service.refresh()

    finally:
        release.set()

    wait_for_discovery(service)

    locator.locate.assert_called_once()


@pytest.mark.parametrize(
    "final_status",
    [
        ToolAvailabilityStatus.AVAILABLE,
        ToolAvailabilityStatus.UNAVAILABLE,
        ToolAvailabilityStatus.ERROR,
    ],
)
def test_availability_events(
    availability_service,
    installation,
    final_status,
):
    service, locator, event_bus = availability_service

    if final_status == ToolAvailabilityStatus.AVAILABLE:
        locator.locate.return_value = installation

    elif final_status == ToolAvailabilityStatus.ERROR:
        locator.locate.side_effect = RuntimeError(
            "discovery failed"
        )

    else:
        locator.locate.return_value = None

    statuses = []

    event_bus.subscribe(
        YtDlpAvailabilityChanged,
        lambda event: statuses.append(
            service.availability.status
        ),
    )

    service.check()

    wait_for_discovery(service)

    assert statuses == [
        ToolAvailabilityStatus.CHECKING,
        final_status,
    ]


def test_no_ffmpeg_availability_events(
    availability_service,
):
    service, _, event_bus = availability_service

    callback = Mock()

    event_bus.subscribe(
        FFmpegAvailabilityChanged,
        callback,
    )

    service.check()

    wait_for_discovery(service)

    callback.assert_not_called()


def test_discovery_runs_in_background(
    availability_service,
):
    service, locator, _ = availability_service

    owner_thread = get_ident()

    worker_threads = []

    def discover():
        worker_threads.append(get_ident())

        return None

    locator.locate.side_effect = discover

    service.check()

    wait_for_discovery(service)

    assert len(worker_threads) == 1
    assert worker_threads[0] != owner_thread


def test_events_published_on_owner_thread(
    availability_service,
):
    service, _, event_bus = availability_service

    owner_thread = get_ident()

    event_threads = []

    event_bus.subscribe(
        YtDlpAvailabilityChanged,
        lambda event: event_threads.append(
            get_ident()
        ),
    )

    service.check()

    wait_for_discovery(service)

    assert event_threads == [
        owner_thread,
        owner_thread,
    ]


def test_shutdown_prevents_discovery(
    availability_service,
):
    service, locator, _ = availability_service

    assert service.shutdown()

    assert not service.check()
    assert not service.refresh()

    locator.locate.assert_not_called()


def test_shutdown_during_discovery(
    availability_service,
):
    service, locator, _ = availability_service

    release = Event()

    def discover():
        if not release.wait(timeout=5):
            raise TimeoutError(
                "Test worker timed out."
            )

        return None

    locator.locate.side_effect = discover

    try:
        service.check()

        assert not service.shutdown(timeout=0)

        assert not service.refresh()

    finally:
        release.set()

    assert service.shutdown(timeout=5000)


def test_shutdown_during_checking_event(
    availability_service,
):
    service, locator, event_bus = availability_service

    shutdown_results = []

    def on_availability_changed(event):
        if service.availability.is_checking:
            shutdown_results.append(
                service.shutdown(timeout=0)
            )

    event_bus.subscribe(
        YtDlpAvailabilityChanged,
        on_availability_changed,
    )

    assert not service.check()

    assert shutdown_results == [True]

    assert not service.availability.is_checking
    assert service._worker is None

    assert not service.refresh()

    locator.locate.assert_not_called()


def test_reentrant_refresh_rejected(
    availability_service,
):
    service, locator, event_bus = availability_service

    refresh_results = []

    def on_availability_changed(event):
        if service.availability.is_checking:
            refresh_results.append(
                service.refresh()
            )

    event_bus.subscribe(
        YtDlpAvailabilityChanged,
        on_availability_changed,
    )

    assert service.check()

    wait_for_discovery(service)

    assert refresh_results == [False]

    locator.locate.assert_called_once()


@pytest.mark.parametrize(
    "fails",
    [False, True],
)
def test_late_result_ignored_after_shutdown(
    availability_service,
    installation,
    qt_app,
    fails,
):
    service, locator, event_bus = availability_service

    release = Event()

    def discover():
        if not release.wait(timeout=5):
            raise TimeoutError(
                "Test worker timed out."
            )

        if fails:
            raise RuntimeError("discovery failed")

        return installation

    locator.locate.side_effect = discover

    callback = Mock()

    event_bus.subscribe(
        YtDlpAvailabilityChanged,
        callback,
    )

    try:
        assert service.check()

        snapshot = service.availability

        assert not service.shutdown(timeout=0)

    finally:
        release.set()

    assert service.shutdown(timeout=5000)

    qt_app.processEvents()

    assert service.availability is snapshot

    callback.assert_called_once()

    assert service._worker is None


@pytest.mark.parametrize(
    "method_name",
    [
        "check",
        "refresh",
        "shutdown",
    ],
)
def test_wrong_thread_rejected(
    availability_service,
    method_name,
):
    service, locator, _ = availability_service

    errors = []

    def invoke():
        try:
            getattr(service, method_name)()

        except Exception as error:
            errors.append(error)

    thread = Thread(
        target=invoke,
        daemon=True,
    )

    thread.start()
    thread.join(timeout=5)

    assert not thread.is_alive()

    assert len(errors) == 1

    assert isinstance(
        errors[0],
        RuntimeError,
    )

    assert "owning thread" in str(errors[0])

    locator.locate.assert_not_called()