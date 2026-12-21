"""Tests for FFmpeg conversion command generation."""

from dataclasses import replace
from pathlib import Path

import pytest

from xenon.core.conversion import (
    AudioOptions,
    ConversionRequest,
    StreamMode,
    SubtitleOptions,
    VideoOptions,
)
from xenon.core.errors import ValidationError
from xenon.engines.ffmpeg_command import (
    FFmpegCommandBuilder,
)


EXECUTABLE = Path("ffmpeg.exe")


@pytest.fixture
def builder():
    return FFmpegCommandBuilder()


@pytest.fixture
def request_model():
    return ConversionRequest(
        input_path=Path("input.mkv"),
        output_path=Path("output.mp4"),
    )


def argument_value(arguments, option):
    index = arguments.index(option)

    return arguments[index + 1]


def mapped_streams(arguments):
    return [
        arguments[index + 1]
        for index, argument in enumerate(arguments)
        if argument == "-map"
    ]


def test_default_command(
    builder,
    request_model,
):
    assert builder.build(
        EXECUTABLE,
        request_model,
    ) == [
        str(EXECUTABLE),
        "-hide_banner",
        "-nostdin",
        "-n",
        "-protocol_whitelist",
        "file",
        "-i",
        str(request_model.input_path),
        "-map",
        "0:v?",
        "-map",
        "0:a?",
        "-map",
        "0:s?",
        "-c:v",
        "copy",
        "-c:a",
        "copy",
        "-c:s",
        "copy",
        "-map_metadata",
        "0",
        str(request_model.output_path),
    ]


@pytest.mark.parametrize(
    ("overwrite", "expected", "unexpected"),
    [
        (True, "-y", "-n"),
        (False, "-n", "-y"),
    ],
)
def test_overwrite_policy(
    builder,
    request_model,
    overwrite,
    expected,
    unexpected,
):
    request = replace(
        request_model,
        overwrite=overwrite,
    )

    arguments = builder.build(
        EXECUTABLE,
        request,
    )

    assert expected in arguments
    assert unexpected not in arguments


def test_explicit_container(
    builder,
    request_model,
):
    request = replace(
        request_model,
        container="matroska",
    )

    arguments = builder.build(
        EXECUTABLE,
        request,
    )

    assert arguments[-3:] == [
        "-f",
        "matroska",
        str(request.output_path),
    ]


def test_implicit_container(
    builder,
    request_model,
):
    arguments = builder.build(
        EXECUTABLE,
        request_model,
    )

    assert "-f" not in arguments


def test_video_encoding(
    builder,
    request_model,
):
    request = replace(
        request_model,
        video=VideoOptions(
            mode=StreamMode.ENCODE,
            encoder="libx264",
        ),
    )

    arguments = builder.build(
        EXECUTABLE,
        request,
    )

    assert argument_value(
        arguments,
        "-c:v",
    ) == "libx264"


def test_video_bit_rate(
    builder,
    request_model,
):
    request = replace(
        request_model,
        video=VideoOptions(
            mode=StreamMode.ENCODE,
            encoder="libx264",
            bit_rate=2_000_000,
        ),
    )

    arguments = builder.build(
        EXECUTABLE,
        request,
    )

    assert argument_value(
        arguments,
        "-b:v",
    ) == "2000000"


def test_video_quality(
    builder,
    request_model,
):
    request = replace(
        request_model,
        video=VideoOptions(
            mode=StreamMode.ENCODE,
            encoder="libx264",
            quality=23,
        ),
    )

    arguments = builder.build(
        EXECUTABLE,
        request,
    )

    assert argument_value(
        arguments,
        "-crf",
    ) == "23"


def test_video_preset(
    builder,
    request_model,
):
    request = replace(
        request_model,
        video=VideoOptions(
            mode=StreamMode.ENCODE,
            encoder="libx264",
            preset="medium",
        ),
    )

    arguments = builder.build(
        EXECUTABLE,
        request,
    )

    assert argument_value(
        arguments,
        "-preset",
    ) == "medium"


@pytest.mark.parametrize(
    ("width", "height", "expected"),
    [
        (1280, 720, "scale=1280:720"),
        (1280, None, "scale=1280:-2"),
        (None, 720, "scale=-2:720"),
    ],
)
def test_video_scaling(
    builder,
    request_model,
    width,
    height,
    expected,
):
    request = replace(
        request_model,
        video=VideoOptions(
            mode=StreamMode.ENCODE,
            encoder="libx264",
            width=width,
            height=height,
        ),
    )

    arguments = builder.build(
        EXECUTABLE,
        request,
    )

    assert argument_value(
        arguments,
        "-vf",
    ) == expected


def test_no_video_scaling(
    builder,
    request_model,
):
    arguments = builder.build(
        EXECUTABLE,
        request_model,
    )

    assert "-vf" not in arguments


