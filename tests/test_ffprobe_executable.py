"""Tests for explicitly selected FFprobe executables."""

import json

from unittest.mock import Mock

import pytest

from xenon.core.errors import (
    FFprobeParseError,
    OperationCancelledError,
    ValidationError,
)
from xenon.engines.ffprobe import FFprobeEngine
from xenon.tools.ffmpeg_locator import FFmpegLocator


@pytest.fixture
def locator():
    return Mock(spec=FFmpegLocator)


@pytest.fixture
def executable(tmp_path):
    return tmp_path / "ffprobe.exe"


@pytest.fixture
def input_path(tmp_path):
    path = tmp_path / "input.wav"

    path.write_bytes(b"input media")

    return path


@pytest.fixture
def engine(locator, input_path):
    engine = FFprobeEngine(locator)

    engine._execute = Mock(
        return_value=json.dumps(
            {
                "format": {
                    "filename": str(input_path),
                    "duration": "10.0",
                },
                "streams": [
                    {
                        "index": 0,
                        "codec_type": "audio",
                        "codec_name": "pcm_s16le",
                    }
                ],
            }
        )
    )

    return engine


def test_returns_media_info(
    engine,
    executable,
    input_path,
):
    media = engine.probe_executable(
        executable,
        input_path,
    )

    assert media.format.duration == 10.0

    assert len(media.audio_streams) == 1


def test_does_not_discover_installation(
    engine,
    locator,
    executable,
    input_path,
):
    engine.probe_executable(
        executable,
        input_path,
    )

    locator.locate.assert_not_called()


def test_uses_selected_executable(
    engine,
    executable,
    input_path,
):
    engine.probe_executable(
        executable,
        input_path,
    )

    command = engine._execute.call_args.args[0]

    assert command[0] == str(executable)


def test_restricts_input_protocol(
    engine,
    executable,
    input_path,
):
    engine.probe_executable(
        executable,
        input_path,
    )

    command = engine._execute.call_args.args[0]

    index = command.index(
        "-protocol_whitelist"
    )

    assert command[index + 1] == "file"

    assert index < command.index("-i")


def test_missing_input(
    engine,
    executable,
    tmp_path,
):
    with pytest.raises(ValidationError):
        engine.probe_executable(
            executable,
            tmp_path / "missing.wav",
        )

    engine._execute.assert_not_called()


def test_cancel_before_execution(
    engine,
    executable,
    input_path,
):
    with pytest.raises(OperationCancelledError):
        engine.probe_executable(
            executable,
            input_path,
            is_cancelled=lambda: True,
        )

    engine._execute.assert_not_called()


@pytest.mark.parametrize(
    "response",
    [
        "invalid JSON",
        "[]",
        "null",
    ],
)
def test_invalid_response(
    engine,
    executable,
    input_path,
    response,
):
    engine._execute.return_value = response

    with pytest.raises(FFprobeParseError):
        engine.probe_executable(
            executable,
            input_path,
        )