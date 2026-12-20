"""Tests for conversion capability filtering."""

from xenon.core.ffmpeg_capabilities import (
    CodecCapability,
    CodecType,
    FFmpegCapabilities,
    FormatCapability,
)
from xenon.gui.conversion_presentation import (
    get_available_containers,
    get_available_encoders,
)


def make_encoder(
    name: str,
    codec_type: CodecType,
) -> CodecCapability:
    return CodecCapability(
        name=name,
        codec_type=codec_type,
        description=name,
        flags="......",
    )


def make_muxer(name: str) -> FormatCapability:
    return FormatCapability(
        names=(name,),
        description=name,
    )


def test_empty_containers():
    assert get_available_containers(
        FFmpegCapabilities()
    ) == ()


def test_filters_containers():
    capabilities = FFmpegCapabilities(
        muxers=(make_muxer("mp4"),),
    )

    options = get_available_containers(capabilities)

    assert tuple(
        option.extension for option in options
    ) == (".mp4",)


def test_shared_muxer():
    capabilities = FFmpegCapabilities(
        muxers=(make_muxer("matroska"),),
    )

    options = get_available_containers(capabilities)

    assert tuple(
        option.extension for option in options
    ) == (".mkv", ".mka")


def test_unsupported_muxer_excluded():
    capabilities = FFmpegCapabilities(
        muxers=(make_muxer("null"),),
    )

    assert get_available_containers(capabilities) == ()


def test_container_order_preserved():
    capabilities = FFmpegCapabilities(
        muxers=(
            make_muxer("webm"),
            make_muxer("mp4"),
        ),
    )

    options = get_available_containers(capabilities)

    assert tuple(
        option.extension for option in options
    ) == (".mp4", ".webm")


def test_muxer_alias():
    capabilities = FFmpegCapabilities(
        muxers=(
            FormatCapability(
                names=("alias", "mp4"),
                description="MP4",
            ),
        ),
    )

    options = get_available_containers(capabilities)

    assert len(options) == 1
    assert options[0].extension == ".mp4"


def test_empty_encoders():
    assert get_available_encoders(
        FFmpegCapabilities(),
        CodecType.VIDEO,
    ) == ()


def test_filters_video_encoders():
    capabilities = FFmpegCapabilities(
        encoders=(
            make_encoder("libx264", CodecType.VIDEO),
            make_encoder("aac", CodecType.AUDIO),
        ),
    )

    assert get_available_encoders(
        capabilities,
        CodecType.VIDEO,
    ) == ("libx264",)


def test_filters_audio_encoders():
    capabilities = FFmpegCapabilities(
        encoders=(
            make_encoder("libx264", CodecType.VIDEO),
            make_encoder("aac", CodecType.AUDIO),
        ),
    )

    assert get_available_encoders(
        capabilities,
        CodecType.AUDIO,
    ) == ("aac",)


def test_filters_subtitle_encoders():
    capabilities = FFmpegCapabilities(
        encoders=(
            make_encoder("srt", CodecType.SUBTITLE),
            make_encoder("aac", CodecType.AUDIO),
        ),
    )

    assert get_available_encoders(
        capabilities,
        CodecType.SUBTITLE,
    ) == ("srt",)


def test_encoders_sorted():
    capabilities = FFmpegCapabilities(
        encoders=(
            make_encoder("libx265", CodecType.VIDEO),
            make_encoder("libx264", CodecType.VIDEO),
            make_encoder("av1", CodecType.VIDEO),
        ),
    )

    assert get_available_encoders(
        capabilities,
        CodecType.VIDEO,
    ) == ("av1", "libx264", "libx265")


def test_duplicate_encoders_removed():
    encoder = make_encoder(
        "libx264",
        CodecType.VIDEO,
    )

    capabilities = FFmpegCapabilities(
        encoders=(encoder, encoder),
    )

    assert get_available_encoders(
        capabilities,
        CodecType.VIDEO,
    ) == ("libx264",)