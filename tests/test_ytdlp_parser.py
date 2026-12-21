"""Tests for yt-dlp remote media information parsing."""

from copy import deepcopy

import pytest

from xenon.core.errors import (
    ValidationError,
    YtDlpExtractionError,
    YtDlpParseError,
)
from xenon.core.remote_media import (
    RemoteFormat,
    RemoteFormatType,
    RemoteMediaInfo,
)
from xenon.engines.ytdlp_parser import parse_remote_media


URL = "https://example.com/media"


@pytest.fixture
def raw_media():
    return {
        "id": "media123",
        "title": "Example media",
        "webpage_url": "https://example.com/watch",
        "extractor": "example",
        "extractor_key": "Example",
        "description": "Example description",
        "uploader": "Example uploader",
        "duration": 120.5,
        "thumbnail": "https://example.com/image.jpg",
        "is_live": False,
        "live_status": "not_live",
        "formats": [
            {
                "format_id": "22",
                "ext": "mp4",
                "format_note": "720p",
                "protocol": "https",
                "vcodec": "avc1.64001f",
                "acodec": "mp4a.40.2",
                "width": 1280,
                "height": 720,
                "fps": 30.0,
                "vbr": 1500.0,
                "abr": 128.0,
                "tbr": 1628.0,
                "asr": 44100,
                "audio_channels": 2,
                "filesize": 12000000,
                "filesize_approx": 12500000,
                "language": "en",
                "has_drm": False,
            },
            {
                "format_id": "137",
                "ext": "mp4",
                "vcodec": "avc1.640028",
                "acodec": "none",
                "width": 1920,
                "height": 1080,
            },
            {
                "format_id": "251",
                "ext": "webm",
                "vcodec": "none",
                "acodec": "opus",
                "abr": 160.0,
            },
        ],
    }


def test_parse_media_metadata(raw_media):
    media = parse_remote_media(
        raw_media,
        url=URL,
    )

    assert isinstance(media, RemoteMediaInfo)

    assert media.url == URL
    assert media.media_id == "media123"
    assert media.title == "Example media"

    assert (
        media.webpage_url
        == "https://example.com/watch"
    )

    assert media.extractor == "example"
    assert media.extractor_key == "Example"
    assert media.description == "Example description"
    assert media.uploader == "Example uploader"
    assert media.duration == 120.5

    assert (
        media.thumbnail_url
        == "https://example.com/image.jpg"
    )

    assert media.is_live is False
    assert media.live_status == "not_live"


def test_parse_combined_format(raw_media):
    media = parse_remote_media(
        raw_media,
        url=URL,
    )

    format_info = media.formats[0]

    assert isinstance(format_info, RemoteFormat)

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

    assert (
        format_info.format_type
        == RemoteFormatType.VIDEO_AUDIO
    )


def test_parse_video_only_format(raw_media):
    media = parse_remote_media(
        raw_media,
        url=URL,
    )

    format_info = media.formats[1]

    assert format_info.format_id == "137"
    assert format_info.width == 1920
    assert format_info.height == 1080

    assert (
        format_info.format_type
        == RemoteFormatType.VIDEO_ONLY
    )


def test_parse_audio_only_format(raw_media):
    media = parse_remote_media(
        raw_media,
        url=URL,
    )

    format_info = media.formats[2]

    assert format_info.format_id == "251"
    assert format_info.audio_codec == "opus"
    assert format_info.audio_bit_rate == 160000.0

    assert (
        format_info.format_type
        == RemoteFormatType.AUDIO_ONLY
    )


def test_format_order_preserved(raw_media):
    media = parse_remote_media(
        raw_media,
        url=URL,
    )

    assert tuple(
        item.format_id for item in media.formats
    ) == ("22", "137", "251")


def test_parser_does_not_modify_input(raw_media):
    original = deepcopy(raw_media)

    parse_remote_media(
        raw_media,
        url=URL,
    )

    assert raw_media == original


def test_missing_optional_media_fields():
    media = parse_remote_media(
        {
            "id": "example",
            "title": "Example",
        },
        url=URL,
    )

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


