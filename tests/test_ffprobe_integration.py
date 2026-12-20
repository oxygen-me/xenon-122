"""Integration tests using an actual FFprobe installation."""

import wave

import pytest

from xenon.core.errors import FFprobeExecutionError
from xenon.core.media import MediaInfo, AudioStream
from xenon.engines.ffprobe import FFprobeEngine
from xenon.tools.ffmpeg_locator import FFmpegLocator


@pytest.fixture(scope="module")
def real_engine(tmp_path_factory):
    managed_directory = tmp_path_factory.mktemp("ffmpeg")

    locator = FFmpegLocator(
        managed_directory=managed_directory,
    )

    if locator.locate() is None:
        pytest.skip("No usable FFmpeg installation found.")

    return FFprobeEngine(locator)


@pytest.fixture
def wav_file(tmp_path):
    path = tmp_path / "example.wav"

    sample_rate = 48000
    channels = 2
    sample_width = 2
    duration = 1

    frame_count = sample_rate * duration

    with wave.open(str(path), "wb") as file:
        file.setnchannels(channels)
        file.setsampwidth(sample_width)
        file.setframerate(sample_rate)

        file.writeframes(
            bytes(frame_count * channels * sample_width)
        )

    return path


def test_real_probe_returns_media_info(real_engine, wav_file):
    info = real_engine.probe(wav_file)

    assert isinstance(info, MediaInfo)


def test_real_probe_format(real_engine, wav_file):
    info = real_engine.probe(wav_file)

    assert info.format.format_name == "wav"
    assert info.format.duration == pytest.approx(1.0)
    assert info.format.size == wav_file.stat().st_size


def test_real_probe_audio_stream(real_engine, wav_file):
    info = real_engine.probe(wav_file)

    assert len(info.audio_streams) == 1

    stream = info.audio_streams[0]

    assert isinstance(stream, AudioStream)
    assert stream.codec_name == "pcm_s16le"
    assert stream.sample_rate == 48000
    assert stream.channels == 2
    assert stream.bit_rate == 1536000
    assert stream.sample_format == "s16"


def test_real_probe_stream_classification(real_engine, wav_file):
    info = real_engine.probe(wav_file)

    assert len(info.streams) == 1
    assert info.video_streams == ()
    assert info.subtitle_streams == ()


def test_real_probe_rejects_invalid_media(real_engine, tmp_path):
    path = tmp_path / "invalid.wav"
    path.write_bytes(b"This is not a valid media file.")

    with pytest.raises(FFprobeExecutionError):
        real_engine.probe(path)