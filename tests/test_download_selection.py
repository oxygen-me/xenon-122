"""Tests for remote format selection and download planning."""

from dataclasses import FrozenInstanceError, replace

import pytest

from xenon.core.conversion_compatibility import (
    get_container_compatibility,
)
from xenon.core.download import (
    DownloadMode,
    DownloadRequest,
)
from xenon.core.download_selection import (
    DownloadPlan,
    DownloadSelection,
    resolve_download_selection,
    is_format_compatible,
    normalize_remote_codec,
    resolve_download_plan,
    validate_download_capabilities,
)
from xenon.core.errors import ValidationError
from xenon.core.ffmpeg_capabilities import (
    CodecType,
    FFmpegCapabilities,
    FormatCapability,
)
from xenon.core.remote_media import (
    RemoteFormat,
    RemoteMediaInfo,
)
from xenon.core.download_validation import (
    is_selectable_format_id,
)


URL = "https://example.com/media"


@pytest.fixture
def request_info(tmp_path):
    return DownloadRequest(
        url=URL,
        output_path=tmp_path / "example.mp4",
    )


@pytest.fixture
def combined():
    return RemoteFormat(
        format_id="22",
        extension="mp4",
        video_codec="avc1.64001f",
        audio_codec="mp4a.40.2",
        width=1280,
        height=720,
        file_size=1000000,
    )


@pytest.fixture
def video():
    return RemoteFormat(
        format_id="137",
        extension="mp4",
        video_codec="avc1.640028",
        audio_codec="none",
        width=1920,
        height=1080,
        file_size=2000000,
    )


@pytest.fixture
def audio():
    return RemoteFormat(
        format_id="140",
        extension="m4a",
        video_codec="none",
        audio_codec="mp4a.40.2",
        file_size=250000,
    )


@pytest.fixture
def webm_video():
    return RemoteFormat(
        format_id="248",
        extension="webm",
        video_codec="vp09.00.51.08",
        audio_codec="none",
        width=1920,
        height=1080,
    )


@pytest.fixture
def webm_audio():
    return RemoteFormat(
        format_id="251",
        extension="webm",
        video_codec="none",
        audio_codec="opus",
    )


@pytest.fixture
def media(
    combined,
    video,
    audio,
    webm_video,
    webm_audio,
):
    return RemoteMediaInfo(
        url=URL,
        media_id="example",
        title="Example media",
        formats=(
            combined,
            audio,
            webm_audio,
            video,
            webm_video,
        ),
    )


@pytest.fixture
def capabilities():
    return FFmpegCapabilities(
        muxers=(
            FormatCapability(
                names=("mp4",),
                description="MP4",
            ),
            FormatCapability(
                names=("matroska",),
                description="Matroska",
            ),
            FormatCapability(
                names=("webm",),
                description="WebM",
            ),
        ),
    )


@pytest.mark.parametrize(
    ("codec", "expected"),
    [
        ("avc1.640028", "h264"),
        ("avc3.640028", "h264"),
        ("hvc1.1.6.L120", "hevc"),
        ("hev1.1.6.L120", "hevc"),
        ("av01.0.08M.08", "av1"),
        ("vp08.00.10.08", "vp8"),
        ("vp09.00.51.08", "vp9"),
        ("mp4v.20.9", "mpeg4"),
        ("h264", "h264"),
        ("hevc", "hevc"),
        ("vp9", "vp9"),
        ("AVC1.640028", "h264"),
        (" h264 ", "h264"),
        ("custom", "custom"),
    ],
)
def test_normalize_video_codec(codec, expected):
    assert normalize_remote_codec(
        codec,
        CodecType.VIDEO,
    ) == expected


@pytest.mark.parametrize(
    ("codec", "expected"),
    [
        ("mp4a.40.2", "aac"),
        ("mp4a.40.5", "aac"),
        ("mp4a.40.29", "aac"),
        ("mp4a.69", "mp3"),
        ("mp4a.6B", "mp3"),
        ("ac-3", "ac3"),
        ("ec-3", "eac3"),
        ("aac", "aac"),
        ("opus", "opus"),
        ("vorbis", "vorbis"),
        ("flac", "flac"),
        ("ALAC", "alac"),
        ("mp4a", "mp4a"),
        ("custom", "custom"),
    ],
)
def test_normalize_audio_codec(codec, expected):
    assert normalize_remote_codec(
        codec,
        CodecType.AUDIO,
    ) == expected


