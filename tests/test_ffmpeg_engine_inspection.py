"""Tests for FFmpeg engine input inspection."""

from dataclasses import replace
from pathlib import Path
from threading import Event
from unittest.mock import Mock

import pytest

from xenon.core.conversion import (
    AudioOptions,
    ConversionRequest,
    StreamMode,
    SubtitleOptions,
    VideoOptions,
)
from xenon.core.errors import (
    FFmpegExecutionError,
    FFprobeExecutionError,
    OperationCancelledError,
    ValidationError,
    FFmpegVerificationError,
)
from xenon.core.ffmpeg_capabilities import (
    CodecCapability,
    CodecType,
    FFmpegCapabilities,
    FormatCapability,
)
from xenon.core.media import (
    AudioStream,
    MediaFormat,
    MediaInfo,
)
from xenon.engines.ffmpeg import FFmpegEngine
from xenon.engines.ffmpeg_progress import FFmpegProgress
from xenon.tools.ffmpeg_locator import (
    FFmpegInstallation,
    FFmpegLocator,
)


@pytest.fixture
def request_model(tmp_path):
    input_path = tmp_path / "input.wav"

    input_path.write_bytes(b"input media")

    return ConversionRequest(
        input_path=input_path,
        output_path=tmp_path / "output.wav",
        video=VideoOptions(
            mode=StreamMode.DISCARD,
        ),
        audio=AudioOptions(
            mode=StreamMode.COPY,
        ),
        subtitles=SubtitleOptions(
            mode=StreamMode.DISCARD,
        ),
    )


@pytest.fixture
def installation(tmp_path):
    directory = tmp_path / "tools"

    return FFmpegInstallation(
        directory=directory,
        ffmpeg_path=directory / "ffmpeg.exe",
        ffprobe_path=directory / "ffprobe.exe",
        source="path",
    )


@pytest.fixture
def locator(installation):
    locator = Mock(spec=FFmpegLocator)

    locator.locate.return_value = installation

    return locator


