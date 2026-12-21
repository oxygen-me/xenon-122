"""Native integration tests for managed tool discovery."""

import subprocess
import sys
import time

from threading import enumerate as enumerate_threads
from unittest.mock import Mock

import pytest

from xenon.core.errors import (
    FFmpegCapabilityError,
    FFmpegExecutionError,
    OperationCancelledError,
)
from xenon.engines.ffmpeg_capability_discovery import (
    FFmpegCapabilityDiscovery,
)
from xenon.tools.ffmpeg_locator import FFmpegLocator
from xenon.tools.managed_capture import run_managed
from xenon.tools.ytdlp_locator import YtDlpLocator


TIMEOUT = 10


def python_command(
    source: str,
    *arguments: str,
) -> list[str]:
    return [
        sys.executable,
        "-u",
        "-c",
        source,
        *arguments,
    ]


def assert_no_capture_threads():
    names = {
        thread.name
        for thread in enumerate_threads()
    }

    assert not names.intersection(
        {
            "managed-capture-stdout",
            "managed-capture-stderr",
        }
    )


def install_capture_adapter(
    monkeypatch,
    target,
    source,
):
    def capture(command, **kwargs):
        return run_managed(
            python_command(source),
            **kwargs,
        )

    monkeypatch.setattr(
        target,
        capture,
    )


@pytest.fixture
def discovery():
    return FFmpegCapabilityDiscovery(
        Mock(spec=FFmpegLocator)
    )


@pytest.mark.parametrize(
    "name",
    ["ffmpeg", "ffprobe"],
)
def test_native_ffmpeg_validation(
    monkeypatch,
    tmp_path,
    name,
):
    install_capture_adapter(
        monkeypatch,
        "xenon.tools.ffmpeg_locator.run_managed",
        f"print('{name} version 9.1')",
    )

    assert FFmpegLocator._validate_executable(
        tmp_path / f"{name}.exe",
        name,
    )

    assert_no_capture_threads()


def test_native_ffmpeg_validation_failure(
    monkeypatch,
    tmp_path,
):
    install_capture_adapter(
        monkeypatch,
        "xenon.tools.ffmpeg_locator.run_managed",
        "raise SystemExit(7)",
    )

    assert not FFmpegLocator._validate_executable(
        tmp_path / "ffmpeg.exe",
        "ffmpeg",
    )

    assert_no_capture_threads()


def test_native_ytdlp_validation(
    monkeypatch,
    tmp_path,
):
    executable = tmp_path / "yt-dlp.exe"
    executable.touch()

    install_capture_adapter(
        monkeypatch,
        "xenon.tools.ytdlp_locator.run_managed",
        "print('2026.01.15')",
    )

    installation = YtDlpLocator._validate_executable(
        executable,
        "configured",
    )

    assert installation is not None
    assert installation.version == "2026.01.15"
    assert installation.source == "configured"

    assert_no_capture_threads()


def test_native_ytdlp_validation_failure(
    monkeypatch,
    tmp_path,
):
    executable = tmp_path / "yt-dlp.exe"
    executable.touch()

    install_capture_adapter(
        monkeypatch,
        "xenon.tools.ytdlp_locator.run_managed",
        "raise SystemExit(7)",
    )

    assert YtDlpLocator._validate_executable(
        executable,
        "configured",
    ) is None

    assert_no_capture_threads()


def test_native_capability_query(
    monkeypatch,
    discovery,
):
    install_capture_adapter(
        monkeypatch,
        (
            "xenon.engines."
            "ffmpeg_capability_discovery.run_managed"
        ),
        "print('V..... libx264 H.264')",
    )

    result = discovery._query(
        sys.executable,
        "-encoders",
        None,
    )

    assert result == "V..... libx264 H.264\n"

    assert_no_capture_threads()


def test_native_capability_query_failure(
    monkeypatch,
    discovery,
):
    source = """
import sys

print("Query failed", file=sys.stderr)

raise SystemExit(7)
"""

    install_capture_adapter(
        monkeypatch,
        (
            "xenon.engines."
            "ffmpeg_capability_discovery.run_managed"
        ),
        source,
    )

    with pytest.raises(
        FFmpegExecutionError,
        match="Query failed",
    ):
        discovery._query(
            sys.executable,
            "-encoders",
            None,
        )

    assert_no_capture_threads()


def test_native_capability_query_timeout(
    monkeypatch,
    discovery,
):
    monkeypatch.setattr(
        discovery,
        "QUERY_TIMEOUT",
        0.2,
    )

    install_capture_adapter(
        monkeypatch,
        (
            "xenon.engines."
            "ffmpeg_capability_discovery.run_managed"
        ),
        "import time; time.sleep(30)",
    )

    started = time.monotonic()

    with pytest.raises(
        FFmpegCapabilityError,
        match="timed out: -encoders",
    ):
        discovery._query(
            sys.executable,
            "-encoders",
            None,
        )

    assert time.monotonic() - started < TIMEOUT

    assert_no_capture_threads()


def test_native_capability_query_cancellation(
    monkeypatch,
    discovery,
):
    install_capture_adapter(
        monkeypatch,
        (
            "xenon.engines."
            "ffmpeg_capability_discovery.run_managed"
        ),
        "import time; time.sleep(30)",
    )

    started = time.monotonic()

    def cancelled():
        return (
            time.monotonic() - started >= 0.2
        )

    with pytest.raises(
        OperationCancelledError,
        match="FFmpeg capability discovery was cancelled",
    ):
        discovery._query(
            sys.executable,
            "-encoders",
            cancelled,
        )

    assert time.monotonic() - started < TIMEOUT

    assert_no_capture_threads()


@pytest.mark.parametrize(
    "tool",
    ["ffmpeg", "ffprobe", "ytdlp"],
)
def test_native_validation_parent_exit_with_descendant(
    monkeypatch,
    tmp_path,
    tool,
):
    version = (
        "2026.01.15"
        if tool == "ytdlp"
        else f"{tool} version 9.1"
    )

    source = f"""
import subprocess
import sys

subprocess.Popen(
    [
        sys.executable,
        "-u",
        "-c",
        "import time; time.sleep(30)",
    ]
)

print({version!r})
"""

    started = time.monotonic()

    if tool == "ytdlp":
        executable = tmp_path / "yt-dlp.exe"
        executable.touch()

        install_capture_adapter(
            monkeypatch,
            "xenon.tools.ytdlp_locator.run_managed",
            source,
        )

        installation = (
            YtDlpLocator._validate_executable(
                executable,
                "configured",
            )
        )

        assert installation is not None

    else:
        install_capture_adapter(
            monkeypatch,
            "xenon.tools.ffmpeg_locator.run_managed",
            source,
        )

        assert FFmpegLocator._validate_executable(
            tmp_path / f"{tool}.exe",
            tool,
        )

    assert time.monotonic() - started < TIMEOUT

    assert_no_capture_threads()


def test_native_capability_query_with_descendant(
    monkeypatch,
    discovery,
):
    source = """
import subprocess
import sys

subprocess.Popen(
    [
        sys.executable,
        "-u",
        "-c",
        "import time; time.sleep(30)",
    ]
)

print("V..... libx264 H.264")
"""

    install_capture_adapter(
        monkeypatch,
        (
            "xenon.engines."
            "ffmpeg_capability_discovery.run_managed"
        ),
        source,
    )

    started = time.monotonic()

    result = discovery._query(
        sys.executable,
        "-encoders",
        None,
    )

    assert result == "V..... libx264 H.264\n"

    assert time.monotonic() - started < TIMEOUT

    assert_no_capture_threads()