@pytest.mark.parametrize(
    "codec",
    [
        None,
        "",
        " ",
        "none",
        "NONE",
        "unknown",
        "null",
        "N/A",
        123,
    ],
)
@pytest.mark.parametrize(
    "codec_type",
    [
        CodecType.VIDEO,
        CodecType.AUDIO,
    ],
)
def test_normalize_missing_codec(codec, codec_type):
    assert normalize_remote_codec(
        codec,
        codec_type,
    ) is None


def test_normalize_rejects_subtitle_category():
    with pytest.raises(ValueError):
        normalize_remote_codec(
            "subrip",
            CodecType.SUBTITLE,
        )


@pytest.mark.parametrize(
    "format_id",
    [
        "137",
        "00137",
        "audio-en",
        "custom.1",
        "custom_1",
        "best",
        "worst",
        "all",
    ],
)
def test_selectable_format_id(format_id):
    assert is_selectable_format_id(format_id)


@pytest.mark.parametrize(
    "format_id",
    [
        None,
        "",
        123,
        True,
        "-137",
        "137+140",
        "137/140",
        "137,140",
        "137[height=720]",
        "custom format",
        "137\n",
        "137\x00",
        "custom=1",
        '"137"',
    ],
)
def test_unselectable_format_id(format_id):
    assert not is_selectable_format_id(format_id)


@pytest.mark.parametrize(
    ("extension", "expected"),
    [
        (".mp4", True),
        (".mkv", True),
        (".webm", False),
        (".mp3", False),
        (".m4a", False),
    ],
)
def test_combined_format_compatibility(
    combined,
    extension,
    expected,
):
    container = get_container_compatibility(
        extension
    )

    assert is_format_compatible(
        combined,
        container,
    ) is expected


@pytest.mark.parametrize(
    ("extension", "expected"),
    [
        (".mp4", True),
        (".mkv", True),
        (".webm", False),
        (".m4a", False),
    ],
)
def test_video_format_compatibility(
    video,
    extension,
    expected,
):
    container = get_container_compatibility(
        extension
    )

    assert is_format_compatible(
        video,
        container,
    ) is expected


@pytest.mark.parametrize(
    ("extension", "expected"),
    [
        (".mp4", True),
        (".mkv", True),
        (".m4a", True),
        (".aac", True),
        (".mp3", False),
        (".webm", False),
    ],
)
def test_audio_format_compatibility(
    audio,
    extension,
    expected,
):
    container = get_container_compatibility(
        extension
    )

    assert is_format_compatible(
        audio,
        container,
    ) is expected


@pytest.mark.parametrize(
    "extension",
    [".webm", ".mkv"],
)
def test_webm_video_compatibility(
    webm_video,
    extension,
):
    assert is_format_compatible(
        webm_video,
        get_container_compatibility(extension),
    )


@pytest.mark.parametrize(
    "extension",
    [".webm", ".mkv", ".opus", ".ogg"],
)
def test_opus_audio_compatibility(
    webm_audio,
    extension,
):
    assert is_format_compatible(
        webm_audio,
        get_container_compatibility(extension),
    )


@pytest.mark.parametrize(
    ("video_codec", "audio_codec"),
    [
        (None, None),
        ("none", "none"),
        ("h264", None),
        (None, "aac"),
        ("custom", "aac"),
        ("h264", "custom"),
    ],
)
def test_unknown_or_incompatible_codecs(
    video_codec,
    audio_codec,
):
    format_info = RemoteFormat(
        format_id="example",
        video_codec=video_codec,
        audio_codec=audio_codec,
    )

    assert not is_format_compatible(
        format_info,
        get_container_compatibility(".mp4"),
    )


def test_unsafe_format_identifier_incompatible(combined):
    format_info = replace(
        combined,
        format_id="22+140",
    )

    assert not is_format_compatible(
        format_info,
        get_container_compatibility(".mp4"),
    )


@pytest.mark.parametrize(
    "has_drm",
    [True, False, None],
)
def test_drm_status_is_informational(
    combined,
    has_drm,
):
    format_info = replace(
        combined,
        has_drm=has_drm,
    )

    assert is_format_compatible(
        format_info,
        get_container_compatibility(".mp4"),
    )


