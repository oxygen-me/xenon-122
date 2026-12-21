"""Tests for FFmpeg capability discovery."""

import subprocess

from unittest.mock import Mock

import pytest

from xenon.core.errors import (
    FFmpegCapabilityError,
    FFmpegExecutionError,
    FFmpegNotFoundError,
    OperationCancelledError,
)
from xenon.engines.ffmpeg_capability_discovery import (
    FFmpegCapabilityDiscovery,
)
from xenon.tools.ffmpeg_locator import (
    FFmpegInstallation,
    FFmpegLocator,
)


QUERY_OUTPUTS = {
    "-encoders": "V..... libx264 H.264",
    "-decoders": "V..... h264 H.264",
    "-muxers": " E mp4 MP4",
    "-demuxers": " D mov,mp4 QuickTime",
    "-hwaccels": (
        "Hardware acceleration methods:\n"
        "cuda\n"
        "d3d11va\n"
    ),
}


@pytest.fixture
def discovery(tmp_path):
    installation = FFmpegInstallation(
        directory=tmp_path,
        ffmpeg_path=tmp_path / "ffmpeg.exe",
        ffprobe_path=tmp_path / "ffprobe.exe",
        source="path",
    )

    locator = Mock(spec=FFmpegLocator)

    locator.locate.return_value = installation

    engine = FFmpegCapabilityDiscovery(locator)

    return engine, locator, installation


@pytest.fixture
def mock_run(monkeypatch):
    def run(command, **kwargs):
        return subprocess.CompletedProcess(
            args=command,
            returncode=0,
            stdout=QUERY_OUTPUTS[command[-1]],
            stderr="",
        )

    mock = Mock(side_effect=run)

    monkeypatch.setattr(
        "xenon.engines.ffmpeg_capability_discovery.run_managed",
        mock,
    )

    return mock


def test_discover_capabilities(
    discovery,
    mock_run,
):
    engine, _, _ = discovery

    capabilities = engine.discover()

    assert capabilities.find_encoder("libx264")
    assert capabilities.find_decoder("h264")
    assert capabilities.find_muxer("mp4")
    assert capabilities.find_demuxer("mov")

    assert capabilities.hardware_accelerators == (
        "cuda",
        "d3d11va",
    )


def test_locates_installation_once(
    discovery,
    mock_run,
):
    engine, locator, _ = discovery

    engine.discover()

    locator.locate.assert_called_once_with()


def test_query_order(discovery, mock_run):
    engine, _, _ = discovery

    engine.discover()

    arguments = [
        call.args[0][-1]
        for call in mock_run.call_args_list
    ]

    assert arguments == [
        "-encoders",
        "-decoders",
        "-muxers",
        "-demuxers",
        "-hwaccels",
    ]


def test_query_executable(discovery, mock_run):
    engine, _, installation = discovery

    engine.discover()

    for call in mock_run.call_args_list:
        assert call.args[0][0] == str(
            installation.ffmpeg_path
        )


def test_query_options(discovery, mock_run):
    engine, _, _ = discovery

    engine.discover()

    for call in mock_run.call_args_list:
        assert "-hide_banner" in call.args[0]

        assert call.kwargs == {
            "timeout": engine.QUERY_TIMEOUT,
            "is_cancelled": None,
        }


def test_missing_installation(
    discovery,
    mock_run,
):
    engine, locator, _ = discovery

    locator.locate.return_value = None

    with pytest.raises(FFmpegNotFoundError):
        engine.discover()

    mock_run.assert_not_called()


def test_execution_failure(
    discovery,
    mock_run,
):
    engine, _, _ = discovery

    mock_run.side_effect = None

    mock_run.return_value = subprocess.CompletedProcess(
        args=[],
        returncode=1,
        stdout="",
        stderr="FFmpeg execution failed",
    )

    with pytest.raises(
        FFmpegExecutionError,
        match="FFmpeg execution failed",
    ):
        engine.discover()


def test_execution_failure_without_stderr(
    discovery,
    mock_run,
):
    engine, _, _ = discovery

    mock_run.side_effect = None

    mock_run.return_value = subprocess.CompletedProcess(
        args=[],
        returncode=2,
        stdout="",
        stderr="",
    )

    with pytest.raises(
        FFmpegExecutionError,
        match="exited with code 2",
    ):
        engine.discover()


def test_query_timeout(
    discovery,
    mock_run,
):
    engine, _, _ = discovery

    mock_run.side_effect = subprocess.TimeoutExpired(
        cmd="ffmpeg",
        timeout=15,
    )

    with pytest.raises(
        FFmpegCapabilityError,
        match="timed out",
    ):
        engine.discover()


