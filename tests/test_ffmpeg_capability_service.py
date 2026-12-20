"""Tests for asynchronous FFmpeg capability discovery."""

from threading import Event, Thread, get_ident
from time import monotonic
from unittest.mock import Mock

import pytest

from PySide6.QtCore import QEventLoop, QTimer

from xenon.core.event_types import (
    FFmpegCapabilitiesChanged,
)
from xenon.core.events import EventBus
from xenon.core.ffmpeg_capabilities import (
    FFmpegCapabilities,
)
from xenon.core.tool_availability import (
    ToolAvailabilityStatus,
)
from xenon.engines.ffmpeg_capability_discovery import (
    FFmpegCapabilityDiscovery,
)
from xenon.services.ffmpeg_capabilities import (
    FFmpegCapabilityService,
)
from xenon.tools.ffmpeg_locator import (
    FFmpegInstallation,
    FFmpegLocator,
)


@pytest.fixture
def installation(tmp_path):
    return FFmpegInstallation(
        directory=tmp_path,
        ffmpeg_path=tmp_path / "ffmpeg.exe",
        ffprobe_path=tmp_path / "ffprobe.exe",
        source="path",
    )


@pytest.fixture
def capabilities():
    return FFmpegCapabilities(
        hardware_accelerators=("cuda",),
    )


@pytest.fixture
def discovery(monkeypatch, capabilities):
    discover = Mock(return_value=capabilities)

    monkeypatch.setattr(
        FFmpegCapabilityDiscovery,
        "discover_executable",
        discover,
    )

    return discover


@pytest.fixture
def capability_service(
    qt_app,
    installation,
    discovery,
):
    event_bus = EventBus()

    locator = Mock(spec=FFmpegLocator)
    locator.locate.return_value = installation

    service = FFmpegCapabilityService(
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
                "Timed out waiting for capability discovery."
            )

        loop = QEventLoop()

        QTimer.singleShot(10, loop.quit)

        loop.exec()


def wait_for_discovery(service):
    wait_until(
        lambda: not service.availability.is_checking
    )


def test_initial_state(
    capability_service,
    discovery,
):
    service, locator, _ = capability_service

    assert (
        service.availability.status
        == ToolAvailabilityStatus.UNCHECKED
    )

    locator.locate.assert_not_called()
    discovery.assert_not_called()


def test_check_starts_discovery(
    capability_service,
):
    service, _, _ = capability_service

    assert service.check()
    assert service.availability.is_checking

    wait_for_discovery(service)


def test_successful_discovery(
    capability_service,
    installation,
    capabilities,
):
    service, _, _ = capability_service

    service.check()

    wait_for_discovery(service)

    assert service.availability.is_available

    assert (
        service.availability.installation
        == installation
    )

    assert (
        service.availability.capabilities
        is capabilities
    )


def test_unavailable_installation(
    capability_service,
    discovery,
):
    service, locator, _ = capability_service

    locator.locate.return_value = None

    service.check()

    wait_for_discovery(service)

    assert (
        service.availability.status
        == ToolAvailabilityStatus.UNAVAILABLE
    )

    assert service.availability.capabilities is None
    assert service.availability.error is None

    discovery.assert_not_called()


def test_discovery_exception(
    capability_service,
    discovery,
):
    service, _, _ = capability_service

    discovery.side_effect = RuntimeError(
        "Discovery failed."
    )

    service.check()

    wait_for_discovery(service)

    assert (
        service.availability.status
        == ToolAvailabilityStatus.ERROR
    )

    assert (
        service.availability.error
        == "Discovery failed."
    )

    assert service.availability.capabilities is None


def test_locator_exception(
    capability_service,
    discovery,
):
    service, locator, _ = capability_service

    locator.locate.side_effect = RuntimeError(
        "Locator failed."
    )

    service.check()

    wait_for_discovery(service)

    assert (
        service.availability.status
        == ToolAvailabilityStatus.ERROR
    )

    assert (
        service.availability.error
        == "Locator failed."
    )

    discovery.assert_not_called()


def test_check_uses_cached_result(
    capability_service,
    discovery,
):
    service, locator, _ = capability_service

    assert service.check()

    wait_for_discovery(service)

    assert not service.check()

    locator.locate.assert_called_once()
    discovery.assert_called_once()


def test_refresh_repeats_discovery(
    capability_service,
    discovery,
):
    service, locator, _ = capability_service

    service.check()

    wait_for_discovery(service)

    assert service.refresh()

    wait_for_discovery(service)

    assert locator.locate.call_count == 2
    assert discovery.call_count == 2


def test_refresh_updates_capabilities(
    capability_service,
    discovery,
):
    service, _, _ = capability_service

    service.check()

    wait_for_discovery(service)

    updated = FFmpegCapabilities(
        hardware_accelerators=("d3d11va",),
    )

    discovery.return_value = updated

    service.refresh()

    wait_for_discovery(service)

    assert (
        service.availability.capabilities
        is updated
    )


def test_refresh_clears_previous_capabilities(
    capability_service,
):
    service, locator, _ = capability_service

    service.check()

    wait_for_discovery(service)

    assert service.availability.is_available

    locator.locate.return_value = None

    service.refresh()

    assert service.availability.is_checking
    assert service.availability.capabilities is None
    assert service.availability.installation is None

    wait_for_discovery(service)

    assert (
        service.availability.status
        == ToolAvailabilityStatus.UNAVAILABLE
    )

    assert service.availability.capabilities is None