def test_missing_optional_format_fields(raw_media):
    raw_media["formats"] = [
        {"format_id": "example"}
    ]

    media = parse_remote_media(
        raw_media,
        url=URL,
    )

    assert media.formats == (
        RemoteFormat(format_id="example"),
    )


def test_format_description_fallback(raw_media):
    format_data = raw_media["formats"][0]

    del format_data["format_note"]

    format_data["format"] = "22 - 720p"

    media = parse_remote_media(
        raw_media,
        url=URL,
    )

    assert media.formats[0].description == "22 - 720p"


def test_format_note_preferred(raw_media):
    raw_media["formats"][0]["format"] = "Fallback"

    media = parse_remote_media(
        raw_media,
        url=URL,
    )

    assert media.formats[0].description == "720p"


def test_single_format_fallback():
    media = parse_remote_media(
        {
            "id": "example",
            "title": "Example",
            "format_id": "direct",
            "ext": "mp4",
            "vcodec": "h264",
            "acodec": "aac",
        },
        url=URL,
    )

    assert len(media.formats) == 1

    assert media.formats[0].format_id == "direct"

    assert (
        media.formats[0].format_type
        == RemoteFormatType.VIDEO_AUDIO
    )


def test_explicit_empty_formats_preserved(raw_media):
    raw_media["formats"] = []
    raw_media["format_id"] = "direct"

    media = parse_remote_media(
        raw_media,
        url=URL,
    )

    assert media.formats == ()


def test_original_url_preserved(raw_media):
    original_url = (
        "https://example.com/media?source=test"
    )

    media = parse_remote_media(
        raw_media,
        url=original_url,
    )

    assert media.url == original_url
    assert media.webpage_url != original_url


@pytest.mark.parametrize(
    "value",
    [
        None,
        "",
        "   ",
        "N/A",
        "n/a",
        123,
        True,
        [],
        {},
    ],
)
def test_invalid_optional_strings(raw_media, value):
    raw_media["uploader"] = value
    raw_media["description"] = value

    raw_media["formats"][0]["language"] = value
    raw_media["formats"][0]["ext"] = value

    media = parse_remote_media(
        raw_media,
        url=URL,
    )

    assert media.uploader is None
    assert media.description is None
    assert media.formats[0].language is None
    assert media.formats[0].extension is None


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("AVC1.640028", "avc1.640028"),
        (" OPUS ", "opus"),
        ("NONE", "none"),
        (" none ", "none"),
        ("unknown", None),
        ("UNKNOWN", None),
        ("null", None),
        ("N/A", None),
        ("", None),
        (None, None),
        (123, None),
    ],
)
def test_codec_normalization(
    raw_media,
    value,
    expected,
):
    raw_media["formats"][0]["vcodec"] = value
    raw_media["formats"][0]["acodec"] = value

    media = parse_remote_media(
        raw_media,
        url=URL,
    )

    assert media.formats[0].video_codec == expected
    assert media.formats[0].audio_codec == expected


@pytest.mark.parametrize(
    "value",
    [
        None,
        "",
        "N/A",
        "invalid",
        "NaN",
        "Infinity",
        "-Infinity",
        float("nan"),
        float("inf"),
        float("-inf"),
        -1,
        True,
        False,
        [],
        {},
        10 ** 400,
    ],
)
def test_invalid_float_metadata(raw_media, value):
    raw_media["duration"] = value

    format_data = raw_media["formats"][0]

    for key in ("fps", "vbr", "abr", "tbr"):
        format_data[key] = value

    media = parse_remote_media(
        raw_media,
        url=URL,
    )

    format_info = media.formats[0]

    assert media.duration is None
    assert format_info.frame_rate is None
    assert format_info.video_bit_rate is None
    assert format_info.audio_bit_rate is None
    assert format_info.total_bit_rate is None