def test_query_os_error(
    discovery,
    mock_run,
):
    engine, _, _ = discovery

    mock_run.side_effect = OSError(
        "Executable unavailable"
    )

    with pytest.raises(
        FFmpegExecutionError,
        match="Executable unavailable",
    ):
        engine.discover()


def test_cancel_before_discovery(
    discovery,
    mock_run,
):
    engine, locator, _ = discovery

    with pytest.raises(OperationCancelledError):
        engine.discover(
            is_cancelled=lambda: True
        )

    locator.locate.assert_not_called()
    mock_run.assert_not_called()


def test_cancel_after_discovery(
    discovery,
    mock_run,
):
    engine, locator, installation = discovery

    cancelled = False

    def locate():
        nonlocal cancelled

        cancelled = True

        return installation

    locator.locate.side_effect = locate

    with pytest.raises(OperationCancelledError):
        engine.discover(
            is_cancelled=lambda: cancelled
        )

    mock_run.assert_not_called()


def test_cancel_after_query(
    discovery,
    mock_run,
):
    engine, _, _ = discovery

    cancelled = False

    def run(command, **kwargs):
        nonlocal cancelled

        cancelled = True

        return subprocess.CompletedProcess(
            args=command,
            returncode=0,
            stdout=QUERY_OUTPUTS[command[-1]],
            stderr="",
        )

    mock_run.side_effect = run

    with pytest.raises(OperationCancelledError):
        engine.discover(
            is_cancelled=lambda: cancelled
        )

    mock_run.assert_called_once()


@pytest.mark.parametrize(
    ("query", "expected"),
    [
        ("-encoders", "encoders"),
        ("-decoders", "decoders"),
        ("-muxers", "muxers"),
        ("-demuxers", "demuxers"),
    ],
)
def test_unrecognizable_listing(
    discovery,
    mock_run,
    query,
    expected,
):
    engine, _, _ = discovery

    def run(command, **kwargs):
        argument = command[-1]

        output = (
            "unrecognized listing"
            if argument == query
            else QUERY_OUTPUTS[argument]
        )

        return subprocess.CompletedProcess(
            args=command,
            returncode=0,
            stdout=output,
            stderr="",
        )

    mock_run.side_effect = run

    with pytest.raises(
        FFmpegCapabilityError,
        match=expected,
    ):
        engine.discover()


def test_no_hardware_accelerators(
    discovery,
    mock_run,
):
    engine, _, _ = discovery

    def run(command, **kwargs):
        argument = command[-1]

        output = (
            "Hardware acceleration methods:"
            if argument == "-hwaccels"
            else QUERY_OUTPUTS[argument]
        )

        return subprocess.CompletedProcess(
            args=command,
            returncode=0,
            stdout=output,
            stderr="",
        )

    mock_run.side_effect = run

    capabilities = engine.discover()

    assert capabilities.hardware_accelerators == ()


def test_query_receives_cancellation_callback(
    discovery,
    mock_run,
):
    engine, _, _ = discovery

    def cancelled():
        return False

    engine.discover(
        is_cancelled=cancelled,
    )

    assert mock_run.call_count == 5

    for call in mock_run.call_args_list:
        assert (
            call.kwargs["is_cancelled"]
            is cancelled
        )


def test_cancellation_during_query(
    discovery,
    mock_run,
):
    engine, _, _ = discovery

    cancelled = False

    def run(command, **kwargs):
        nonlocal cancelled

        cancelled = True

        assert kwargs["is_cancelled"]()

        raise OperationCancelledError(
            "Subprocess execution was cancelled."
        )

    mock_run.side_effect = run

    with pytest.raises(
        OperationCancelledError,
        match="FFmpeg capability discovery was cancelled",
    ):
        engine.discover(
            is_cancelled=lambda: cancelled,
        )

    mock_run.assert_called_once()


def test_query_capture_failure_preserves_cause(
    discovery,
    mock_run,
):
    engine, _, _ = discovery

    original = OSError("Pipe read failed")

    mock_run.side_effect = original

    with pytest.raises(
        FFmpegExecutionError,
        match="Pipe read failed",
    ) as raised:
        engine.discover()

    assert raised.value.__cause__ is original


def test_query_timeout_preserves_cause(
    discovery,
    mock_run,
):
    engine, _, _ = discovery

    original = subprocess.TimeoutExpired(
        cmd="ffmpeg",
        timeout=engine.QUERY_TIMEOUT,
    )

    mock_run.side_effect = original

    with pytest.raises(
        FFmpegCapabilityError,
        match="timed out: -encoders",
    ) as raised:
        engine.discover()

    assert raised.value.__cause__ is original