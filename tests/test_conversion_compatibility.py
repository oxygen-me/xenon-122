"""Tests for conversion compatibility policies."""

from pathlib import Path

import pytest

from xenon.core.conversion import (
    AudioOptions,
    ConversionRequest,
    StreamMode,
    SubtitleOptions,
    VideoOptions,
)

from xenon.core.conversion_compatibility import (
    CONTAINER_COMPATIBILITY,
    can_copy_streams,
    filter_compatible_encoders,
    get_container_compatibility,
    preferred_encoder,
    recommend_stream_configuration,
    supports_codec,
    supports_encoder,
    supports_stream,
    validate_conversion_compatibility,
)

from xenon.core.errors import ValidationError
from xenon.core.ffmpeg_capabilities import CodecType

from xenon.core.media import (
    AudioStream,
    MediaFormat,
    MediaInfo,
    VideoStream,
)

from xenon.gui.conversion_presentation import (
    CONTAINER_OPTIONS,
)


VIDEO = CodecType.VIDEO
AUDIO = CodecType.AUDIO
SUBTITLE = CodecType.SUBTITLE


@pytest.fixture
def mp4():
    return CONTAINER_COMPATIBILITY[".mp4"]


@pytest.fixture
def webm():
    return CONTAINER_COMPATIBILITY[".webm"]


@pytest.fixture
def media():
    return MediaInfo(
        format=MediaFormat(
            filename="input.mkv",
        ),
        streams=(
            VideoStream(
                index=0,
                codec_type="video",
                codec_name="h264",
            ),
            AudioStream(
                index=1,
                codec_type="audio",
                codec_name="aac",
            ),
        ),
    )


def make_request(
    extension=".mp4",
    *,
    container=None,
    video=None,
    audio=None,
    subtitles=None,
):
    return ConversionRequest(
        input_path=Path("input.mkv"),
        output_path=Path(
            f"output{extension}"
        ),
        container=container,
        video=video or VideoOptions(),
        audio=audio or AudioOptions(),
        subtitles=(
            subtitles or SubtitleOptions()
        ),
    )


@pytest.mark.parametrize(
    "option",
    CONTAINER_OPTIONS,
)
def test_container_has_profile(option):
    profile = get_container_compatibility(
        option.extension,
        option.muxer,
    )

    assert profile is not None
    assert profile.extension == option.extension
    assert profile.muxer == option.muxer


def test_profile_count():
    assert len(CONTAINER_COMPATIBILITY) == 19


def test_uppercase_extension():
    assert get_container_compatibility(
        ".MP4"
    ) is CONTAINER_COMPATIBILITY[".mp4"]


def test_unknown_extension():
    assert get_container_compatibility(
        ".unknown"
    ) is None


def test_matching_muxer():
    assert get_container_compatibility(
        ".mp4",
        "mp4",
    ) is not None


def test_mismatched_muxer():
    assert get_container_compatibility(
        ".mp4",
        "webm",
    ) is None


def test_matroska_audio_profile():
    profile = get_container_compatibility(
        ".mka",
        "matroska",
    )

    assert supports_stream(profile, AUDIO)
    assert not supports_stream(profile, VIDEO)


def test_asf_audio_profile():
    profile = get_container_compatibility(
        ".wma",
        "asf",
    )

    assert supports_stream(profile, AUDIO)
    assert not supports_stream(profile, VIDEO)


def test_profiles_are_read_only():
    with pytest.raises(TypeError):
        CONTAINER_COMPATIBILITY[".new"] = None


@pytest.mark.parametrize(
    "extension",
    (
        ".mp3",
        ".m4a",
        ".wav",
        ".flac",
        ".aac",
        ".opus",
        ".aiff",
        ".wma",
        ".mka",
    ),
)
def test_audio_only_formats(extension):
    profile = CONTAINER_COMPATIBILITY[extension]

    assert supports_stream(profile, AUDIO)
    assert not supports_stream(profile, VIDEO)
    assert not supports_stream(profile, SUBTITLE)


