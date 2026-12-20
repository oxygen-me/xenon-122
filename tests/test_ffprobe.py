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
    process = Mock()

    process.returncode = 0
    process.poll.return_value = 0

    process.communicate.return_value = (
        '{"format": {}, "streams": []}',
        "",
    )

    monkeypatch.setattr(
        "xenon.engines.ffprobe.subprocess.Popen",
        Mock(return_value=process),
    )

    return process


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
    process.communicate.return_value = (
        "",
        "Invalid media file",
    )

    with pytest.raises(
        FFprobeExecutionError,
        match="Invalid media file",
    ):
        engine.probe_raw(media_file)


def test_rejects_invalid_json(engine, media_file, process):
    process.communicate.return_value = (
        "invalid json",
        "",
    )

    with pytest.raises(FFprobeParseError):
        engine.probe_raw(media_file)


def test_rejects_unexpected_json_structure(
    engine,
    media_file,
    process,
):
    process.communicate.return_value = ("[]", "")

    with pytest.raises(FFprobeParseError):
        engine.probe_raw(media_file)


def test_rejects_process_start_failure(
    engine,
    media_file,
    monkeypatch,
):
    monkeypatch.setattr(
        "xenon.engines.ffprobe.subprocess.Popen",
        Mock(side_effect=OSError("Cannot start process")),
    )

    with pytest.raises(FFprobeExecutionError):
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
    process,
):
    cancellation = Event()

    process.poll.return_value = None

    def communicate(timeout=None):
        if timeout is not None:
            cancellation.set()

            raise subprocess.TimeoutExpired(
                cmd="ffprobe",
                timeout=timeout,
            )

        return "", ""

    process.communicate.side_effect = communicate

    with pytest.raises(OperationCancelledError):
        engine.probe_raw(
            media_file,
            is_cancelled=cancellation.is_set,
        )

    process.kill.assert_called_once()

    assert process.communicate.call_count == 2

    process.communicate.assert_any_call(timeout=0.1)
    process.communicate.assert_called_with()


def test_retries_after_communication_timeout(
    engine,
    media_file,
    process,
):
    process.communicate.side_effect = [
        subprocess.TimeoutExpired(
            cmd="ffprobe",
            timeout=0.1,
        ),
        ('{"format": {}, "streams": []}', ""),
    ]

    result = engine.probe_raw(media_file)

    assert result == {
        "format": {},
        "streams": [],
    }

    assert process.communicate.call_count == 2


def test_probe_returns_media_info(engine, media_file, process):
    process.communicate.return_value = (
        """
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
        """,
        "",
    )

    info = engine.probe(media_file)

    assert info.format.duration == 120.5
    assert len(info.video_streams) == 1
    assert info.video_streams[0].codec_name == "h264"
    assert info.video_streams[0].width == 1920