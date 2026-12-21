"""Tests for remote media information models."""

from dataclasses import FrozenInstanceError

import pytest

from xenon.core.remote_media import (
    RemoteFormat,
    RemoteFormatType,
    RemoteMediaInfo,
)


def test_remote_format_defaults():
    format_info = RemoteFormat(
        format_id="137",
    )

    assert format_info.format_id == "137"

    for attribute in (
        "extension",
        "description",
        "protocol",
        "video_codec",
        "audio_codec",
        "width",
        "height",
        "frame_rate",
        "video_bit_rate",
        "audio_bit_rate",
        "total_bit_rate",
        "sample_rate",
        "audio_channels",
        "file_size",
        "approximate_file_size",
        "language",
        "has_drm",
    ):
        assert getattr(format_info, attribute) is None

    assert not format_info.has_video
    assert not format_info.has_audio

    assert (
        format_info.format_type
        == RemoteFormatType.UNKNOWN
    )

    assert format_info.estimated_size is None
    assert not format_info.is_size_estimated


def test_remote_format_metadata():
    format_info = RemoteFormat(
        format_id="22",
        extension="mp4",
        description="720p",
        protocol="https",
        video_codec="avc1.64001f",
        audio_codec="mp4a.40.2",
        width=1280,
        height=720,
        frame_rate=30.0,
        video_bit_rate=1500000.0,
        audio_bit_rate=128000.0,
        total_bit_rate=1628000.0,
        sample_rate=44100,
        audio_channels=2,
        file_size=12000000,
        approximate_file_size=12500000,
        language="en",
        has_drm=False,
    )

    assert format_info.format_id == "22"
    assert format_info.extension == "mp4"
    assert format_info.description == "720p"
    assert format_info.protocol == "https"

    assert format_info.video_codec == "avc1.64001f"
    assert format_info.audio_codec == "mp4a.40.2"

    assert format_info.width == 1280
    assert format_info.height == 720
    assert format_info.frame_rate == 30.0

    assert format_info.video_bit_rate == 1500000.0
    assert format_info.audio_bit_rate == 128000.0
    assert format_info.total_bit_rate == 1628000.0

    assert format_info.sample_rate == 44100
    assert format_info.audio_channels == 2

    assert format_info.file_size == 12000000
    assert format_info.approximate_file_size == 12500000

    assert format_info.language == "en"
    assert format_info.has_drm is False


@pytest.mark.parametrize(
    ("video_codec", "expected"),
    [
        ("h264", True),
        ("avc1.640028", True),
        ("vp9", True),
        ("av01.0.08M.08", True),
        ("none", False),
        (None, False),
    ],
)
def test_has_video(video_codec, expected):
    format_info = RemoteFormat(
        format_id="test",
        video_codec=video_codec,
    )

    assert format_info.has_video is expected


@pytest.mark.parametrize(
    ("audio_codec", "expected"),
    [
        ("aac", True),
        ("mp4a.40.2", True),
        ("opus", True),
        ("vorbis", True),
        ("none", False),
        (None, False),
    ],
)
def test_has_audio(audio_codec, expected):
    format_info = RemoteFormat(
        format_id="test",
        audio_codec=audio_codec,
    )

    assert format_info.has_audio is expected


@pytest.mark.parametrize(
    ("video_codec", "audio_codec", "expected"),
    [
        (
            "h264",
            "aac",
            RemoteFormatType.VIDEO_AUDIO,
        ),
        (
            "vp9",
            "opus",
            RemoteFormatType.VIDEO_AUDIO,
        ),
        (
            "h264",
            "none",
            RemoteFormatType.VIDEO_ONLY,
        ),
        (
            "vp9",
            "none",
            RemoteFormatType.VIDEO_ONLY,
        ),
        (
            "none",
            "aac",
            RemoteFormatType.AUDIO_ONLY,
        ),
        (
            "none",
            "opus",
            RemoteFormatType.AUDIO_ONLY,
        ),
        (
            "h264",
            None,
            RemoteFormatType.UNKNOWN,
        ),
        (
            None,
            "aac",
            RemoteFormatType.UNKNOWN,
        ),
        (
            None,
            None,
            RemoteFormatType.UNKNOWN,
        ),
        (
            "none",
            "none",
            RemoteFormatType.UNKNOWN,
        ),
        (
            "none",
            None,
            RemoteFormatType.UNKNOWN,
        ),
        (
            None,
            "none",
            RemoteFormatType.UNKNOWN,
        ),
    ],
)
def test_format_type(
    video_codec,
    audio_codec,
    expected,
):
    format_info = RemoteFormat(
        format_id="test",
        video_codec=video_codec,
        audio_codec=audio_codec,
    )

    assert format_info.format_type == expected