def test_automatic_video_audio_selection(
    request_info,
    media,
):
    plan = resolve_download_plan(
        request_info,
        media,
    )

    assert isinstance(plan, DownloadPlan)
    assert plan.request == request_info
    assert plan.format_ids == ("137", "140")
    assert plan.container.extension == ".mp4"


def test_automatic_combined_fallback(
    request_info,
    media,
    combined,
):
    media = replace(
        media,
        formats=(combined,),
    )

    plan = resolve_download_plan(
        request_info,
        media,
    )

    assert plan.formats == (combined,)


def test_automatic_video_only_selection(
    request_info,
    media,
):
    request_info = replace(
        request_info,
        mode=DownloadMode.VIDEO_ONLY,
    )

    plan = resolve_download_plan(
        request_info,
        media,
    )

    assert plan.format_ids == ("137",)


def test_automatic_audio_only_selection(
    request_info,
    media,
):
    request_info = replace(
        request_info,
        mode=DownloadMode.AUDIO_ONLY,
        output_path=(
            request_info.output_path.with_suffix(".m4a")
        ),
    )

    plan = resolve_download_plan(
        request_info,
        media,
    )

    assert plan.format_ids == ("140",)


def test_automatic_webm_selection(
    request_info,
    media,
):
    request_info = replace(
        request_info,
        output_path=(
            request_info.output_path.with_suffix(".webm")
        ),
    )

    plan = resolve_download_plan(
        request_info,
        media,
    )

    assert plan.format_ids == ("248", "251")


def test_automatic_matroska_selection(
    request_info,
    media,
):
    request_info = replace(
        request_info,
        output_path=(
            request_info.output_path.with_suffix(".mkv")
        ),
    )

    plan = resolve_download_plan(
        request_info,
        media,
    )

    assert plan.format_ids == ("248", "251")


def test_automatic_selection_preserves_preference_order(
    request_info,
    media,
    video,
):
    preferred = replace(
        video,
        format_id="preferred",
        height=720,
    )

    media = replace(
        media,
        formats=media.formats + (preferred,),
    )

    plan = resolve_download_plan(
        request_info,
        media,
    )

    assert plan.format_ids == (
        "preferred",
        "140",
    )


def test_automatic_selection_skips_unsafe_ids(
    request_info,
    media,
    video,
):
    unsafe = replace(
        video,
        format_id="unsafe+format",
    )

    media = replace(
        media,
        formats=media.formats + (unsafe,),
    )

    plan = resolve_download_plan(
        request_info,
        media,
    )

    assert plan.format_ids == ("137", "140")


def test_automatic_selection_skips_unknown_formats(
    request_info,
    media,
):
    unknown = RemoteFormat(
        format_id="unknown",
        video_codec="h264",
    )

    media = replace(
        media,
        formats=media.formats + (unknown,),
    )

    plan = resolve_download_plan(
        request_info,
        media,
    )

    assert plan.format_ids == ("137", "140")


@pytest.mark.parametrize(
    "mode",
    list(DownloadMode),
)
def test_empty_formats_rejected(
    request_info,
    media,
    mode,
):
    request_info = replace(
        request_info,
        mode=mode,
    )

    media = replace(
        media,
        formats=(),
    )

    with pytest.raises(
        ValidationError,
        match="No compatible formats",
    ):
        resolve_download_plan(
            request_info,
            media,
        )


@pytest.mark.parametrize(
    "mode",
    [
        DownloadMode.VIDEO_ONLY,
        DownloadMode.AUDIO_ONLY,
    ],
)
def test_combined_format_not_used_for_single_stream(
    request_info,
    media,
    combined,
    mode,
):
    request_info = replace(
        request_info,
        mode=mode,
    )

    media = replace(
        media,
        formats=(combined,),
    )

    with pytest.raises(ValidationError):
        resolve_download_plan(
            request_info,
            media,
        )


def test_explicit_combined_selection(
    request_info,
    media,
):
    request_info = replace(
        request_info,
        format_ids=("22",),
    )

    plan = resolve_download_plan(
        request_info,
        media,
    )

    assert plan.format_ids == ("22",)


@pytest.mark.parametrize(
    "format_ids",
    [
        ("137", "140"),
        ("140", "137"),
    ],
)
def test_explicit_pair_selection(
    request_info,
    media,
    format_ids,
):
    request_info = replace(
        request_info,
        format_ids=format_ids,
    )

    plan = resolve_download_plan(
        request_info,
        media,
    )

    assert plan.format_ids == ("137", "140")