@pytest.mark.parametrize(
    "value",
    [
        None,
        "",
        "N/A",
        "invalid",
        "NaN",
        "Infinity",
        float("nan"),
        float("inf"),
        -1,
        1.5,
        "1.5",
        True,
        False,
        [],
        {},
    ],
)
def test_invalid_integer_metadata(raw_media, value):
    format_data = raw_media["formats"][0]

    for key in (
        "width",
        "height",
        "asr",
        "audio_channels",
        "filesize",
        "filesize_approx",
    ):
        format_data[key] = value

    media = parse_remote_media(
        raw_media,
        url=URL,
    )

    format_info = media.formats[0]

    assert format_info.width is None
    assert format_info.height is None
    assert format_info.sample_rate is None
    assert format_info.audio_channels is None
    assert format_info.file_size is None
    assert format_info.approximate_file_size is None


@pytest.mark.parametrize(
    "value",
    [1920, 1920.0, "1920"],
)
def test_valid_integer_metadata(raw_media, value):
    raw_media["formats"][0]["width"] = value

    media = parse_remote_media(
        raw_media,
        url=URL,
    )

    assert media.formats[0].width == 1920
    assert type(media.formats[0].width) is int


def test_numeric_string_conversion(raw_media):
    raw_media["duration"] = "120.5"

    format_data = raw_media["formats"][0]

    format_data["fps"] = "29.97"
    format_data["vbr"] = "1500.5"
    format_data["abr"] = "128.25"
    format_data["tbr"] = "1628.75"

    media = parse_remote_media(
        raw_media,
        url=URL,
    )

    format_info = media.formats[0]

    assert media.duration == 120.5
    assert format_info.frame_rate == 29.97
    assert format_info.video_bit_rate == 1500500.0
    assert format_info.audio_bit_rate == 128250.0
    assert format_info.total_bit_rate == 1628750.0


def test_zero_numeric_values(raw_media):
    raw_media["duration"] = 0

    format_data = raw_media["formats"][0]

    for key in (
        "width",
        "height",
        "fps",
        "vbr",
        "abr",
        "tbr",
        "asr",
        "audio_channels",
        "filesize",
        "filesize_approx",
    ):
        format_data[key] = 0

    media = parse_remote_media(
        raw_media,
        url=URL,
    )

    format_info = media.formats[0]

    assert media.duration == 0

    assert format_info.width is None
    assert format_info.height is None
    assert format_info.frame_rate is None
    assert format_info.sample_rate is None
    assert format_info.audio_channels is None

    assert format_info.video_bit_rate == 0
    assert format_info.audio_bit_rate == 0
    assert format_info.total_bit_rate == 0

    assert format_info.file_size == 0
    assert format_info.approximate_file_size == 0


def test_bit_rate_conversion_overflow(raw_media):
    raw_media["formats"][0]["tbr"] = 1e308

    media = parse_remote_media(
        raw_media,
        url=URL,
    )

    assert media.formats[0].total_bit_rate is None


def test_large_integer_size_preserved(raw_media):
    size = 2 ** 53 + 1

    raw_media["formats"][0]["filesize"] = size

    media = parse_remote_media(
        raw_media,
        url=URL,
    )

    assert media.formats[0].file_size == size


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (True, True),
        (False, False),
        (None, None),
        ("true", None),
        ("false", None),
        (1, None),
        (0, None),
        ([], None),
        ({}, None),
    ],
)
def test_drm_metadata(raw_media, value, expected):
    raw_media["formats"][0]["has_drm"] = value

    media = parse_remote_media(
        raw_media,
        url=URL,
    )

    assert media.formats[0].has_drm is expected


@pytest.mark.parametrize(
    "value",
    [
        "true",
        "false",
        1,
        0,
        [],
        {},
    ],
)
def test_invalid_live_boolean(raw_media, value):
    raw_media["is_live"] = value

    media = parse_remote_media(
        raw_media,
        url=URL,
    )

    assert media.is_live is None