@pytest.mark.parametrize(
    (
        "file_size",
        "approximate_file_size",
        "expected_size",
        "expected_estimated",
    ),
    [
        (1000, None, 1000, False),
        (1000, 1200, 1000, False),
        (None, 1200, 1200, True),
        (None, None, None, False),
        (0, 1200, 0, False),
        (None, 0, 0, True),
    ],
)
def test_estimated_size(
    file_size,
    approximate_file_size,
    expected_size,
    expected_estimated,
):
    format_info = RemoteFormat(
        format_id="test",
        file_size=file_size,
        approximate_file_size=approximate_file_size,
    )

    assert format_info.estimated_size == expected_size

    assert (
        format_info.is_size_estimated
        is expected_estimated
    )


@pytest.mark.parametrize(
    "has_drm",
    [True, False, None],
)
def test_drm_status_preserved(has_drm):
    format_info = RemoteFormat(
        format_id="test",
        has_drm=has_drm,
    )

    assert format_info.has_drm is has_drm


def test_remote_format_is_immutable():
    format_info = RemoteFormat(
        format_id="137",
    )

    with pytest.raises(FrozenInstanceError):
        setattr(
            format_info,
            "format_id",
            "140",
        )


@pytest.fixture
def remote_formats():
    return (
        RemoteFormat(
            format_id="22",
            extension="mp4",
            video_codec="h264",
            audio_codec="aac",
        ),
        RemoteFormat(
            format_id="137",
            extension="mp4",
            video_codec="h264",
            audio_codec="none",
        ),
        RemoteFormat(
            format_id="140",
            extension="m4a",
            video_codec="none",
            audio_codec="aac",
        ),
        RemoteFormat(
            format_id="unknown",
        ),
        RemoteFormat(
            format_id="18",
            extension="mp4",
            video_codec="h264",
            audio_codec="aac",
        ),
        RemoteFormat(
            format_id="248",
            extension="webm",
            video_codec="vp9",
            audio_codec="none",
        ),
        RemoteFormat(
            format_id="251",
            extension="webm",
            video_codec="none",
            audio_codec="opus",
        ),
    )


@pytest.fixture
def remote_media(remote_formats):
    return RemoteMediaInfo(
        url="https://example.com/media",
        media_id="media123",
        title="Example media",
        formats=remote_formats,
    )


def test_remote_media_defaults():
    media = RemoteMediaInfo(
        url="https://example.com/media",
        media_id="media123",
        title="Example media",
    )

    assert media.url == "https://example.com/media"
    assert media.media_id == "media123"
    assert media.title == "Example media"

    for attribute in (
        "webpage_url",
        "extractor",
        "extractor_key",
        "description",
        "uploader",
        "duration",
        "thumbnail_url",
        "is_live",
        "live_status",
    ):
        assert getattr(media, attribute) is None

    assert media.formats == ()


def test_remote_media_metadata(remote_formats):
    media = RemoteMediaInfo(
        url="https://example.com/media",
        media_id="media123",
        title="Example media",
        webpage_url="https://example.com/watch",
        extractor="example",
        extractor_key="Example",
        description="Example description",
        uploader="Example uploader",
        duration=120.5,
        thumbnail_url="https://example.com/thumbnail.jpg",
        is_live=False,
        live_status="not_live",
        formats=remote_formats,
    )

    assert media.url == "https://example.com/media"
    assert media.media_id == "media123"
    assert media.title == "Example media"

    assert media.webpage_url == "https://example.com/watch"
    assert media.extractor == "example"
    assert media.extractor_key == "Example"

    assert media.description == "Example description"
    assert media.uploader == "Example uploader"
    assert media.duration == 120.5

    assert (
        media.thumbnail_url
        == "https://example.com/thumbnail.jpg"
    )

    assert media.is_live is False
    assert media.live_status == "not_live"

    assert media.formats == remote_formats


