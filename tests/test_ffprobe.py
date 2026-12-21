"""Tests for FFprobe execution."""

import subprocess

from unittest.mock import Mock
from threading import Event

import pytest

from xenon.core.errors import (
    ValidationError,
    OperationCancelledError,
    FFprobeNotFoundError,
    FFprobeExecutionError,
    FFprobeParseError,
)
from xenon.engines.ffprobe import FFprobeEngine
from xenon.tools.ffmpeg_locator import (
    FFmpegInstallation,
    FFmpegLocator,
)


@pytest.fixture
def media_file(tmp_path):
    path = tmp_path / "example.mkv"
    path.touch()
    return path


@pytest.fixture
def locator(tmp_path):
    locator = Mock(spec=FFmpegLocator)

    locator.locate.return_value = FFmpegInstallation(
        directory=tmp_path,
        ffmpeg_path=tmp_path / "ffmpeg.exe",
        ffprobe_path=tmp_path / "ffprobe.exe",
        source="configured",
    )

    return locator


@pytest.fixture
def engine(locator):
    return FFprobeEngine(locator)


@pytest.fixture
def process(monkeypatch):
    result = subprocess.CompletedProcess(
        args=[],
        returncode=0,
        stdout='{"format": {}, "streams": []}',
        stderr="",
    )

    monkeypatch.setattr(
        "xenon.engines.ffprobe.run_managed",
        Mock(return_value=result),
    )

    return result


def test_probe_returns_dictionary(engine, media_file, process):
    result = engine.probe_raw(media_file)

    assert result == {
        "format": {},
        "streams": [],
    }


def test_rejects_missing_file(engine, tmp_path):
    with pytest.raises(ValidationError):
        engine.probe_raw(tmp_path / "missing.mp4")


def test_rejects_missing_installation(
    engine,
    locator,
    media_file,
):
    locator.locate.return_value = None

    with pytest.raises(FFprobeNotFoundError):
        engine.probe_raw(media_file)


def test_rejects_execution_failure(
    engine,
    media_file,
    process,
):
    process.returncode = 1
    process.stdout = ""
    process.stderr = "Invalid media file"

    with pytest.raises(
        FFprobeExecutionError,
        match="Invalid media file",
    ):
        engine.probe_raw(media_file)


def test_rejects_invalid_json(engine, media_file, process):
    process.stdout = "invalid json"
    process.stderr = ""

    with pytest.raises(FFprobeParseError):
        engine.probe_raw(media_file)


def test_rejects_unexpected_json_structure(
    engine,
    media_file,
    process,
):
    process.stdout = "[]"
    process.stderr = ""

    with pytest.raises(FFprobeParseError):
        engine.probe_raw(media_file)


def test_rejects_process_start_failure(
    engine,
    media_file,
    monkeypatch,
):
    monkeypatch.setattr(
        "xenon.engines.ffprobe.run_managed",
        Mock(
            side_effect=OSError(
                "Cannot start process"
            )
        ),
    )

    with pytest.raises(
        FFprobeExecutionError,
        match="Cannot start process",
    ):
        engine.probe_raw(media_file)

def test_cancellation_before_execution(
    engine,
    locator,
    media_file,
):
    with pytest.raises(OperationCancelledError):
        engine.probe_raw(
            media_file,
            is_cancelled=lambda: True,
        )

    locator.locate.assert_not_called()


def test_cancellation_during_execution(
    engine,
    media_file,
    monkeypatch,
):
    cancellation = Event()

    def capture(command, *, is_cancelled):
        cancellation.set()

        assert is_cancelled()

        raise OperationCancelledError(
            "Subprocess execution was cancelled."
        )

    monkeypatch.setattr(
        "xenon.engines.ffprobe.run_managed",
        capture,
    )

    with pytest.raises(
        OperationCancelledError,
        match="Media inspection was cancelled",
    ):
        engine.probe_raw(
            media_file,
            is_cancelled=cancellation.is_set,
        )


def test_managed_capture_called_once(
    engine,
    media_file,
    process,
    monkeypatch,
):
    capture = Mock(return_value=process)

    monkeypatch.setattr(
        "xenon.engines.ffprobe.run_managed",
        capture,
    )

    result = engine.probe_raw(media_file)

    assert result == {
        "format": {},
        "streams": [],
    }

    capture.assert_called_once()

    assert capture.call_args.kwargs == {
        "is_cancelled": None,
    }


def test_probe_returns_media_info(engine, media_file, process):
    process.stdout = """
        {
            "format": {
                "filename": "example.mkv",
                "duration": "120.5"
            },
            "streams": [
                {
                    "index": 0,
                    "codec_type": "video",
                    "codec_name": "h264",
                    "width": 1920,
                    "height": 1080
                }
            ]
        }
        """
    process.stderr = ""

    info = engine.probe(media_file)

    assert info.format.duration == 120.5
    assert len(info.video_streams) == 1
    assert info.video_streams[0].codec_name == "h264"
    assert info.video_streams[0].width == 1920


def test_capture_failure(
    engine,
    media_file,
    monkeypatch,
):
    original = OSError("Pipe read failed")

    monkeypatch.setattr(
        "xenon.engines.ffprobe.run_managed",
        Mock(side_effect=original),
    )

    with pytest.raises(
        FFprobeExecutionError,
        match="Pipe read failed",
    ) as raised:
        engine.probe_raw(media_file)

    assert raised.value.__cause__ is original


@pytest.mark.parametrize(
    "returncode",
    [1, 2, 7, 255],
)
def test_execution_failure_without_stderr(
    engine,
    media_file,
    process,
    returncode,
):
    process.returncode = returncode
    process.stdout = ""
    process.stderr = "  "

    with pytest.raises(
        FFprobeExecutionError,
        match=f"exited with code {returncode}",
    ):
        engine.probe_raw(media_file)


@pytest.mark.parametrize(
    "returncode",
    [0, 1],
)
def test_cancellation_after_capture(
    engine,
    media_file,
    process,
    monkeypatch,
    returncode,
):
    cancellation = Event()

    process.returncode = returncode

    def capture(command, *, is_cancelled):
        cancellation.set()
        return process

    monkeypatch.setattr(
        "xenon.engines.ffprobe.run_managed",
        capture,
    )

    with pytest.raises(OperationCancelledError):
        engine.probe_raw(
            media_file,
            is_cancelled=cancellation.is_set,
        )


def test_capture_receives_cancellation_callback(
    engine,
    media_file,
    process,
    monkeypatch,
):
    capture = Mock(return_value=process)

    monkeypatch.setattr(
        "xenon.engines.ffprobe.run_managed",
        capture,
    )

    def cancelled():
        return False

    engine.probe_raw(
        media_file,
        is_cancelled=cancelled,
    )

    assert (
        capture.call_args.kwargs["is_cancelled"]
        is cancelled
    )