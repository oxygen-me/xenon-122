"""Integration tests for real FFmpeg media conversions."""

import wave

from dataclasses import replace

import pytest

from xenon.core.conversion import (
    AudioOptions,
    ConversionRequest,
    StreamMode,
    SubtitleOptions,
    VideoOptions,
)
from xenon.core.errors import (
    ValidationError,
    FFprobeExecutionError,
)
from xenon.engines.ffmpeg import FFmpegEngine
from xenon.engines.ffprobe import FFprobeEngine
from xenon.tools.ffmpeg_locator import FFmpegLocator


@pytest.fixture(scope="module")
def locator(tmp_path_factory):
    managed_directory = tmp_path_factory.mktemp(
        "conversion_tools"
    )

    locator = FFmpegLocator(
        managed_directory=managed_directory,
    )

    if locator.locate() is None:
        pytest.skip("FFmpeg is not available.")

    return locator


@pytest.fixture
def engine(locator):
    return FFmpegEngine(locator)


@pytest.fixture
def probe(locator):
    return FFprobeEngine(locator)


@pytest.fixture
def wav_file(tmp_path):
    path = tmp_path / "input.wav"

    with wave.open(str(path), "wb") as output:
        output.setnchannels(2)
        output.setsampwidth(2)
        output.setframerate(48_000)

        output.writeframes(
            b"\x00\x00\x00\x00" * 48_000
        )

    return path


@pytest.fixture
def request_model(wav_file, tmp_path):
    return ConversionRequest(
        input_path=wav_file,
        output_path=tmp_path / "output.flac",
        video=VideoOptions(
            mode=StreamMode.DISCARD,
        ),
        audio=AudioOptions(
            mode=StreamMode.ENCODE,
            encoder="flac",
        ),
        subtitles=SubtitleOptions(
            mode=StreamMode.DISCARD,
        ),
    )


def test_real_flac_conversion(
    engine,
    probe,
    request_model,
):
    result = engine.convert(request_model)

    assert result.output_path.is_file()
    assert result.output_size > 0

    media = probe.probe(result.output_path)

    assert len(media.audio_streams) == 1
    assert media.audio_streams[0].codec_name == "flac"


def test_real_audio_properties(
    engine,
    probe,
    request_model,
):
    result = engine.convert(request_model)

    media = probe.probe(result.output_path)
    audio = media.audio_streams[0]

    assert audio.sample_rate == 48_000
    assert audio.channels == 2

    assert media.format.duration == pytest.approx(
        1.0,
        abs=0.05,
    )


def test_real_audio_resampling(
    engine,
    probe,
    request_model,
):
    request = replace(
        request_model,
        audio=AudioOptions(
            mode=StreamMode.ENCODE,
            encoder="flac",
            sample_rate=24_000,
            channels=1,
        ),
    )

    result = engine.convert(request)

    media = probe.probe(result.output_path)
    audio = media.audio_streams[0]

    assert audio.sample_rate == 24_000
    assert audio.channels == 1


def test_real_stream_copy(
    engine,
    probe,
    wav_file,
    tmp_path,
):
    request = ConversionRequest(
        input_path=wav_file,
        output_path=tmp_path / "copied.wav",
    )

    result = engine.convert(request)

    media = probe.probe(result.output_path)

    assert (
        media.audio_streams[0].codec_name
        == "pcm_s16le"
    )


def test_real_progress(engine, request_model):
    percentages = []

    engine.convert(
        request_model,
        duration=1.0,
        on_progress=percentages.append,
    )

    assert percentages

    assert all(
        0 <= percentage <= 99
        for percentage in percentages
    )

    assert percentages == sorted(percentages)


def test_real_input_preserved(
    engine,
    request_model,
):
    original = request_model.input_path.read_bytes()

    engine.convert(request_model)

    assert request_model.input_path.read_bytes() == original


def test_real_existing_output_rejected(
    engine,
    request_model,
):
    request_model.output_path.write_bytes(
        b"existing output"
    )

    with pytest.raises(ValidationError):
        engine.convert(request_model)

    assert (
        request_model.output_path.read_bytes()
        == b"existing output"
    )


def test_real_overwrite(
    engine,
    probe,
    request_model,
):
    request_model.output_path.write_bytes(
        b"existing output"
    )

    request = replace(
        request_model,
        overwrite=True,
    )

    result = engine.convert(request)

    media = probe.probe(result.output_path)

    assert media.audio_streams[0].codec_name == "flac"


def test_real_invalid_media(
    engine,
    request_model,
):
    request_model.input_path.write_bytes(
        b"not valid media"
    )

    with pytest.raises(FFprobeExecutionError):
        engine.convert(request_model)

    assert not request_model.output_path.exists()


def test_real_failed_overwrite(
    engine,
    request_model,
):
    request_model.input_path.write_bytes(
        b"not valid media"
    )

    request_model.output_path.write_bytes(
        b"existing output"
    )

    request = replace(
        request_model,
        overwrite=True,
    )

    with pytest.raises(FFprobeExecutionError):
        engine.convert(request)

    assert (
        request.output_path.read_bytes()
        == b"existing output"
    )


def test_real_temporary_cleanup(
    engine,
    request_model,
):
    engine.convert(request_model)

    assert not list(
        request_model.output_path.parent.glob(".xenon-*")
    )