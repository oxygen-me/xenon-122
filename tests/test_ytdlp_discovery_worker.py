"""Tests for the yt-dlp discovery worker."""

from unittest.mock import Mock

import pytest

from xenon.tools.ytdlp_discovery_worker import (
    YtDlpDiscoveryWorker,
)
from xenon.tools.ytdlp_locator import (
    YtDlpInstallation,
    YtDlpLocator,
)


@pytest.fixture
def locator():
    return Mock(spec=YtDlpLocator)


@pytest.fixture
def worker(qt_app, locator):
    return YtDlpDiscoveryWorker(locator)


def test_discovery_returns_installation(
    worker,
    locator,
    tmp_path,
):
    installation = YtDlpInstallation(
        executable_path=tmp_path / "yt-dlp.exe",
        version="2026.01.15",
        source="managed",
    )

    locator.locate.return_value = installation

    completed = Mock()
    failed = Mock()

    worker.signals.completed.connect(completed)
    worker.signals.failed.connect(failed)

    worker.run()

    locator.locate.assert_called_once_with()
    completed.assert_called_once_with(installation)
    failed.assert_not_called()


def test_discovery_returns_none(
    worker,
    locator,
):
    locator.locate.return_value = None

    completed = Mock()
    failed = Mock()

    worker.signals.completed.connect(completed)
    worker.signals.failed.connect(failed)

    worker.run()

    completed.assert_called_once_with(None)
    failed.assert_not_called()


@pytest.mark.parametrize(
    ("error", "message"),
    [
        (
            RuntimeError("discovery failed"),
            "discovery failed",
        ),
        (
            RuntimeError(),
            "RuntimeError",
        ),
        (
            OSError("access denied"),
            "access denied",
        ),
    ],
)
def test_discovery_failure(
    worker,
    locator,
    error,
    message,
):
    locator.locate.side_effect = error

    completed = Mock()
    failed = Mock()

    worker.signals.completed.connect(completed)
    worker.signals.failed.connect(failed)

    worker.run()

    failed.assert_called_once_with(message)
    completed.assert_not_called()


def test_discovery_failure_is_logged(
    worker,
    locator,
    caplog,
):
    locator.locate.side_effect = RuntimeError(
        "discovery failed"
    )

    worker.run()

    assert "yt-dlp discovery failed." in caplog.text