@pytest.mark.parametrize(
    ("mode", "format_id"),
    [
        (DownloadMode.VIDEO_ONLY, "137"),
        (DownloadMode.AUDIO_ONLY, "140"),
    ],
)
def test_explicit_single_stream_selection(
    request_info,
    media,
    mode,
    format_id,
):
    request_info = replace(
        request_info,
        mode=mode,
        format_ids=(format_id,),
    )

    plan = resolve_download_plan(
        request_info,
        media,
    )

    assert plan.format_ids == (format_id,)


@pytest.mark.parametrize(
    ("mode", "format_ids"),
    [
        (DownloadMode.VIDEO_AUDIO, ("137",)),
        (DownloadMode.VIDEO_AUDIO, ("140",)),
        (DownloadMode.VIDEO_AUDIO, ("22", "137")),
        (DownloadMode.VIDEO_AUDIO, ("22", "140")),
        (DownloadMode.VIDEO_ONLY, ("22",)),
        (DownloadMode.VIDEO_ONLY, ("140",)),
        (DownloadMode.AUDIO_ONLY, ("22",)),
        (DownloadMode.AUDIO_ONLY, ("137",)),
    ],
)
def test_invalid_explicit_composition(
    request_info,
    media,
    mode,
    format_ids,
):
    request_info = replace(
        request_info,
        mode=mode,
        format_ids=format_ids,
    )

    with pytest.raises(
        ValidationError,
        match="requested download mode",
    ):
        resolve_download_plan(
            request_info,
            media,
        )


@pytest.mark.parametrize(
    "format_ids",
    [
        ("248", "140"),
        ("137", "251"),
        ("248", "251"),
    ],
)
def test_incompatible_explicit_selection(
    request_info,
    media,
    format_ids,
):
    request_info = replace(
        request_info,
        format_ids=format_ids,
    )

    with pytest.raises(
        ValidationError,
        match="incompatible",
    ):
        resolve_download_plan(
            request_info,
            media,
        )


def test_missing_explicit_format(
    request_info,
    media,
):
    request_info = replace(
        request_info,
        format_ids=("missing",),
    )

    with pytest.raises(
        ValidationError,
        match="unavailable",
    ):
        resolve_download_plan(
            request_info,
            media,
        )


def test_explicit_format_matching_is_case_sensitive(
    request_info,
    media,
    combined,
):
    media = replace(
        media,
        formats=(
            replace(
                combined,
                format_id="Example",
            ),
        ),
    )

    request_info = replace(
        request_info,
        format_ids=("example",),
    )

    with pytest.raises(
        ValidationError,
        match="unavailable",
    ):
        resolve_download_plan(
            request_info,
            media,
        )


def test_mismatched_media_url(
    request_info,
    media,
):
    media = replace(
        media,
        url="https://example.com/other",
    )

    with pytest.raises(
        ValidationError,
        match="does not match",
    ):
        resolve_download_plan(
            request_info,
            media,
        )


def test_duplicate_extracted_format_ids(
    request_info,
    media,
    combined,
):
    media = replace(
        media,
        formats=media.formats + (combined,),
    )

    with pytest.raises(
        ValidationError,
        match="duplicate format IDs",
    ):
        resolve_download_plan(
            request_info,
            media,
        )


@pytest.mark.parametrize(
    ("is_live", "live_status"),
    [
        (True, None),
        (False, "is_live"),
        (False, "is_upcoming"),
        (False, "post_live"),
    ],
)
def test_unsupported_live_media(
    request_info,
    media,
    is_live,
    live_status,
):
    media = replace(
        media,
        is_live=is_live,
        live_status=live_status,
    )

    with pytest.raises(
        ValidationError,
        match="Live and upcoming",
    ):
        resolve_download_plan(
            request_info,
            media,
        )


@pytest.mark.parametrize(
    "live_status",
    [
        None,
        "not_live",
        "was_live",
        "future_status",
    ],
)
def test_supported_live_metadata(
    request_info,
    media,
    live_status,
):
    media = replace(
        media,
        is_live=False,
        live_status=live_status,
    )

    plan = resolve_download_plan(
        request_info,
        media,
    )

    assert plan.format_ids == ("137", "140")