def test_refresh_recovers_from_failure(
    capability_service,
    discovery,
    capabilities,
):
    service, _, _ = capability_service

    discovery.side_effect = RuntimeError(
        "Discovery failed."
    )

    service.check()

    wait_for_discovery(service)

    assert (
        service.availability.status
        == ToolAvailabilityStatus.ERROR
    )

    discovery.side_effect = None
    discovery.return_value = capabilities

    service.refresh()

    wait_for_discovery(service)

    assert service.availability.is_available
    assert service.availability.error is None


def test_duplicate_discovery_rejected(
    capability_service,
    discovery,
    capabilities,
):
    service, _, _ = capability_service

    release = Event()

    def discover(*args, **kwargs):
        if not release.wait(timeout=5):
            raise TimeoutError(
                "Test worker timed out."
            )

        return capabilities

    discovery.side_effect = discover

    try:
        assert service.check()

        assert not service.check()
        assert not service.refresh()

    finally:
        release.set()

    wait_for_discovery(service)

    discovery.assert_called_once()


def test_capability_events(
    capability_service,
):
    service, _, event_bus = capability_service

    statuses = []

    event_bus.subscribe(
        FFmpegCapabilitiesChanged,
        lambda event: statuses.append(
            service.availability.status
        ),
    )

    service.check()

    wait_for_discovery(service)

    assert statuses == [
        ToolAvailabilityStatus.CHECKING,
        ToolAvailabilityStatus.AVAILABLE,
    ]


def test_error_events(
    capability_service,
    discovery,
):
    service, _, event_bus = capability_service

    statuses = []

    discovery.side_effect = RuntimeError(
        "Discovery failed."
    )

    event_bus.subscribe(
        FFmpegCapabilitiesChanged,
        lambda event: statuses.append(
            service.availability.status
        ),
    )

    service.check()

    wait_for_discovery(service)

    assert statuses == [
        ToolAvailabilityStatus.CHECKING,
        ToolAvailabilityStatus.ERROR,
    ]


def test_discovery_runs_in_background(
    capability_service,
    discovery,
    capabilities,
):
    service, _, _ = capability_service

    owner_thread = get_ident()
    worker_threads = []

    def discover(*args, **kwargs):
        worker_threads.append(get_ident())

        return capabilities

    discovery.side_effect = discover

    service.check()

    wait_for_discovery(service)

    assert len(worker_threads) == 1

    assert worker_threads[0] != owner_thread


def test_events_published_on_owner_thread(
    capability_service,
):
    service, _, event_bus = capability_service

    owner_thread = get_ident()
    event_threads = []

    event_bus.subscribe(
        FFmpegCapabilitiesChanged,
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
    capability_service,
    discovery,
):
    service, locator, _ = capability_service

    assert service.shutdown()

    assert not service.check()
    assert not service.refresh()

    locator.locate.assert_not_called()
    discovery.assert_not_called()


def test_shutdown_during_discovery(
    capability_service,
    discovery,
    capabilities,
):
    service, _, _ = capability_service

    entered = Event()
    release = Event()

    def discover(*args, **kwargs):
        entered.set()

        if not release.wait(timeout=5):
            raise TimeoutError(
                "Test worker timed out."
            )

        return capabilities

    discovery.side_effect = discover

    try:
        assert service.check()

        assert entered.wait(timeout=5)

        assert not service.shutdown(timeout=0)

        assert not service.refresh()

    finally:
        release.set()

    assert service.shutdown(timeout=5000)


def test_shutdown_requests_cancellation(
    capability_service,
    discovery,
    capabilities,
):
    service, _, _ = capability_service

    entered = Event()
    release = Event()
    cancellation_states = []

    def discover(*args, is_cancelled, **kwargs):
        entered.set()

        if not release.wait(timeout=5):
            raise TimeoutError(
                "Test worker timed out."
            )

        cancellation_states.append(
            is_cancelled()
        )

        return capabilities

    discovery.side_effect = discover

    try:
        assert service.check()

        assert entered.wait(timeout=5)

        assert not service.shutdown(timeout=0)

    finally:
        release.set()

    assert service.shutdown(timeout=5000)

    assert cancellation_states == [True]


def test_shutdown_ignores_late_results(
    capability_service,
    qt_app,
):
    service, _, event_bus = capability_service

    statuses = []

    event_bus.subscribe(
        FFmpegCapabilitiesChanged,
        lambda event: statuses.append(
            service.availability.status
        ),
    )

    service.check()

    assert service.shutdown(timeout=5000)

    qt_app.processEvents()

    assert statuses == [
        ToolAvailabilityStatus.CHECKING,
    ]

    assert not service.availability.is_available


@pytest.mark.parametrize(
    "method_name",
    ["check", "refresh", "shutdown"],
)
def test_methods_require_owner_thread(
    capability_service,
    method_name,
):
    service, _, _ = capability_service

    errors = []

    def invoke():
        try:
            getattr(service, method_name)()

        except Exception as error:
            errors.append(error)

    thread = Thread(target=invoke)

    thread.start()
    thread.join(timeout=5)

    assert not thread.is_alive()

    assert len(errors) == 1
    assert isinstance(errors[0], RuntimeError)

    assert "owning thread" in str(errors[0])


def test_shutdown_from_checking_event(
    capability_service,
    discovery,
):
    service, locator, event_bus = capability_service

    def on_changed(event):
        if service.availability.is_checking:
            service.shutdown()

    event_bus.subscribe(
        FFmpegCapabilitiesChanged,
        on_changed,
    )

    assert not service.check()

    locator.locate.assert_not_called()
    discovery.assert_not_called()

    assert not service.refresh()


def test_missing_capability_result(
    capability_service,
    discovery,
):
    service, _, _ = capability_service

    discovery.return_value = None

    service.check()

    wait_for_discovery(service)

    assert (
        service.availability.status
        == ToolAvailabilityStatus.ERROR
    )

    assert not service.availability.is_available