@pytest.mark.parametrize(
    "value",
    [
        None,
        "",
        "invalid",
        "file:///example.jpg",
        "ftp://example.com/image.jpg",
        "https://",
        "https://user:password@example.com/image.jpg",
        "https://example.com/image file.jpg",
        123,
        [],
    ],
)
def test_invalid_optional_urls(raw_media, value):
    raw_media["webpage_url"] = value
    raw_media["thumbnail"] = value

    media = parse_remote_media(
        raw_media,
        url=URL,
    )

    assert media.webpage_url is None
    assert media.thumbnail_url is None


@pytest.mark.parametrize(
    "data",
    [
        None,
        [],
        "invalid",
        123,
        True,
    ],
)
def test_invalid_response_structure(data):
    with pytest.raises(YtDlpParseError):
        parse_remote_media(
            data,
            url=URL,
        )


@pytest.mark.parametrize(
    "key",
    ["id", "title"],
)
def test_missing_required_metadata(raw_media, key):
    del raw_media[key]

    with pytest.raises(YtDlpParseError):
        parse_remote_media(
            raw_media,
            url=URL,
        )


@pytest.mark.parametrize(
    "key",
    ["id", "title"],
)
@pytest.mark.parametrize(
    "value",
    [
        None,
        "",
        "   ",
        "N/A",
        123,
        True,
        [],
        {},
    ],
)
def test_invalid_required_metadata(
    raw_media,
    key,
    value,
):
    raw_media[key] = value

    with pytest.raises(YtDlpParseError):
        parse_remote_media(
            raw_media,
            url=URL,
        )


@pytest.mark.parametrize(
    "value",
    [
        None,
        {},
        (),
        "invalid",
        123,
        True,
    ],
)
def test_invalid_format_collection(raw_media, value):
    raw_media["formats"] = value

    with pytest.raises(YtDlpParseError):
        parse_remote_media(
            raw_media,
            url=URL,
        )


@pytest.mark.parametrize(
    "value",
    [
        None,
        [],
        "invalid",
        123,
        True,
    ],
)
def test_invalid_format_structure(raw_media, value):
    raw_media["formats"] = [value]

    with pytest.raises(YtDlpParseError):
        parse_remote_media(
            raw_media,
            url=URL,
        )


def test_missing_format_id(raw_media):
    del raw_media["formats"][0]["format_id"]

    with pytest.raises(YtDlpParseError):
        parse_remote_media(
            raw_media,
            url=URL,
        )


@pytest.mark.parametrize(
    "value",
    [
        None,
        "",
        "   ",
        " 137",
        "137 ",
        "137\n",
        "13\x007",
        "13\x7f7",
        137,
        True,
        [],
        {},
    ],
)
def test_invalid_format_id(raw_media, value):
    raw_media["formats"][0]["format_id"] = value

    with pytest.raises(YtDlpParseError):
        parse_remote_media(
            raw_media,
            url=URL,
        )


@pytest.mark.parametrize(
    "format_id",
    [
        "137",
        "audio-en",
        "custom.1",
        "custom+format",
        "custom format",
        "00137",
    ],
)
def test_format_identifier_preserved(
    raw_media,
    format_id,
):
    raw_media["formats"] = [
        {"format_id": format_id}
    ]

    media = parse_remote_media(
        raw_media,
        url=URL,
    )

    assert media.formats[0].format_id == format_id


def test_duplicate_format_ids_rejected(raw_media):
    raw_media["formats"].append(
        deepcopy(raw_media["formats"][0])
    )

    with pytest.raises(
        YtDlpParseError,
        match="Duplicate remote format ID",
    ):
        parse_remote_media(
            raw_media,
            url=URL,
        )


def test_format_ids_are_case_sensitive(raw_media):
    raw_media["formats"] = [
        {"format_id": "example"},
        {"format_id": "EXAMPLE"},
    ]

    media = parse_remote_media(
        raw_media,
        url=URL,
    )

    assert len(media.formats) == 2


@pytest.mark.parametrize(
    "url",
    [
        "",
        None,
        "invalid",
        "file:///example.mp4",
        "ftp://example.com/media",
        "https://",
    ],
)
def test_invalid_original_url(raw_media, url):
    with pytest.raises(ValidationError):
        parse_remote_media(
            raw_media,
            url=url,
        )