@pytest.mark.parametrize(
    "extension",
    [
        ".invalid",
        ".exe",
        ".txt",
    ],
)
def test_unsupported_output_extension(
    request_info,
    media,
    extension,
):
    request_info = replace(
        request_info,
        output_path=(
            request_info.output_path.with_suffix(extension)
        ),
    )

    with pytest.raises(
        ValidationError,
        match="Unsupported download output format",
    ):
        resolve_download_plan(
            request_info,
            media,
        )


@pytest.mark.parametrize(
    "mode",
    [
        DownloadMode.VIDEO_AUDIO,
        DownloadMode.VIDEO_ONLY,
    ],
)
def test_audio_container_rejects_video(
    request_info,
    media,
    mode,
):
    request_info = replace(
        request_info,
        mode=mode,
        output_path=(
            request_info.output_path.with_suffix(".m4a")
        ),
    )

    with pytest.raises(
        ValidationError,
        match="does not support video",
    ):
        resolve_download_plan(
            request_info,
            media,
        )


def test_output_extension_case_insensitive(
    request_info,
    media,
):
    request_info = replace(
        request_info,
        output_path=(
            request_info.output_path.with_suffix(".MP4")
        ),
    )

    plan = resolve_download_plan(
        request_info,
        media,
    )

    assert plan.container.extension == ".mp4"


@pytest.mark.parametrize(
    "format_ids",
    [
        ("137", "137"),
        ("137+140",),
        ("137", "140", "22"),
    ],
)
def test_structural_validation_applied(
    request_info,
    media,
    format_ids,
):
    request_info = replace(
        request_info,
        format_ids=format_ids,
    )

    with pytest.raises(ValidationError):
        resolve_download_plan(
            request_info,
            media,
        )


def test_download_plan_is_frozen(
    request_info,
    media,
):
    plan = resolve_download_plan(
        request_info,
        media,
    )

    with pytest.raises(FrozenInstanceError):
        setattr(plan, "formats", ())


def test_combined_native_download(
    request_info,
    media,
):
    request_info = replace(
        request_info,
        format_ids=("22",),
    )

    plan = resolve_download_plan(
        request_info,
        media,
    )

    assert not plan.requires_merge
    assert not plan.requires_remux
    assert not plan.requires_ffmpeg


def test_separate_stream_download(
    request_info,
    media,
):
    plan = resolve_download_plan(
        request_info,
        media,
    )

    assert plan.requires_merge
    assert not plan.requires_remux
    assert plan.requires_ffmpeg


def test_single_format_remux(
    request_info,
    media,
):
    request_info = replace(
        request_info,
        format_ids=("22",),
        output_path=(
            request_info.output_path.with_suffix(".mkv")
        ),
    )

    plan = resolve_download_plan(
        request_info,
        media,
    )

    assert not plan.requires_merge
    assert plan.requires_remux
    assert plan.requires_ffmpeg


def test_unknown_source_extension_requires_remux(
    request_info,
    media,
    combined,
):
    media = replace(
        media,
        formats=(
            replace(
                combined,
                extension=None,
            ),
        ),
    )

    plan = resolve_download_plan(
        request_info,
        media,
    )

    assert plan.requires_remux
    assert plan.requires_ffmpeg


@pytest.mark.parametrize(
    "extension",
    ["mp4", "MP4", ".mp4"],
)
def test_native_extension_normalization(
    request_info,
    media,
    combined,
    extension,
):
    media = replace(
        media,
        formats=(
            replace(
                combined,
                extension=extension,
            ),
        ),
    )

    plan = resolve_download_plan(
        request_info,
        media,
    )

    assert not plan.requires_remux


def test_combined_exact_size(
    request_info,
    media,
):
    request_info = replace(
        request_info,
        format_ids=("22",),
    )

    plan = resolve_download_plan(
        request_info,
        media,
    )

    assert plan.estimated_size == 1000000
    assert not plan.is_size_estimated


def test_merged_size_estimate(
    request_info,
    media,
):
    plan = resolve_download_plan(
        request_info,
        media,
    )

    assert plan.estimated_size == 2250000
    assert plan.is_size_estimated


def test_approximate_source_size(
    request_info,
    media,
    combined,
):
    media = replace(
        media,
        formats=(
            replace(
                combined,
                file_size=None,
                approximate_file_size=1500000,
            ),
        ),
    )

    plan = resolve_download_plan(
        request_info,
        media,
    )

    assert plan.estimated_size == 1500000
    assert plan.is_size_estimated