@pytest.mark.parametrize(
    "extension",
    (".mp4", ".mkv", ".webm"),
)
def test_multimedia_formats(extension):
    profile = CONTAINER_COMPATIBILITY[extension]

    assert supports_stream(profile, VIDEO)
    assert supports_stream(profile, AUDIO)
    assert supports_stream(profile, SUBTITLE)


def test_ogg_supports_video():
    profile = CONTAINER_COMPATIBILITY[".ogg"]

    assert supports_stream(profile, VIDEO)
    assert supports_stream(profile, AUDIO)


def test_avi_subtitles_unsupported():
    profile = CONTAINER_COMPATIBILITY[".avi"]

    assert not supports_stream(profile, SUBTITLE)


@pytest.mark.parametrize(
    "codec_type,codec,expected",
    (
        (VIDEO, "h264", True),
        (VIDEO, "hevc", True),
        (VIDEO, "vp8", False),
        (VIDEO, "ffv1", False),
        (AUDIO, "aac", True),
        (AUDIO, "flac", False),
        (SUBTITLE, "mov_text", True),
        (SUBTITLE, "subrip", False),
        (VIDEO, None, False),
    ),
)
def test_mp4_codec_support(
    mp4,
    codec_type,
    codec,
    expected,
):
    assert supports_codec(
        mp4,
        codec_type,
        codec,
    ) == expected


@pytest.mark.parametrize(
    "codec_type,codec,expected",
    (
        (VIDEO, "vp8", True),
        (VIDEO, "vp9", True),
        (VIDEO, "av1", True),
        (VIDEO, "h264", False),
        (AUDIO, "opus", True),
        (AUDIO, "vorbis", True),
        (AUDIO, "aac", False),
        (SUBTITLE, "webvtt", True),
        (SUBTITLE, "ass", False),
    ),
)
def test_webm_codec_support(
    webm,
    codec_type,
    codec,
    expected,
):
    assert supports_codec(
        webm,
        codec_type,
        codec,
    ) == expected


def test_codec_name_is_not_encoder_name(mp4):
    assert supports_codec(
        mp4,
        VIDEO,
        "h264",
    )

    assert not supports_encoder(
        mp4,
        VIDEO,
        "h264",
    )

    assert supports_encoder(
        mp4,
        VIDEO,
        "libx264",
    )


def test_encoder_name_is_not_codec_name(mp4):
    assert not supports_codec(
        mp4,
        VIDEO,
        "libx264",
    )


def test_unknown_encoder(mp4):
    assert not supports_encoder(
        mp4,
        VIDEO,
        "unknown_encoder",
    )


def test_missing_encoder(mp4):
    assert not supports_encoder(
        mp4,
        VIDEO,
        None,
    )


def test_encoder_category_mismatch(mp4):
    assert not supports_encoder(
        mp4,
        AUDIO,
        "libx264",
    )


def test_encoder_filtering(webm):
    assert filter_compatible_encoders(
        webm,
        VIDEO,
        (
            "libx264",
            "libvpx",
            "libvpx-vp9",
            "ffv1",
        ),
    ) == (
        "libvpx-vp9",
        "libvpx",
    )


def test_encoder_preference_order(mp4):
    assert filter_compatible_encoders(
        mp4,
        VIDEO,
        (
            "mpeg4",
            "libx265",
            "libx264",
        ),
    ) == (
        "libx264",
        "libx265",
        "mpeg4",
    )


def test_encoder_filter_removes_duplicates(mp4):
    assert filter_compatible_encoders(
        mp4,
        VIDEO,
        ("libx264", "libx264"),
    ) == ("libx264",)


def test_empty_available_encoders(mp4):
    assert filter_compatible_encoders(
        mp4,
        VIDEO,
        (),
    ) == ()


def test_no_compatible_encoders(webm):
    assert filter_compatible_encoders(
        webm,
        VIDEO,
        ("libx264",),
    ) == ()