def test_combined_formats(
    remote_media,
    remote_formats,
):
    assert remote_media.combined_formats == (
        remote_formats[0],
        remote_formats[4],
    )


def test_video_only_formats(
    remote_media,
    remote_formats,
):
    assert remote_media.video_only_formats == (
        remote_formats[1],
        remote_formats[5],
    )


def test_audio_only_formats(
    remote_media,
    remote_formats,
):
    assert remote_media.audio_only_formats == (
        remote_formats[2],
        remote_formats[6],
    )


def test_unknown_formats(
    remote_media,
    remote_formats,
):
    assert remote_media.unknown_formats == (
        remote_formats[3],
    )


@pytest.mark.parametrize(
    "attribute",
    [
        "combined_formats",
        "video_only_formats",
        "audio_only_formats",
        "unknown_formats",
    ],
)
def test_empty_format_collection(attribute):
    media = RemoteMediaInfo(
        url="https://example.com/media",
        media_id="media123",
        title="Example media",
    )

    assert getattr(media, attribute) == ()


@pytest.mark.parametrize(
    ("format_id", "index"),
    [
        ("22", 0),
        ("137", 1),
        ("140", 2),
        ("unknown", 3),
        ("18", 4),
        ("248", 5),
        ("251", 6),
    ],
)
def test_find_format(
    remote_media,
    remote_formats,
    format_id,
    index,
):
    assert (
        remote_media.find_format(format_id)
        is remote_formats[index]
    )


@pytest.mark.parametrize(
    "format_id",
    [
        "",
        "missing",
        "UNKNOWN",
        "0137",
        "137 ",
    ],
)
def test_find_missing_format(
    remote_media,
    format_id,
):
    assert remote_media.find_format(format_id) is None


def test_find_format_with_empty_collection():
    media = RemoteMediaInfo(
        url="https://example.com/media",
        media_id="media123",
        title="Example media",
    )

    assert media.find_format("137") is None


def test_format_order_preserved(
    remote_media,
    remote_formats,
):
    assert remote_media.formats == remote_formats


def test_format_filtering_does_not_modify_collection(
    remote_media,
    remote_formats,
):
    _ = remote_media.combined_formats
    _ = remote_media.video_only_formats
    _ = remote_media.audio_only_formats
    _ = remote_media.unknown_formats

    assert remote_media.formats == remote_formats


def test_format_categories_are_disjoint(remote_media):
    categories = (
        remote_media.combined_formats,
        remote_media.video_only_formats,
        remote_media.audio_only_formats,
        remote_media.unknown_formats,
    )

    classified = tuple(
        format_info
        for category in categories
        for format_info in category
    )

    assert len(classified) == len(remote_media.formats)
    assert set(classified) == set(remote_media.formats)


@pytest.mark.parametrize(
    "is_live",
    [True, False, None],
)
def test_live_status_preserved(is_live):
    media = RemoteMediaInfo(
        url="https://example.com/media",
        media_id="media123",
        title="Example media",
        is_live=is_live,
    )

    assert media.is_live is is_live


def test_remote_media_is_immutable(remote_media):
    with pytest.raises(FrozenInstanceError):
        setattr(
            remote_media,
            "title",
            "Changed title",
        )


def test_remote_media_formats_are_immutable(
    remote_media,
):
    with pytest.raises(FrozenInstanceError):
        setattr(
            remote_media,
            "formats",
            (),
        )


def test_remote_media_contains_immutable_formats(
    remote_media,
):
    with pytest.raises(FrozenInstanceError):
        setattr(
            remote_media.formats[0],
            "format_id",
            "changed",
        )