def test_unknown_source_size(
    request_info,
    media,
    combined,
):
    media = replace(
        media,
        formats=(
            replace(
                combined,
                file_size=None,
                approximate_file_size=None,
            ),
        ),
    )

    plan = resolve_download_plan(
        request_info,
        media,
    )

    assert plan.estimated_size is None
    assert not plan.is_size_estimated


def test_partially_unknown_merged_size(
    request_info,
    media,
    video,
    audio,
):
    media = replace(
        media,
        formats=(
            video,
            replace(
                audio,
                file_size=None,
            ),
        ),
    )

    plan = resolve_download_plan(
        request_info,
        media,
    )

    assert plan.estimated_size is None
    assert not plan.is_size_estimated


def test_remux_size_is_estimated(
    request_info,
    media,
):
    request_info = replace(
        request_info,
        format_ids=("22",),
        output_path=(
            request_info.output_path.with_suffix(".mkv")
        ),
    )

    plan = resolve_download_plan(
        request_info,
        media,
    )

    assert plan.estimated_size == 1000000
    assert plan.is_size_estimated


def test_native_download_does_not_require_capabilities(
    request_info,
    media,
):
    request_info = replace(
        request_info,
        format_ids=("22",),
    )

    plan = resolve_download_plan(
        request_info,
        media,
    )

    validate_download_capabilities(
        plan,
        None,
    )


def test_merge_requires_ffmpeg(
    request_info,
    media,
):
    plan = resolve_download_plan(
        request_info,
        media,
    )

    with pytest.raises(
        ValidationError,
        match="FFmpeg is required",
    ):
        validate_download_capabilities(
            plan,
            None,
        )


def test_remux_requires_ffmpeg(
    request_info,
    media,
):
    request_info = replace(
        request_info,
        format_ids=("22",),
        output_path=(
            request_info.output_path.with_suffix(".mkv")
        ),
    )

    plan = resolve_download_plan(
        request_info,
        media,
    )

    with pytest.raises(
        ValidationError,
        match="FFmpeg is required",
    ):
        validate_download_capabilities(
            plan,
            None,
        )


def test_merge_with_supported_muxer(
    request_info,
    media,
    capabilities,
):
    plan = resolve_download_plan(
        request_info,
        media,
    )

    validate_download_capabilities(
        plan,
        capabilities,
    )


def test_merge_with_missing_muxer(
    request_info,
    media,
):
    plan = resolve_download_plan(
        request_info,
        media,
    )

    with pytest.raises(
        ValidationError,
        match="does not support",
    ):
        validate_download_capabilities(
            plan,
            FFmpegCapabilities(),
        )


def test_muxer_alias_supported(
    request_info,
    media,
):
    plan = resolve_download_plan(
        request_info,
        media,
    )

    capabilities = FFmpegCapabilities(
        muxers=(
            FormatCapability(
                names=("mov", "mp4"),
                description="Example muxer",
            ),
        ),
    )

    validate_download_capabilities(
        plan,
        capabilities,
    )


def test_native_download_ignores_missing_muxer(
    request_info,
    media,
):
    request_info = replace(
        request_info,
        format_ids=("22",),
    )

    plan = resolve_download_plan(
        request_info,
        media,
    )

    validate_download_capabilities(
        plan,
        FFmpegCapabilities(),
    )


"""Tests for yt-dlp format selector construction."""

import pytest

from xenon.core.errors import ValidationError
from xenon.engines.ytdlp_format_selector import (
    build_format_selector,
)


@pytest.mark.parametrize(
    "format_id",
    [
        "22",
        "137",
        "00137",
        "audio-en",
        "custom.1",
        "custom_1",
        "best",
        "worst",
        "all",
        "mp4",
    ],
)
def test_single_format_selector(format_id):
    assert build_format_selector(
        (format_id,)
    ) == f"best*[format_id={format_id}]"


def test_pair_selector():
    assert build_format_selector(
        ("137", "140")
    ) == (
        "best*[format_id=137]"
        "+best*[format_id=140]"
    )


def test_pair_order_preserved():
    assert build_format_selector(
        ("140", "137")
    ) == (
        "best*[format_id=140]"
        "+best*[format_id=137]"
    )