@pytest.fixture
def media(request_model):
    return MediaInfo(
        format=MediaFormat(
            filename=str(request_model.input_path),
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


@pytest.fixture
def capabilities():
    return FFmpegCapabilities(
        encoders=(
            CodecCapability(
                name="libx264",
                codec_type=CodecType.VIDEO,
                description="H.264",
                flags="V.....",
            ),
        ),
        muxers=(
            FormatCapability(
                names=("wav",),
                description="WAV",
            ),
        ),
    )


@pytest.fixture
def engine(locator, capabilities, media):
    engine = FFmpegEngine(locator)

    engine._discovery = Mock()

    engine._discovery.discover_executable.return_value = (
        capabilities
    )

    engine._probe_engine = Mock()

    engine._probe_engine.probe_executable.return_value = (
        media
    )

    engine._process_runner = Mock()

    def run(command, **kwargs):
        Path(command[-1]).write_bytes(
            b"converted media"
        )

    engine._process_runner.run.side_effect = run

    return engine


def test_inspects_input(
    engine,
    installation,
    request_model,
):
    engine.convert(request_model)

    probe = engine._probe_engine.probe_executable

    assert probe.call_count == 2

    input_call, output_call = probe.call_args_list

    assert input_call.args == (
        installation.ffprobe_path,
        request_model.input_path.resolve(),
    )

    assert input_call.kwargs == {
        "is_cancelled": None,
    }

    command = (
        engine._process_runner.run.call_args.args[0]
    )

    staged_path = Path(command[-1])

    assert output_call.args == (
        installation.ffprobe_path,
        staged_path,
    )

    assert output_call.kwargs == {
        "is_cancelled": None,
    }

    assert staged_path != request_model.output_path


def test_discovers_installation_once(
    engine,
    locator,
    request_model,
):
    engine.convert(request_model)

    locator.locate.assert_called_once_with()


def test_uses_selected_ffmpeg_executable(
    engine,
    installation,
    request_model,
):
    engine.convert(request_model)

    command = (
        engine._process_runner.run.call_args.args[0]
    )

    assert command[0] == str(
        installation.ffmpeg_path
    )


def test_inspection_failure_prevents_execution(
    engine,
    request_model,
):
    engine._probe_engine.probe_executable.side_effect = (
        FFprobeExecutionError(
            "Inspection failed."
        )
    )

    with pytest.raises(FFprobeExecutionError):
        engine.convert(request_model)

    engine._process_runner.run.assert_not_called()

    assert not request_model.output_path.exists()


def test_rejects_missing_encoded_stream(
    engine,
    request_model,
):
    request = replace(
        request_model,
        video=VideoOptions(
            mode=StreamMode.ENCODE,
            encoder="libx264",
        ),
    )

    with pytest.raises(
        ValidationError,
        match="no video streams",
    ):
        engine.convert(request)

    engine._process_runner.run.assert_not_called()


def test_rejects_no_retained_streams(
    engine,
    request_model,
):
    request = replace(
        request_model,
        video=VideoOptions(
            mode=StreamMode.COPY,
        ),
        audio=AudioOptions(
            mode=StreamMode.DISCARD,
        ),
    )

    with pytest.raises(
        ValidationError,
        match="no output streams",
    ):
        engine.convert(request)

    engine._process_runner.run.assert_not_called()


def test_cancelled_after_inspection(
    engine,
    request_model,
    media,
):
    cancelled = Event()

    def probe(*args, **kwargs):
        cancelled.set()

        return media

    engine._probe_engine.probe_executable.side_effect = (
        probe
    )

    with pytest.raises(OperationCancelledError):
        engine.convert(
            request_model,
            is_cancelled=cancelled.is_set,
        )

    engine._process_runner.run.assert_not_called()


def test_passes_cancellation_to_probe(
    engine,
    request_model,
):
    callback = Event().is_set

    engine.convert(
        request_model,
        is_cancelled=callback,
    )

    assert (
        engine._probe_engine.probe_executable
        .call_args.kwargs["is_cancelled"]
        is callback
    )


def test_uses_inspected_duration(
    engine,
    request_model,
):
    callback = Mock()

    def run(command, **kwargs):
        kwargs["on_progress"](
            FFmpegProgress(output_time=5.0)
        )

        Path(command[-1]).write_bytes(
            b"converted media"
        )

    engine._process_runner.run.side_effect = run

    engine.convert(
        request_model,
        on_progress=callback,
    )

    callback.assert_called_once_with(50.0)


def test_explicit_duration_override(
    engine,
    request_model,
):
    callback = Mock()

    def run(command, **kwargs):
        kwargs["on_progress"](
            FFmpegProgress(output_time=5.0)
        )

        Path(command[-1]).write_bytes(
            b"converted media"
        )

    engine._process_runner.run.side_effect = run

    engine.convert(
        request_model,
        duration=20.0,
        on_progress=callback,
    )

    callback.assert_called_once_with(25.0)


def test_unknown_inspected_duration(
    engine,
    request_model,
    media,
):
    callback = Mock()

    engine._probe_engine.probe_executable.return_value = (
        replace(
            media,
            format=replace(
                media.format,
                duration=None,
            ),
        )
    )

    def run(command, **kwargs):
        kwargs["on_progress"](
            FFmpegProgress(output_time=5.0)
        )

        Path(command[-1]).write_bytes(
            b"converted media"
        )

    engine._process_runner.run.side_effect = run

    engine.convert(
        request_model,
        on_progress=callback,
    )

    callback.assert_not_called()


def test_missing_staged_output(
    engine,
    request_model,
):
    engine._process_runner.run.side_effect = None

    with pytest.raises(
        FFmpegExecutionError,
        match="did not produce",
    ):
        engine.convert(request_model)

    assert not request_model.output_path.exists()


@pytest.mark.parametrize(
    "path",
    [
        Path(r"C:input.wav"),
        Path(r"\media\input.wav"),
        Path(r"\\server\share\input.wav"),
        Path("input.wav:stream"),
    ],
)
def test_invalid_input_rejected_before_inspection(
    engine,
    request_model,
    path,
):
    request = replace(
        request_model,
        input_path=path,
    )

    with pytest.raises(ValidationError):
        engine.convert(request)

    engine._probe_engine.probe_executable.assert_not_called()

    engine._process_runner.run.assert_not_called()


@pytest.mark.parametrize(
    "path",
    [
        Path(r"C:output.wav"),
        Path(r"\media\output.wav"),
        Path("output.wav:stream"),
        Path("NUL.wav"),
    ],
)
def test_invalid_output_rejected_before_inspection(
    engine,
    request_model,
    path,
):
    request = replace(
        request_model,
        output_path=path,
    )

    with pytest.raises(ValidationError):
        engine.convert(request)

    engine._probe_engine.probe_executable.assert_not_called()

    engine._process_runner.run.assert_not_called()


def test_verifies_output_before_commit(
    engine,
    request_model,
    media,
):
    def probe(executable, path, **kwargs):
        assert path.is_file()

        if path != request_model.input_path.resolve():
            assert not request_model.output_path.exists()

        return media

    engine._probe_engine.probe_executable.side_effect = (
        probe
    )

    engine.convert(request_model)

    assert request_model.output_path.is_file()


def test_unreadable_output_rejected(
    engine,
    request_model,
    media,
):
    engine._probe_engine.probe_executable.side_effect = [
        media,
        FFprobeExecutionError(
            "Invalid output media."
        ),
    ]

    with pytest.raises(
        FFmpegVerificationError,
        match="Unable to inspect generated output",
    ):
        engine.convert(request_model)

    assert not request_model.output_path.exists()


def test_empty_output_rejected(
    engine,
    request_model,
):
    def run(command, **kwargs):
        Path(command[-1]).write_bytes(b"")

    engine._process_runner.run.side_effect = run

    with pytest.raises(
        FFmpegVerificationError,
        match="empty output file",
    ):
        engine.convert(request_model)

    assert not request_model.output_path.exists()

    assert (
        engine._probe_engine.probe_executable.call_count
        == 1
    )


def test_missing_output_stream_rejected(
    engine,
    request_model,
    media,
):
    engine._probe_engine.probe_executable.side_effect = [
        media,
        replace(media, streams=()),
    ]

    with pytest.raises(
        FFmpegVerificationError,
        match="audio stream count",
    ):
        engine.convert(request_model)

    assert not request_model.output_path.exists()


def test_failed_verification_preserves_destination(
    engine,
    request_model,
    media,
):
    request_model.output_path.write_bytes(
        b"existing media"
    )

    request = replace(
        request_model,
        overwrite=True,
    )

    engine._probe_engine.probe_executable.side_effect = [
        media,
        FFprobeExecutionError(
            "Invalid output media."
        ),
    ]

    with pytest.raises(FFmpegVerificationError):
        engine.convert(request)

    assert (
        request.output_path.read_bytes()
        == b"existing media"
    )


def test_verification_failure_cleans_staging(
    engine,
    request_model,
    media,
):
    engine._probe_engine.probe_executable.side_effect = [
        media,
        FFprobeExecutionError(
            "Invalid output media."
        ),
    ]

    with pytest.raises(FFmpegVerificationError):
        engine.convert(request_model)

    assert not list(
        request_model.output_path.parent.glob(
            ".xenon-*"
        )
    )


def test_cancel_during_output_verification(
    engine,
    request_model,
    media,
):
    engine._probe_engine.probe_executable.side_effect = [
        media,
        OperationCancelledError(
            "Verification cancelled."
        ),
    ]

    with pytest.raises(OperationCancelledError):
        engine.convert(request_model)

    assert not request_model.output_path.exists()


def test_cancel_after_output_inspection(
    engine,
    request_model,
    media,
):
    cancelled = Event()

    def probe(executable, path, **kwargs):
        if path != request_model.input_path.resolve():
            cancelled.set()

        return media

    engine._probe_engine.probe_executable.side_effect = (
        probe
    )

    with pytest.raises(OperationCancelledError):
        engine.convert(
            request_model,
            is_cancelled=cancelled.is_set,
        )

    assert not request_model.output_path.exists()


def test_verification_uses_selected_installation(
    engine,
    installation,
    request_model,
):
    engine.convert(request_model)

    calls = (
        engine._probe_engine.probe_executable
        .call_args_list
    )

    assert len(calls) == 2

    assert all(
        call.args[0] == installation.ffprobe_path
        for call in calls
    )


def test_verification_receives_cancellation_callback(
    engine,
    request_model,
):
    callback = Event().is_set

    engine.convert(
        request_model,
        is_cancelled=callback,
    )

    calls = (
        engine._probe_engine.probe_executable
        .call_args_list
    )

    assert len(calls) == 2

    assert all(
        call.kwargs["is_cancelled"] is callback
        for call in calls
    )