@pytest.mark.parametrize(
    "frame_rate",
    [24, 29.97, 60],
)
def test_video_frame_rate(
    builder,
    request_model,
    frame_rate,
):
    request = replace(
        request_model,
        video=VideoOptions(
            mode=StreamMode.ENCODE,
            encoder="libx264",
            frame_rate=frame_rate,
        ),
    )

    arguments = builder.build(
        EXECUTABLE,
        request,
    )

    assert argument_value(
        arguments,
        "-r",
    ) == str(frame_rate)


def test_audio_encoding(
    builder,
    request_model,
):
    request = replace(
        request_model,
        audio=AudioOptions(
            mode=StreamMode.ENCODE,
            encoder="aac",
        ),
    )

    arguments = builder.build(
        EXECUTABLE,
        request,
    )

    assert argument_value(
        arguments,
        "-c:a",
    ) == "aac"


@pytest.mark.parametrize(
    ("attribute", "value", "flag"),
    [
        ("bit_rate", 192_000, "-b:a"),
        ("sample_rate", 48_000, "-ar"),
        ("channels", 2, "-ac"),
    ],
)
def test_audio_encoding_options(
    builder,
    request_model,
    attribute,
    value,
    flag,
):
    request = replace(
        request_model,
        audio=AudioOptions(
            mode=StreamMode.ENCODE,
            encoder="aac",
            **{attribute: value},
        ),
    )

    arguments = builder.build(
        EXECUTABLE,
        request,
    )

    assert argument_value(
        arguments,
        flag,
    ) == str(value)


def test_subtitle_encoding(
    builder,
    request_model,
):
    request = replace(
        request_model,
        subtitles=SubtitleOptions(
            mode=StreamMode.ENCODE,
            encoder="mov_text",
        ),
    )

    arguments = builder.build(
        EXECUTABLE,
        request,
    )

    assert argument_value(
        arguments,
        "-c:s",
    ) == "mov_text"


@pytest.mark.parametrize(
    (
        "category",
        "options_type",
        "disable_flag",
        "codec_flag",
        "mapping",
    ),
    [
        (
            "video",
            VideoOptions,
            "-vn",
            "-c:v",
            "0:v?",
        ),
        (
            "audio",
            AudioOptions,
            "-an",
            "-c:a",
            "0:a?",
        ),
        (
            "subtitles",
            SubtitleOptions,
            "-sn",
            "-c:s",
            "0:s?",
        ),
    ],
)
def test_discard_stream_category(
    builder,
    request_model,
    category,
    options_type,
    disable_flag,
    codec_flag,
    mapping,
):
    request = replace(
        request_model,
        **{
            category: options_type(
                mode=StreamMode.DISCARD,
            )
        },
    )

    arguments = builder.build(
        EXECUTABLE,
        request,
    )

    assert disable_flag in arguments
    assert codec_flag not in arguments

    assert mapping not in mapped_streams(
        arguments
    )


def test_audio_only_mapping(
    builder,
    request_model,
):
    request = replace(
        request_model,
        video=VideoOptions(
            mode=StreamMode.DISCARD,
        ),
        subtitles=SubtitleOptions(
            mode=StreamMode.DISCARD,
        ),
    )

    arguments = builder.build(
        EXECUTABLE,
        request,
    )

    assert mapped_streams(arguments) == [
        "0:a?",
    ]


def test_video_only_mapping(
    builder,
    request_model,
):
    request = replace(
        request_model,
        audio=AudioOptions(
            mode=StreamMode.DISCARD,
        ),
        subtitles=SubtitleOptions(
            mode=StreamMode.DISCARD,
        ),
    )

    arguments = builder.build(
        EXECUTABLE,
        request,
    )

    assert mapped_streams(arguments) == [
        "0:v?",
    ]


def test_preserve_metadata(
    builder,
    request_model,
):
    arguments = builder.build(
        EXECUTABLE,
        request_model,
    )

    assert argument_value(
        arguments,
        "-map_metadata",
    ) == "0"


def test_discard_metadata(
    builder,
    request_model,
):
    request = replace(
        request_model,
        preserve_metadata=False,
    )

    arguments = builder.build(
        EXECUTABLE,
        request,
    )

    for flag in (
        "-map_metadata",
        "-map_metadata:s",
        "-map_metadata:c",
    ):
        assert argument_value(
            arguments,
            flag,
        ) == "-1"


def test_paths_with_spaces(
    builder,
    request_model,
):
    executable = Path(
        "Program Files/FFmpeg/ffmpeg.exe"
    )

    request = replace(
        request_model,
        input_path=Path("my media/input file.mkv"),
        output_path=Path("my media/output file.mp4"),
    )

    arguments = builder.build(
        executable,
        request,
    )

    assert arguments[0] == str(executable)

    assert argument_value(
        arguments,
        "-i",
    ) == str(request.input_path)

    assert arguments[-1] == str(
        request.output_path
    )


def test_unicode_paths(
    builder,
    request_model,
):
    request = replace(
        request_model,
        input_path=Path("動画.mkv"),
        output_path=Path("動画.mp4"),
    )

    arguments = builder.build(
        EXECUTABLE,
        request,
    )

    assert argument_value(
        arguments,
        "-i",
    ) == str(request.input_path)

    assert arguments[-1] == str(
        request.output_path
    )