@pytest.mark.parametrize(
    "response_type",
    [
        "playlist",
        "multi_video",
    ],
)
def test_playlist_response_rejected(
    raw_media,
    response_type,
):
    raw_media["_type"] = response_type

    with pytest.raises(
        YtDlpExtractionError,
        match="Playlist and multi-video",
    ):
        parse_remote_media(
            raw_media,
            url=URL,
        )


@pytest.mark.parametrize(
    "entries",
    [
        [],
        None,
        [{"id": "example"}],
    ],
)
def test_entries_collection_rejected(raw_media, entries):
    raw_media["entries"] = entries

    with pytest.raises(
        YtDlpExtractionError,
        match="Playlist and multi-video",
    ):
        parse_remote_media(
            raw_media,
            url=URL,
        )


@pytest.mark.parametrize(
    "response_type",
    [
        "url",
        "url_transparent",
        "unknown",
        "",
        123,
        True,
        [],
        {},
    ],
)
def test_unsupported_response_type(
    raw_media,
    response_type,
):
    raw_media["_type"] = response_type

    with pytest.raises(YtDlpParseError):
        parse_remote_media(
            raw_media,
            url=URL,
        )


@pytest.mark.parametrize(
    "response_type",
    [None, "video"],
)
def test_supported_response_type(
    raw_media,
    response_type,
):
    raw_media["_type"] = response_type

    media = parse_remote_media(
        raw_media,
        url=URL,
    )

    assert media.media_id == "media123"


def test_live_media_rejected(raw_media):
    raw_media["is_live"] = True

    with pytest.raises(
        YtDlpExtractionError,
        match="Live and upcoming media",
    ):
        parse_remote_media(
            raw_media,
            url=URL,
        )


@pytest.mark.parametrize(
    "live_status",
    [
        "is_live",
        "is_upcoming",
        "post_live",
    ],
)
def test_unsupported_live_status(
    raw_media,
    live_status,
):
    raw_media["live_status"] = live_status

    with pytest.raises(
        YtDlpExtractionError,
        match="Live and upcoming media",
    ):
        parse_remote_media(
            raw_media,
            url=URL,
        )


@pytest.mark.parametrize(
    "live_status",
    [
        "not_live",
        "was_live",
        None,
    ],
)
def test_supported_live_status(
    raw_media,
    live_status,
):
    raw_media["live_status"] = live_status

    media = parse_remote_media(
        raw_media,
        url=URL,
    )

    assert media.live_status == live_status


def test_unknown_live_status_preserved(raw_media):
    raw_media["live_status"] = "future_status"

    media = parse_remote_media(
        raw_media,
        url=URL,
    )

    assert media.live_status == "future_status"


def test_drm_formats_preserved(raw_media):
    raw_media["formats"][0]["has_drm"] = True
    raw_media["formats"][1]["has_drm"] = False

    media = parse_remote_media(
        raw_media,
        url=URL,
    )

    assert len(media.formats) == 3

    assert media.formats[0].has_drm is True
    assert media.formats[1].has_drm is False
    assert media.formats[2].has_drm is None


def test_unknown_format_preserved(raw_media):
    raw_media["formats"].append({
        "format_id": "unknown",
        "vcodec": "none",
        "acodec": "none",
    })

    media = parse_remote_media(
        raw_media,
        url=URL,
    )

    assert len(media.unknown_formats) == 1

    assert (
        media.unknown_formats[0].format_id
        == "unknown"
    )


def test_sensitive_stream_fields_not_retained(raw_media):
    format_data = raw_media["formats"][0]

    format_data["url"] = (
        "https://example.com/stream?token=example"
    )

    format_data["http_headers"] = {
        "Authorization": "example",
    }

    format_data["cookies"] = "example"

    media = parse_remote_media(
        raw_media,
        url=URL,
    )

    format_info = media.formats[0]

    assert not hasattr(format_info, "url")
    assert not hasattr(format_info, "http_headers")
    assert not hasattr(format_info, "cookies")