def test_unsupported_category_has_no_encoders():
    profile = CONTAINER_COMPATIBILITY[".mp3"]

    assert filter_compatible_encoders(
        profile,
        VIDEO,
        ("libx264",),
    ) == ()


def test_preferred_encoder(mp4):
    assert preferred_encoder(
        mp4,
        VIDEO,
        ("libx265", "libx264"),
    ) == "libx264"


def test_preferred_encoder_fallback(mp4):
    assert preferred_encoder(
        mp4,
        VIDEO,
        ("mpeg4",),
    ) == "mpeg4"


def test_no_preferred_encoder(mp4):
    assert preferred_encoder(
        mp4,
        VIDEO,
        ("ffv1",),
    ) is None


def test_copy_single_stream(mp4):
    assert can_copy_streams(
        mp4,
        VIDEO,
        ("h264",),
    )


def test_copy_multiple_compatible_streams(mp4):
    assert can_copy_streams(
        mp4,
        VIDEO,
        ("h264", "hevc"),
    )


def test_copy_mixed_compatibility(mp4):
    assert not can_copy_streams(
        mp4,
        VIDEO,
        ("h264", "ffv1"),
    )


def test_copy_unknown_codec(mp4):
    assert not can_copy_streams(
        mp4,
        VIDEO,
        ("h264", None),
    )


def test_copy_empty_category(mp4):
    assert not can_copy_streams(
        mp4,
        VIDEO,
        (),
    )


def test_recommend_copy(mp4):
    result = recommend_stream_configuration(
        mp4,
        VIDEO,
        ("h264",),
        ("libx264",),
    )

    assert result.mode == StreamMode.COPY
    assert result.encoder is None
    assert result.is_available


def test_copy_does_not_require_encoder(mp4):
    result = recommend_stream_configuration(
        mp4,
        VIDEO,
        ("h264",),
        (),
    )

    assert result.mode == StreamMode.COPY
    assert result.is_available


def test_recommend_encoding(webm):
    result = recommend_stream_configuration(
        webm,
        VIDEO,
        ("h264",),
        ("libvpx-vp9",),
    )

    assert result.mode == StreamMode.ENCODE
    assert result.encoder == "libvpx-vp9"
    assert result.is_available


def test_recommend_audio_encoding(webm):
    result = recommend_stream_configuration(
        webm,
        AUDIO,
        ("aac",),
        ("libopus", "libvorbis"),
    )

    assert result.mode == StreamMode.ENCODE
    assert result.encoder == "libopus"


def test_recommend_missing_category(mp4):
    result = recommend_stream_configuration(
        mp4,
        VIDEO,
        (),
        ("libx264",),
    )

    assert result.mode == StreamMode.DISCARD
    assert result.encoder is None
    assert result.reason == "No source streams."


def test_recommend_unsupported_category():
    profile = CONTAINER_COMPATIBILITY[".flac"]

    result = recommend_stream_configuration(
        profile,
        VIDEO,
        ("h264",),
        ("libx264",),
    )

    assert result.mode == StreamMode.DISCARD
    assert result.encoder is None
    assert result.reason is not None


def test_missing_encoder_blocks_recommendation(webm):
    result = recommend_stream_configuration(
        webm,
        VIDEO,
        ("h264",),
        (),
    )

    assert result.mode == StreamMode.ENCODE
    assert result.encoder is None
    assert not result.is_available


def test_recommend_encoder_fallback(webm):
    result = recommend_stream_configuration(
        webm,
        VIDEO,
        ("h264",),
        ("libvpx",),
    )

    assert result.encoder == "libvpx"


def test_mixed_codecs_require_encoding(mp4):
    result = recommend_stream_configuration(
        mp4,
        VIDEO,
        ("h264", "ffv1"),
        ("libx264",),
    )

    assert result.mode == StreamMode.ENCODE
    assert result.encoder == "libx264"


