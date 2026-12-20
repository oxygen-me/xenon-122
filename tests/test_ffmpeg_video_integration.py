"""Real video and subtitle conversion integration tests."""

import subprocess

from dataclasses import replace

import pytest

from xenon.core.conversion import (
    AudioOptions,
    ConversionRequest,
    ConversionResult,
    StreamMode,
    SubtitleOptions,
    VideoOptions,
)
from xenon.engines.ffmpeg import FFmpegEngine
from xenon.engines.ffprobe import FFprobeEngine
from xenon.tools.ffmpeg_locator import FFmpegLocator


@pytest.fixture(scope="module")
def locator(tmp_path_factory):
    locator = FFmpegLocator(
        managed_directory=tmp_path_factory.mktemp(
            "video_integration_tools"
        ),
    )

    if locator.locate() is None:
        pytest.skip("FFmpeg is not available.")

    return locator


@pytest.fixture(scope="module")
def source_media(locator, tmp_path_factory):
    directory = tmp_path_factory.mktemp(
        "video_integration_media"
    )

    subtitle_path = directory / "subtitles.srt"

    subtitle_path.write_text(
        "1\n"
        "00:00:00,000 --> 00:00:01,500\n"
        "xenon-122 integration test\n\n",
        encoding="utf-8",
    )

    input_path = directory / "input.mkv"

    installation = locator.locate()

    assert installation is not None

    command = [
        str(installation.ffmpeg_path),
        "-hide_banner",
        "-loglevel",
        "error",
        "-nostdin",
        "-n",
        "-f",
        "lavfi",
        "-i",
        "testsrc2=size=320x240:rate=30:duration=2",
        "-f",
        "lavfi",
        "-i",
        "sine=frequency=440:sample_rate=48000:duration=2",
        "-i",
        str(subtitle_path),
        "-map",
        "0:v:0",
        "-map",
        "1:a:0",
        "-map",
        "2:s:0",
        "-c:v",
        "libx264",
        "-preset",
        "ultrafast",
        "-pix_fmt",
        "yuv420p",
        "-c:a",
        "aac",
        "-c:s",
        "srt",
        "-t",
        "2",
        "-f",
        "matroska",
        str(input_path),
    ]

    completed = subprocess.run(
        command,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=30,
        creationflags=subprocess.CREATE_NO_WINDOW,
        check=False,
    )

    assert completed.returncode == 0, completed.stderr

    assert input_path.is_file()
    assert input_path.stat().st_size > 0

    return input_path


@pytest.fixture
def engine(locator):
    return FFmpegEngine(locator)


@pytest.fixture
def probe_engine(locator):
    return FFprobeEngine(locator)


@pytest.fixture
def request_model(source_media, tmp_path):
    return ConversionRequest(
        input_path=source_media,
        output_path=tmp_path / "output.mkv",
    )


def test_source_media_properties(
    source_media,
    probe_engine,
):
    media = probe_engine.probe(source_media)

    assert len(media.video_streams) == 1
    assert len(media.audio_streams) == 1
    assert len(media.subtitle_streams) == 1

    video = media.video_streams[0]

    assert video.width == 320
    assert video.height == 240
    assert video.frame_rate == pytest.approx(30)


def test_real_video_encoding(
    engine,
    probe_engine,
    request_model,
):
    request = replace(
        request_model,
        video=VideoOptions(
            mode=StreamMode.ENCODE,
            encoder="libx264",
            quality=23,
            preset="ultrafast",
        ),
    )

    result = engine.convert(request)

    assert isinstance(result, ConversionResult)

    media = probe_engine.probe(result.output_path)

    assert len(media.video_streams) == 1
    assert media.video_streams[0].codec_name == "h264"


def test_real_video_scaling(
    engine,
    probe_engine,
    request_model,
):
    request = replace(
        request_model,
        video=VideoOptions(
            mode=StreamMode.ENCODE,
            encoder="libx264",
            preset="ultrafast",
            width=160,
            height=120,
        ),
    )

    result = engine.convert(request)

    media = probe_engine.probe(result.output_path)

    video = media.video_streams[0]

    assert video.width == 160
    assert video.height == 120


def test_real_aspect_ratio_scaling(
    engine,
    probe_engine,
    request_model,
):
    request = replace(
        request_model,
        video=VideoOptions(
            mode=StreamMode.ENCODE,
            encoder="libx264",
            preset="ultrafast",
            width=160,
        ),
    )

    result = engine.convert(request)

    media = probe_engine.probe(result.output_path)

    video = media.video_streams[0]

    assert video.width == 160
    assert video.height == 120


