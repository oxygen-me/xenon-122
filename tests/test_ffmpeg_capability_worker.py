"""Tests for FFmpeg capability discovery workers."""

from threading import Event
from unittest.mock import Mock

import pytest

from xenon.core.errors import OperationCancelledError
from xenon.core.ffmpeg_capabilities import (
    FFmpegCapabilities,
)
from xenon.engines.ffmpeg_capability_discovery import (
    FFmpegCapabilityDiscovery,
)
from xenon.tools.ffmpeg_capability_worker import (
    FFmpegCapabilityWorker,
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
def locator(installation):
    locator = Mock(spec=FFmpegLocator)
    locator.locate.return_value = installation

    return locator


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
def cancellation():
    return Event()


@pytest.fixture
def worker(qt_app, locator, cancellation):
    return FFmpegCapabilityWorker(
        locator,
        cancellation,
    )


@pytest.fixture
def signals(worker):
    completed = Mock()
    failed = Mock()
    cancelled = Mock()

    worker.signals.completed.connect(completed)
    worker.signals.failed.connect(failed)
    worker.signals.cancelled.connect(cancelled)

    return completed, failed, cancelled


def test_successful_discovery(
    worker,
    signals,
    installation,
    capabilities,
    discovery,
):
    completed, failed, cancelled = signals

    worker.run()

    completed.assert_called_once_with(
        installation,
        capabilities,
    )

    failed.assert_not_called()
    cancelled.assert_not_called()


def test_locates_once(
    worker,
    locator,
    discovery,
):
    worker.run()

    locator.locate.assert_called_once()


def test_discovers_selected_executable(
    worker,
    installation,
    discovery,
    cancellation,
):
    worker.run()

    discovery.assert_called_once_with(
        installation.ffmpeg_path,
        is_cancelled=cancellation.is_set,
    )


def test_missing_installation(
    worker,
    locator,
    signals,
    discovery,
):
    locator.locate.return_value = None

    completed, failed, cancelled = signals

    worker.run()

    completed.assert_called_once_with(
        None,
        None,
    )

    discovery.assert_not_called()
    failed.assert_not_called()
    cancelled.assert_not_called()


def test_locator_failure(
    worker,
    locator,
    signals,
    discovery,
):
    locator.locate.side_effect = RuntimeError(
        "Locator failed."
    )

    completed, failed, cancelled = signals

    worker.run()

    failed.assert_called_once_with(
        "Locator failed."
    )

    completed.assert_not_called()
    cancelled.assert_not_called()
    discovery.assert_not_called()


def test_discovery_failure(
    worker,
    signals,
    discovery,
):
    discovery.side_effect = RuntimeError(
        "Discovery failed."
    )

    completed, failed, cancelled = signals

    worker.run()

    failed.assert_called_once_with(
        "Discovery failed."
    )

    completed.assert_not_called()
    cancelled.assert_not_called()


def test_empty_error_message(
    worker,
    signals,
    discovery,
):
    discovery.side_effect = RuntimeError()

    completed, failed, cancelled = signals

    worker.run()

    failed.assert_called_once_with(
        "RuntimeError"
    )

    completed.assert_not_called()
    cancelled.assert_not_called()


def test_cancel_before_discovery(
    worker,
    locator,
    cancellation,
    signals,
    discovery,
):
    cancellation.set()

    completed, failed, cancelled = signals

    worker.run()

    cancelled.assert_called_once_with()

    locator.locate.assert_not_called()
    discovery.assert_not_called()

    completed.assert_not_called()
    failed.assert_not_called()


def test_cancel_after_location(
    worker,
    locator,
    installation,
    cancellation,
    signals,
    discovery,
):
    def locate():
        cancellation.set()
        return installation

    locator.locate.side_effect = locate

    completed, failed, cancelled = signals

    worker.run()

    cancelled.assert_called_once_with()

    discovery.assert_not_called()
    completed.assert_not_called()
    failed.assert_not_called()


def test_cancel_during_discovery(
    worker,
    signals,
    discovery,
):
    discovery.side_effect = OperationCancelledError(
        "Cancelled."
    )

    completed, failed, cancelled = signals

    worker.run()

    cancelled.assert_called_once_with()

    completed.assert_not_called()
    failed.assert_not_called()


def test_cancel_after_discovery(
    worker,
    capabilities,
    cancellation,
    signals,
    discovery,
):
    def discover(*args, **kwargs):
        cancellation.set()
        return capabilities

    discovery.side_effect = discover

    completed, failed, cancelled = signals

    worker.run()

    cancelled.assert_called_once_with()

    completed.assert_not_called()
    failed.assert_not_called()