def test_structural_validation(
    builder,
    request_model,
):
    request = replace(
        request_model,
        output_path=request_model.input_path,
    )

    with pytest.raises(ValidationError):
        builder.build(
            EXECUTABLE,
            request,
        )


def test_encoder_specific_validation(
    builder,
    request_model,
):
    request = replace(
        request_model,
        video=VideoOptions(
            mode=StreamMode.ENCODE,
            encoder="mpeg4",
            quality=23,
        ),
    )

    with pytest.raises(ValidationError):
        builder.build(
            EXECUTABLE,
            request,
        )


def test_deterministic_command(
    builder,
    request_model,
):
    first = builder.build(
        EXECUTABLE,
        request_model,
    )

    second = builder.build(
        EXECUTABLE,
        request_model,
    )

    assert first == second
    assert first is not second


def test_independent_command_arguments(
    builder,
    request_model,
):
    first = builder.build(
        EXECUTABLE,
        request_model,
    )

    first.clear()

    second = builder.build(
        EXECUTABLE,
        request_model,
    )

    assert second
    assert second[0] == str(EXECUTABLE)


def test_complete_conversion_command(
    builder,
    request_model,
):
    request = replace(
        request_model,
        container="mp4",
        video=VideoOptions(
            mode=StreamMode.ENCODE,
            encoder="libx264",
            quality=23,
            preset="medium",
            width=1280,
            height=720,
            frame_rate=30,
        ),
        audio=AudioOptions(
            mode=StreamMode.ENCODE,
            encoder="aac",
            bit_rate=192_000,
            sample_rate=48_000,
            channels=2,
        ),
        subtitles=SubtitleOptions(
            mode=StreamMode.DISCARD,
        ),
        overwrite=True,
    )

    assert builder.build(
        EXECUTABLE,
        request,
    ) == [
        str(EXECUTABLE),
        "-hide_banner",
        "-nostdin",
        "-y",
        "-protocol_whitelist",
        "file",
        "-i",
        str(request.input_path),
        "-map",
        "0:v?",
        "-map",
        "0:a?",
        "-c:v",
        "libx264",
        "-crf",
        "23",
        "-preset",
        "medium",
        "-vf",
        "scale=1280:720",
        "-r",
        "30",
        "-c:a",
        "aac",
        "-b:a",
        "192000",
        "-ar",
        "48000",
        "-ac",
        "2",
        "-sn",
        "-map_metadata",
        "0",
        "-f",
        "mp4",
        str(request.output_path),
    ]


def test_local_file_protocol_whitelist():
    request = ConversionRequest(
        input_path=Path("input.mkv"),
        output_path=Path("output.mp4"),
    )

    command = FFmpegCommandBuilder().build(
        Path("ffmpeg.exe"),
        request,
    )

    index = command.index("-protocol_whitelist")

    assert command[index + 1] == "file"
    assert index < command.index("-i")
    assert command.count("-protocol_whitelist") == 1


@pytest.mark.parametrize(
    "encoder",
    ["flac", "alac", "pcm_s16le"],
)
def test_lossless_audio_command(
    builder,
    request_model,
    encoder,
):
    request = replace(
        request_model,
        audio=AudioOptions(
            mode=StreamMode.ENCODE,
            encoder=encoder,
            sample_rate=48_000,
            channels=2,
        ),
    )

    arguments = builder.build(
        EXECUTABLE,
        request,
    )

    assert argument_value(
        arguments, "-c:a"
    ) == encoder

    assert argument_value(
        arguments, "-ar"
    ) == "48000"

    assert argument_value(
        arguments, "-ac"
    ) == "2"

    assert "-b:a" not in arguments


@pytest.mark.parametrize(
    "encoder",
    ["flac", "alac", "pcm_s16le"],
)
def test_lossless_audio_command_rejects_bitrate(
    builder,
    request_model,
    encoder,
):
    request = replace(
        request_model,
        audio=AudioOptions(
            mode=StreamMode.ENCODE,
            encoder=encoder,
            bit_rate=192_000,
        ),
    )

    with pytest.raises(
        ValidationError,
        match="Audio bit rate is not supported",
    ):
        builder.build(
            EXECUTABLE,
            request,
        )


def test_ffv1_command(
    builder,
    request_model,
):
    request = replace(
        request_model,
        video=VideoOptions(
            mode=StreamMode.ENCODE,
            encoder="ffv1",
        ),
    )

    arguments = builder.build(
        EXECUTABLE,
        request,
    )

    assert argument_value(
        arguments, "-c:v"
    ) == "ffv1"

    assert "-b:v" not in arguments
    assert "-crf" not in arguments
    assert "-preset" not in arguments


def test_ffv1_command_rejects_bitrate(
    builder,
    request_model,
):
    request = replace(
        request_model,
        video=VideoOptions(
            mode=StreamMode.ENCODE,
            encoder="ffv1",
            bit_rate=2_000_000,
        ),
    )

    with pytest.raises(
        ValidationError,
        match="Video bit rate is not supported",
    ):
        builder.build(
            EXECUTABLE,
            request,
        )