def test_real_frame_rate_conversion(
    engine,
    probe_engine,
    request_model,
):
    request = replace(
        request_model,
        video=VideoOptions(
            mode=StreamMode.ENCODE,
            encoder="libx264",
            preset="ultrafast",
            frame_rate=15,
        ),
    )

    result = engine.convert(request)

    media = probe_engine.probe(result.output_path)

    assert (
        media.video_streams[0].frame_rate
        == pytest.approx(15)
    )


def test_real_audio_retained(
    engine,
    probe_engine,
    request_model,
):
    request = replace(
        request_model,
        video=VideoOptions(
            mode=StreamMode.ENCODE,
            encoder="libx264",
            preset="ultrafast",
            width=160,
        ),
    )

    result = engine.convert(request)

    media = probe_engine.probe(result.output_path)

    assert len(media.audio_streams) == 1
    assert media.audio_streams[0].codec_name == "aac"
    assert media.audio_streams[0].sample_rate == 48_000


def test_real_audio_discarded(
    engine,
    probe_engine,
    request_model,
):
    request = replace(
        request_model,
        audio=AudioOptions(
            mode=StreamMode.DISCARD,
        ),
    )

    result = engine.convert(request)

    media = probe_engine.probe(result.output_path)

    assert len(media.video_streams) == 1
    assert not media.audio_streams
    assert len(media.subtitle_streams) == 1


def test_real_video_discarded(
    engine,
    probe_engine,
    request_model,
):
    request = replace(
        request_model,
        output_path=request_model.output_path.with_suffix(
            ".m4a"
        ),
        video=VideoOptions(
            mode=StreamMode.DISCARD,
        ),
        subtitles=SubtitleOptions(
            mode=StreamMode.DISCARD,
        ),
    )

    result = engine.convert(request)

    media = probe_engine.probe(result.output_path)

    assert not media.video_streams
    assert len(media.audio_streams) == 1
    assert not media.subtitle_streams


def test_real_subtitle_copy(
    engine,
    probe_engine,
    request_model,
):
    result = engine.convert(request_model)

    media = probe_engine.probe(result.output_path)

    assert len(media.subtitle_streams) == 1

    assert (
        media.subtitle_streams[0].codec_name
        == "subrip"
    )


def test_real_subtitle_encoding(
    engine,
    probe_engine,
    request_model,
):
    request = replace(
        request_model,
        output_path=request_model.output_path.with_suffix(
            ".mp4"
        ),
        subtitles=SubtitleOptions(
            mode=StreamMode.ENCODE,
            encoder="mov_text",
        ),
    )

    result = engine.convert(request)

    media = probe_engine.probe(result.output_path)

    assert len(media.video_streams) == 1
    assert len(media.audio_streams) == 1
    assert len(media.subtitle_streams) == 1

    assert (
        media.subtitle_streams[0].codec_name
        == "mov_text"
    )


def test_real_subtitle_discard(
    engine,
    probe_engine,
    request_model,
):
    request = replace(
        request_model,
        subtitles=SubtitleOptions(
            mode=StreamMode.DISCARD,
        ),
    )

    result = engine.convert(request)

    media = probe_engine.probe(result.output_path)

    assert len(media.video_streams) == 1
    assert len(media.audio_streams) == 1
    assert not media.subtitle_streams


def test_real_video_progress(
    engine,
    request_model,
):
    percentages = []

    request = replace(
        request_model,
        video=VideoOptions(
            mode=StreamMode.ENCODE,
            encoder="libx264",
            preset="ultrafast",
        ),
    )

    engine.convert(
        request,
        on_progress=percentages.append,
    )

    assert percentages

    assert percentages == sorted(
        set(percentages)
    )

    assert all(
        0 <= percentage <= 99
        for percentage in percentages
    )


def test_real_video_input_preserved(
    engine,
    request_model,
):
    original = request_model.input_path.read_bytes()

    engine.convert(request_model)

    assert (
        request_model.input_path.read_bytes()
        == original
    )


def test_real_video_staging_cleanup(
    engine,
    request_model,
):
    engine.convert(request_model)

    assert not list(
        request_model.output_path.parent.glob(
            ".xenon-*"
        )
    )


def test_real_video_result_size(
    engine,
    request_model,
):
    result = engine.convert(request_model)

    assert result.output_size > 0

    assert (
        result.output_size
        == result.output_path.stat().st_size
    )

    assert result.elapsed_time > 0