@pytest.mark.parametrize(
    "format_ids",
    [
        None,
        "",
        "137",
        [],
        ["137"],
        {},
        137,
    ],
)
def test_invalid_format_collection(format_ids):
    with pytest.raises(ValidationError):
        build_format_selector(format_ids)


@pytest.mark.parametrize(
    "format_ids",
    [
        (),
        ("137", "140", "22"),
    ],
)
def test_invalid_format_count(format_ids):
    with pytest.raises(ValidationError):
        build_format_selector(format_ids)


@pytest.mark.parametrize(
    "format_id",
    [
        None,
        "",
        137,
        True,
        "-137",
        "137+140",
        "137/140",
        "137,140",
        "137[height=720]",
        "137]",
        "[137",
        "137=140",
        "137!=140",
        "137*",
        "137?",
        "137\n",
        "137\x00",
        "custom format",
        '"137"',
        "'137'",
    ],
)
def test_invalid_format_identifier(format_id):
    with pytest.raises(ValidationError):
        build_format_selector(
            (format_id,)
        )


def test_duplicate_format_ids():
    with pytest.raises(
        ValidationError,
        match="Duplicate",
    ):
        build_format_selector(
            ("137", "137")
        )


def test_case_sensitive_identifiers():
    assert build_format_selector(
        ("example", "EXAMPLE")
    ) == (
        "best*[format_id=example]"
        "+best*[format_id=EXAMPLE]"
    )

@pytest.mark.parametrize("extension, mode, ids", [
    (".mp4", DownloadMode.VIDEO_AUDIO, ()),
    (".webm", DownloadMode.VIDEO_AUDIO, ()),
    (".mp4", DownloadMode.VIDEO_AUDIO, ("22",)),
    (".mp4", DownloadMode.VIDEO_AUDIO, ("140", "137")),
    (".mp4", DownloadMode.VIDEO_ONLY, ()),
    (".m4a", DownloadMode.AUDIO_ONLY, ()),
    (".mkv", DownloadMode.VIDEO_AUDIO, ()),
])
def test_selection_matches_execution_plan(request_info, media, extension, mode, ids):
    selection = resolve_download_selection(
        URL, media, extension=extension, mode=mode, format_ids=ids,
    )
    request = replace(request_info, mode=mode, format_ids=ids,
                      output_path=request_info.output_path.with_suffix(extension))
    plan = resolve_download_plan(request, media)
    assert isinstance(selection, DownloadSelection)
    for name in ("formats", "container", "format_ids", "requires_merge",
                 "requires_remux", "requires_ffmpeg", "estimated_size", "is_size_estimated"):
        assert getattr(selection, name) == getattr(plan, name)
    assert plan.request is request


@pytest.mark.parametrize("kwargs", [
    {"mode": "invalid"},
    {"format_ids": ["22"]},
    {"format_ids": ("22", "22")},
    {"format_ids": ("22+140",)},
    {"format_ids": ("missing",)},
    {"format_ids": ("248",)},
    {"extension": ".unsupported"},
    {"extension": None},
    {"mode": DownloadMode.AUDIO_ONLY, "format_ids": ("22",)},
])
def test_selection_rejects_invalid_configuration(media, kwargs):
    options = {"extension": ".mp4", **kwargs}
    with pytest.raises(ValidationError):
        resolve_download_selection(URL, media, **options)


@pytest.mark.parametrize("url", ["invalid", "https://example.com/other"])
def test_selection_rejects_invalid_or_mismatched_url(media, url):
    with pytest.raises(ValidationError):
        resolve_download_selection(url, media, extension=".mp4")


def test_selection_rejects_live_media(media):
    with pytest.raises(ValidationError):
        resolve_download_selection(URL, replace(media, is_live=True), extension=".mp4")


def test_selection_rejects_duplicate_inventory(media):
    with pytest.raises(ValidationError):
        resolve_download_selection(URL, replace(media, formats=media.formats * 2), extension=".mp4")


def test_selection_is_frozen(request_info, media):
    selection = resolve_download_selection(
        request_info.url,
        media,
        extension=".mp4",
    )

    with pytest.raises(FrozenInstanceError):
        setattr(selection, "formats", ())


def test_plan_positional_constructor_preserved(request_info, media):
    selection = resolve_download_selection(URL, media, extension=".mp4")
    plan = DownloadPlan(request_info, selection.formats, selection.container)
    assert plan.request is request_info
    assert plan.formats == selection.formats
    assert plan.container == selection.container