def test_unknown_codec_requires_encoding(mp4):
    result = recommend_stream_configuration(
        mp4,
        VIDEO,
        (None,),
        ("libx264",),
    )

    assert result.mode == StreamMode.ENCODE
    assert result.encoder == "libx264"


def test_compatible_copy_request(media):
    validate_conversion_compatibility(
        make_request(),
        media,
    )


def test_incompatible_video_copy(media):
    request = make_request(
        ".webm",
        audio=AudioOptions(
            mode=StreamMode.DISCARD,
        ),
    )

    with pytest.raises(
        ValidationError,
        match="Cannot copy video codec",
    ):
        validate_conversion_compatibility(
            request,
            media,
        )


def test_incompatible_audio_copy(media):
    request = make_request(
        ".webm",
        video=VideoOptions(
            mode=StreamMode.DISCARD,
        ),
    )

    with pytest.raises(
        ValidationError,
        match="Cannot copy audio codec",
    ):
        validate_conversion_compatibility(
            request,
            media,
        )


def test_compatible_video_encoder(media):
    request = make_request(
        video=VideoOptions(
            mode=StreamMode.ENCODE,
            encoder="libx264",
        ),
    )

    validate_conversion_compatibility(
        request,
        media,
    )


def test_incompatible_video_encoder(media):
    request = make_request(
        video=VideoOptions(
            mode=StreamMode.ENCODE,
            encoder="ffv1",
        ),
    )

    with pytest.raises(
        ValidationError,
        match="ffv1",
    ):
        validate_conversion_compatibility(
            request,
            media,
        )


def test_unsupported_video_category(media):
    request = make_request(".mp3")

    with pytest.raises(
        ValidationError,
        match="does not support video",
    ):
        validate_conversion_compatibility(
            request,
            media,
        )


def test_valid_audio_only_request(media):
    request = make_request(
        ".mp3",
        video=VideoOptions(
            mode=StreamMode.DISCARD,
        ),
        audio=AudioOptions(
            mode=StreamMode.ENCODE,
            encoder="libmp3lame",
        ),
        subtitles=SubtitleOptions(
            mode=StreamMode.DISCARD,
        ),
    )

    validate_conversion_compatibility(
        request,
        media,
    )


def test_discarded_categories_are_ignored(media):
    request = make_request(
        ".webm",
        video=VideoOptions(
            mode=StreamMode.DISCARD,
        ),
        audio=AudioOptions(
            mode=StreamMode.ENCODE,
            encoder="libopus",
        ),
        subtitles=SubtitleOptions(
            mode=StreamMode.DISCARD,
        ),
    )

    validate_conversion_compatibility(
        request,
        media,
    )


def test_encoder_validation_without_media():
    request = make_request(
        video=VideoOptions(
            mode=StreamMode.ENCODE,
            encoder="ffv1",
        ),
    )

    with pytest.raises(ValidationError):
        validate_conversion_compatibility(
            request
        )


def test_copy_validation_without_media():
    validate_conversion_compatibility(
        make_request(".webm")
    )


def test_unknown_format_not_restricted(media):
    validate_conversion_compatibility(
        make_request(".unknown"),
        media,
    )


def test_explicit_muxer_mismatch_not_restricted(media):
    request = make_request(
        ".webm",
        container="matroska",
    )

    validate_conversion_compatibility(
        request,
        media,
    )


def test_absent_stream_category_ignored():
    media = MediaInfo(
        format=MediaFormat(
            filename="input.wav",
        ),
        streams=(
            AudioStream(
                index=0,
                codec_type="audio",
                codec_name="mp3",
            ),
        ),
    )

    validate_conversion_compatibility(
        make_request(".mp3"),
        media,
    )


def test_unknown_source_codec_rejected():
    media = MediaInfo(
        format=MediaFormat(
            filename="input.mkv",
        ),
        streams=(
            VideoStream(
                index=0,
                codec_type="video",
            ),
        ),
    )

    with pytest.raises(
        ValidationError,
        match="unknown",
    ):
        validate_conversion_compatibility(
            make_request(),
            media,
        )