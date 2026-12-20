"""Tests for FFmpeg conversion orchestration."""

from dataclasses import replace
from pathlib import Path
from unittest.mock import Mock

import pytest

from xenon.core.conversion import ConversionRequest
from xenon.core.errors import (
    FFmpegExecutionError,
    FFmpegNotFoundError,
    OperationCancelledError,
    ValidationError,
)
from xenon.core.media import (
    AudioStream,
    MediaFormat,
    MediaInfo,
)
from xenon.engines.ffprobe import FFprobeEngine
from xenon.core.ffmpeg_capabilities import (
    FFmpegCapabilities,
    FormatCapability,
)
from xenon.engines.ffmpeg import FFmpegEngine
from xenon.engines.ffmpeg_progress import FFmpegProgress
from xenon.tools.ffmpeg_locator import (
    FFmpegInstallation,
    FFmpegLocator,
)


@pytest.fixture(autouse=True)
def mock_input_probe(monkeypatch):
    probe = Mock(
        return_value=MediaInfo(
            format=MediaFormat(
                filename="input.wav",
                duration=10.0,
            ),
            streams=(
                AudioStream(
                    index=0,
                    codec_type="audio",
                    codec_name="pcm_s16le",
                ),
            ),
        )
    )

    monkeypatch.setattr(
        FFprobeEngine,
        "probe_executable",
        probe,
    )

    return probe


@pytest.fixture
def request_model(tmp_path):
    input_path = tmp_path / "input.wav"
    input_path.write_bytes(b"original media")

    return ConversionRequest(
        input_path=input_path,
        output_path=tmp_path / "output.wav",
    )


@pytest.fixture
def engine(tmp_path):
    locator = Mock(spec=FFmpegLocator)

    locator.locate.return_value = FFmpegInstallation(
        directory=tmp_path,
        ffmpeg_path=tmp_path / "ffmpeg.exe",
        ffprobe_path=tmp_path / "ffprobe.exe",
        source="path",
    )

    engine = FFmpegEngine(locator)

    engine._discovery = Mock()

    engine._discovery.discover_executable.return_value = (
        FFmpegCapabilities(
            muxers=(
                FormatCapability(
                    names=("wav",),
                    description="WAV",
                ),
            ),
        )
    )

    engine._process_runner = Mock()

    def run(command, **kwargs):
        Path(command[-1]).write_bytes(
            b"converted media"
        )

    engine._process_runner.run.side_effect = run

    return engine


def test_successful_conversion(engine, request_model):
    result = engine.convert(request_model)

    assert result.output_path == request_model.output_path
    assert result.input_path == request_model.input_path
    assert result.output_size == len(b"converted media")
    assert result.elapsed_time >= 0

    assert (
        result.output_path.read_bytes()
        == b"converted media"
    )


def test_input_preserved(engine, request_model):
    engine.convert(request_model)

    assert (
        request_model.input_path.read_bytes()
        == b"original media"
    )


def test_locates_executable_once(engine, request_model):
    engine.convert(request_model)

    engine._locator.locate.assert_called_once_with()


def test_discovery_uses_execution_executable(
    engine,
    request_model,
):
    engine.convert(request_model)

    executable = (
        engine._locator.locate.return_value.ffmpeg_path
    )

    engine._discovery.discover_executable.assert_called_once_with(
        executable,
        is_cancelled=None,
    )

    command = engine._process_runner.run.call_args.args[0]

    assert command[0] == str(executable)


def test_progress_arguments(engine, request_model):
    engine.convert(request_model)

    command = engine._process_runner.run.call_args.args[0]

    assert command[1:6] == [
        "-progress",
        "pipe:1",
        "-nostats",
        "-loglevel",
        "error",
    ]


def test_staged_output(engine, request_model):
    engine.convert(request_model)

    command = engine._process_runner.run.call_args.args[0]

    staged_path = Path(command[-1])

    assert staged_path != request_model.output_path
    assert staged_path.name == request_model.output_path.name
    assert not staged_path.parent.exists()
    assert "-n" in command


def test_missing_installation(engine, request_model):
    engine._locator.locate.return_value = None

    with pytest.raises(FFmpegNotFoundError):
        engine.convert(request_model)

    engine._process_runner.run.assert_not_called()


def test_unsupported_format(engine, request_model):
    request = replace(
        request_model,
        output_path=request_model.output_path.with_suffix(
            ".m3u8"
        ),
    )

    with pytest.raises(ValidationError):
        engine.convert(request)

    engine._locator.locate.assert_not_called()


def test_execution_failure(engine, request_model):
    def fail(command, **kwargs):
        Path(command[-1]).write_bytes(b"partial media")

        raise FFmpegExecutionError("Conversion failed")

    engine._process_runner.run.side_effect = fail

    with pytest.raises(FFmpegExecutionError):
        engine.convert(request_model)

    assert not request_model.output_path.exists()

    assert not list(
        request_model.output_path.parent.glob(".xenon-*")
    )


def test_failed_overwrite_preserves_output(
    engine,
    request_model,
):
    request_model.output_path.write_bytes(
        b"existing media"
    )

    request = replace(
        request_model,
        overwrite=True,
    )

    engine._process_runner.run.side_effect = (
        FFmpegExecutionError("Conversion failed")
    )

    with pytest.raises(FFmpegExecutionError):
        engine.convert(request)

    assert (
        request.output_path.read_bytes()
        == b"existing media"
    )


def test_cancel_before_conversion(engine, request_model):
    with pytest.raises(OperationCancelledError):
        engine.convert(
            request_model,
            is_cancelled=lambda: True,
        )

    engine._locator.locate.assert_not_called()


def test_cancel_before_commit(engine, request_model):
    cancelled = False

    def run(command, **kwargs):
        nonlocal cancelled

        Path(command[-1]).write_bytes(
            b"converted media"
        )

        cancelled = True

    engine._process_runner.run.side_effect = run

    with pytest.raises(OperationCancelledError):
        engine.convert(
            request_model,
            is_cancelled=lambda: cancelled,
        )

    assert not request_model.output_path.exists()


def test_monotonic_progress(engine, request_model):
    percentages = []

    def run(command, **kwargs):
        callback = kwargs["on_progress"]

        for timestamp in (0, 5, 3, 5, 8, 10):
            callback(
                FFmpegProgress(
                    output_time=timestamp,
                )
            )

        Path(command[-1]).write_bytes(
            b"converted media"
        )

    engine._process_runner.run.side_effect = run

    engine.convert(
        request_model,
        duration=10,
        on_progress=percentages.append,
    )

    assert percentages == [0, 50, 80, 99]


def test_unknown_duration(
    engine,
    request_model,
    mock_input_probe,
):
    mock_input_probe.return_value = MediaInfo(
        format=MediaFormat(
            filename="input.wav",
            duration=None,
        ),
        streams=(
            AudioStream(
                index=0,
                codec_type="audio",
                codec_name="pcm_s16le",
            ),
        ),
    )

    percentages = []

    def run(command, **kwargs):
        kwargs["on_progress"](
            FFmpegProgress(output_time=5)
        )

        Path(command[-1]).write_bytes(
            b"converted media"
        )

    engine._process_runner.run.side_effect = run

    engine.convert(
        request_model,
        on_progress=percentages.append,
    )

    assert percentages == []