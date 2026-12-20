"""Tests for generated media validation."""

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
from xenon.core.conversion_output_validation import (
    validate_conversion_output,
)
from xenon.core.errors import FFmpegVerificationError
from xenon.core.media import (
    AudioStream,
    MediaFormat,
    MediaInfo,
    MediaStream,
    SubtitleStream,
    VideoStream,
)


@pytest.fixture
def request_model():
    return ConversionRequest(
        input_path=Path("input.mkv"),
        output_path=Path("output.mkv"),
    )


@pytest.fixture
def video():
    return VideoStream(
        index=0,
        codec_type="video",
        codec_name="h264",
    )


@pytest.fixture
def audio():
    return AudioStream(
        index=1,
        codec_type="audio",
        codec_name="aac",
    )


@pytest.fixture
def subtitle():
    return SubtitleStream(
        index=2,
        codec_type="subtitle",
        codec_name="subrip",
    )


def make_media(*streams):
    return MediaInfo(
        format=MediaFormat(
            filename="media.mkv",
        ),
        streams=streams,
    )


def test_matching_streams(
    request_model,
    video,
    audio,
    subtitle,
):
    media = make_media(video, audio, subtitle)

    validate_conversion_output(
        request_model,
        media,
        media,
    )


def test_audio_only(request_model, audio):
    media = make_media(audio)

    validate_conversion_output(
        request_model,
        media,
        media,
    )


def test_video_only(request_model, video):
    media = make_media(video)

    validate_conversion_output(
        request_model,
        media,
        media,
    )


def test_missing_video(
    request_model,
    video,
    audio,
):
    with pytest.raises(
        FFmpegVerificationError,
        match="video stream count",
    ):
        validate_conversion_output(
            request_model,
            make_media(video, audio),
            make_media(audio),
        )


def test_missing_audio(
    request_model,
    video,
    audio,
):
    with pytest.raises(
        FFmpegVerificationError,
        match="audio stream count",
    ):
        validate_conversion_output(
            request_model,
            make_media(video, audio),
            make_media(video),
        )


def test_missing_subtitle(
    request_model,
    video,
    subtitle,
):
    with pytest.raises(
        FFmpegVerificationError,
        match="subtitle stream count",
    ):
        validate_conversion_output(
            request_model,
            make_media(video, subtitle),
            make_media(video),
        )


def test_unexpected_video(
    request_model,
    video,
    audio,
):
    with pytest.raises(
        FFmpegVerificationError,
        match="video stream count",
    ):
        validate_conversion_output(
            request_model,
            make_media(audio),
            make_media(video, audio),
        )


def test_unexpected_audio(
    request_model,
    video,
    audio,
):
    with pytest.raises(
        FFmpegVerificationError,
        match="audio stream count",
    ):
        validate_conversion_output(
            request_model,
            make_media(video),
            make_media(video, audio),
        )


def test_unexpected_subtitle(
    request_model,
    video,
    subtitle,
):
    with pytest.raises(
        FFmpegVerificationError,
        match="subtitle stream count",
    ):
        validate_conversion_output(
            request_model,
            make_media(video),
            make_media(video, subtitle),
        )


def test_discard_video(
    request_model,
    video,
    audio,
):
    request = replace(
        request_model,
        video=VideoOptions(
            mode=StreamMode.DISCARD,
        ),
    )

    validate_conversion_output(
        request,
        make_media(video, audio),
        make_media(audio),
    )


def test_discard_audio(
    request_model,
    video,
    audio,
):
    request = replace(
        request_model,
        audio=AudioOptions(
            mode=StreamMode.DISCARD,
        ),
    )

    validate_conversion_output(
        request,
        make_media(video, audio),
        make_media(video),
    )


def test_discard_subtitles(
    request_model,
    video,
    subtitle,
):
    request = replace(
        request_model,
        subtitles=SubtitleOptions(
            mode=StreamMode.DISCARD,
        ),
    )

    validate_conversion_output(
        request,
        make_media(video, subtitle),
        make_media(video),
    )


def test_discarded_video_still_present(
    request_model,
    video,
    audio,
):
    request = replace(
        request_model,
        video=VideoOptions(
            mode=StreamMode.DISCARD,
        ),
    )

    media = make_media(video, audio)

    with pytest.raises(
        FFmpegVerificationError,
        match="video stream count",
    ):
        validate_conversion_output(
            request,
            media,
            media,
        )


def test_multiple_audio_streams(
    request_model,
    audio,
):
    second_audio = replace(
        audio,
        index=2,
    )

    media = make_media(audio, second_audio)

    validate_conversion_output(
        request_model,
        media,
        media,
    )


def test_lost_audio_track(
    request_model,
    audio,
):
    second_audio = replace(
        audio,
        index=2,
    )

    with pytest.raises(
        FFmpegVerificationError,
        match="expected 2, received 1",
    ):
        validate_conversion_output(
            request_model,
            make_media(audio, second_audio),
            make_media(audio),
        )


def test_empty_output(request_model):
    with pytest.raises(
        FFmpegVerificationError,
        match="no media streams",
    ):
        validate_conversion_output(
            request_model,
            make_media(),
            make_media(),
        )


def test_unsupported_output_stream(
    request_model,
    audio,
):
    data = MediaStream(
        index=3,
        codec_type="data",
    )

    with pytest.raises(
        FFmpegVerificationError,
        match="unsupported stream types",
    ):
        validate_conversion_output(
            request_model,
            make_media(audio),
            make_media(audio, data),
        )


def test_encoded_codec_can_change(
    request_model,
    video,
):
    request = replace(
        request_model,
        video=VideoOptions(
            mode=StreamMode.ENCODE,
            encoder="libx265",
        ),
    )

    encoded = replace(
        video,
        codec_name="hevc",
    )

    validate_conversion_output(
        request,
        make_media(video),
        make_media(encoded),
    )