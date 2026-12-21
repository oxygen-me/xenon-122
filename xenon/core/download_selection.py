"""Remote format selection and download compatibility."""

from dataclasses import dataclass

from xenon.core.conversion_compatibility import (
    ContainerCompatibility,
    get_container_compatibility,
    supports_codec,
)
from xenon.core.download import (
    DownloadMode,
    DownloadRequest,
)
from xenon.core.download_validation import (
    is_selectable_format_id,
    validate_download_request,
    validate_download_selection,
)
from xenon.core.errors import ValidationError
from xenon.core.ffmpeg_capabilities import (
    CodecType,
    FFmpegCapabilities,
)
from xenon.core.remote_media import (
    RemoteFormat,
    RemoteFormatType,
    RemoteMediaInfo,
)


_VIDEO_CODEC_ALIASES = {
    "avc1": "h264",
    "avc3": "h264",
    "hev1": "hevc",
    "hvc1": "hevc",
    "av01": "av1",
    "vp08": "vp8",
    "vp09": "vp9",
    "mp4v": "mpeg4",
}


_AUDIO_CODEC_ALIASES = {
    "ac-3": "ac3",
    "ec-3": "eac3",
    "mp4a.40": "aac",
    "mp4a.69": "mp3",
    "mp4a.6b": "mp3",
}


class _SelectionProperties:
    """Shared derived properties for selections and plans."""
    formats: tuple[RemoteFormat, ...]
    container: ContainerCompatibility

    @property
    def format_ids(self) -> tuple[str, ...]:
        return tuple(
            item.format_id
            for item in self.formats
        )

    @property
    def requires_merge(self) -> bool:
        return len(self.formats) > 1

    @property
    def requires_remux(self) -> bool:
        if self.requires_merge:
            return False

        source_extension = self.formats[0].extension

        if source_extension is None:
            return True

        return (
            source_extension.lower().lstrip(".")
            != self.container.extension.lstrip(".")
        )

    @property
    def requires_ffmpeg(self) -> bool:
        return (
            self.requires_merge
            or self.requires_remux
        )

    @property
    def estimated_size(self) -> int | None:
        sizes = tuple(
            item.estimated_size
            for item in self.formats
        )

        if any(size is None for size in sizes):
            return None

        return sum(
            size
            for size in sizes
            if size is not None
        )

    @property
    def is_size_estimated(self) -> bool:
        if self.estimated_size is None:
            return False

        return (
            self.requires_ffmpeg
            or any(
                item.is_size_estimated
                for item in self.formats
            )
        )


@dataclass(frozen=True)
class DownloadSelection(_SelectionProperties):
    """Resolved formats independent of an output destination."""

    formats: tuple[RemoteFormat, ...]
    container: ContainerCompatibility


@dataclass(frozen=True)
class DownloadPlan(_SelectionProperties):
    """Resolved format selection and output requirements."""

    request: DownloadRequest
    formats: tuple[RemoteFormat, ...]
    container: ContainerCompatibility


def normalize_remote_codec(
    codec: str | None,
    codec_type: CodecType,
) -> str | None:
    """Normalize a remote codec identifier for compatibility."""

    if codec_type not in (
        CodecType.VIDEO,
        CodecType.AUDIO,
    ):
        raise ValueError(
            "Unsupported remote codec category."
        )

    if not isinstance(codec, str):
        return None

    normalized = codec.strip().lower()

    if normalized in {
        "",
        "none",
        "unknown",
        "null",
        "n/a",
    }:
        return None

    aliases = (
        _VIDEO_CODEC_ALIASES
        if codec_type == CodecType.VIDEO
        else _AUDIO_CODEC_ALIASES
    )

    for identifier, canonical in aliases.items():
        if (
            normalized == identifier
            or normalized.startswith(
                identifier + "."
            )
        ):
            return canonical

    return normalized


def is_format_compatible(
    format_info: RemoteFormat,
    container: ContainerCompatibility,
) -> bool:
    """Check whether a format can be copied into a container."""

    if not is_selectable_format_id(
        format_info.format_id
    ):
        return False

    if (
        format_info.format_type
        == RemoteFormatType.UNKNOWN
    ):
        return False

    if format_info.has_video:
        codec = normalize_remote_codec(
            format_info.video_codec,
            CodecType.VIDEO,
        )

        if not supports_codec(
            container,
            CodecType.VIDEO,
            codec,
        ):
            return False

    if format_info.has_audio:
        codec = normalize_remote_codec(
            format_info.audio_codec,
            CodecType.AUDIO,
        )

        if not supports_codec(
            container,
            CodecType.AUDIO,
            codec,
        ):
            return False

    return True


def _validate_media(
    url: str,
    media: RemoteMediaInfo,
) -> None:
    if url != media.url:
        raise ValidationError(
            "Remote media information does not "
            "match the requested URL."
        )

    if (
        media.is_live is True
        or media.live_status in {
            "is_live",
            "is_upcoming",
            "post_live",
        }
    ):
        raise ValidationError(
            "Live and upcoming media "
            "are not supported."
        )

    format_ids = tuple(
        item.format_id
        for item in media.formats
    )

    if len(set(format_ids)) != len(format_ids):
        raise ValidationError(
            "Remote media contains duplicate format IDs."
        )


def _resolve_container(
    extension: str,
    mode: DownloadMode,
) -> ContainerCompatibility:
    container = get_container_compatibility(
        extension
    )

    if container is None:
        raise ValidationError(
            "Unsupported download output format."
        )

    if mode in (
        DownloadMode.VIDEO_AUDIO,
        DownloadMode.VIDEO_ONLY,
    ):
        if not container.video.codecs:
            raise ValidationError(
                "The output format does not "
                "support video streams."
            )

    if mode in (
        DownloadMode.VIDEO_AUDIO,
        DownloadMode.AUDIO_ONLY,
    ):
        if not container.audio.codecs:
            raise ValidationError(
                "The output format does not "
                "support audio streams."
            )

    return container


def _validate_composition(
    formats: tuple[RemoteFormat, ...],
    mode: DownloadMode,
) -> tuple[RemoteFormat, ...]:
    types = tuple(
        item.format_type
        for item in formats
    )

    if mode == DownloadMode.VIDEO_ONLY:
        if types == (
            RemoteFormatType.VIDEO_ONLY,
        ):
            return formats

    elif mode == DownloadMode.AUDIO_ONLY:
        if types == (
            RemoteFormatType.AUDIO_ONLY,
        ):
            return formats

    elif mode == DownloadMode.VIDEO_AUDIO:
        if types == (
            RemoteFormatType.VIDEO_AUDIO,
        ):
            return formats

        if (
            len(formats) == 2
            and set(types) == {
                RemoteFormatType.VIDEO_ONLY,
                RemoteFormatType.AUDIO_ONLY,
            }
        ):
            return tuple(
                sorted(
                    formats,
                    key=lambda item: (
                        item.format_type
                        != RemoteFormatType.VIDEO_ONLY
                    ),
                )
            )

    raise ValidationError(
        "Selected formats do not match "
        "the requested download mode."
    )


def _select_explicit_formats(
    format_ids: tuple[str, ...],
    mode: DownloadMode,
    media: RemoteMediaInfo,
    container: ContainerCompatibility,
) -> tuple[RemoteFormat, ...]:
    selected: list[RemoteFormat] = []

    for format_id in format_ids:
        format_info = media.find_format(
            format_id
        )

        if format_info is None:
            raise ValidationError(
                f"Selected format '{format_id}' "
                "is unavailable."
            )

        if not is_format_compatible(
            format_info,
            container,
        ):
            raise ValidationError(
                f"Selected format '{format_id}' "
                "is incompatible with the output format."
            )

        selected.append(format_info)

    return _validate_composition(
        tuple(selected),
        mode,
    )


def _select_automatic_formats(
    mode: DownloadMode,
    media: RemoteMediaInfo,
    container: ContainerCompatibility,
) -> tuple[RemoteFormat, ...]:
    compatible = tuple(
        item
        for item in reversed(media.formats)
        if is_format_compatible(
            item,
            container,
        )
    )

    def find(
        format_type: RemoteFormatType,
    ) -> RemoteFormat | None:
        return next(
            (
                item
                for item in compatible
                if item.format_type == format_type
            ),
            None,
        )

    video = find(RemoteFormatType.VIDEO_ONLY)
    audio = find(RemoteFormatType.AUDIO_ONLY)

    if mode == DownloadMode.VIDEO_ONLY:
        if video is not None:
            return (video,)

    elif mode == DownloadMode.AUDIO_ONLY:
        if audio is not None:
            return (audio,)

    elif mode == DownloadMode.VIDEO_AUDIO:
        if video is not None and audio is not None:
            return (video, audio)

        combined = find(
            RemoteFormatType.VIDEO_AUDIO
        )

        if combined is not None:
            return (combined,)

    raise ValidationError(
        "No compatible formats are available "
        "for the requested download mode."
    )


def resolve_download_selection(
    url: str,
    media: RemoteMediaInfo,
    *,
    extension: str,
    mode: DownloadMode = DownloadMode.VIDEO_AUDIO,
    format_ids: tuple[str, ...] = (),
) -> DownloadSelection:
    """Resolve formats without requiring an output path."""
    validate_download_selection(url, mode, format_ids)
    _validate_media(url, media)

    if not isinstance(extension, str):
        raise ValidationError("Unsupported download output format.")

    container = _resolve_container(extension, mode)

    if format_ids:
        formats = _select_explicit_formats(
            format_ids, mode, media, container,
        )
    else:
        formats = _select_automatic_formats(mode, media, container)

    return DownloadSelection(formats=formats, container=container)


def resolve_download_plan(
    request: DownloadRequest,
    media: RemoteMediaInfo,
) -> DownloadPlan:
    """Resolve a download request against extracted metadata."""
    validate_download_request(request)
    selection = resolve_download_selection(
        request.url,
        media,
        extension=request.output_path.suffix,
        mode=request.mode,
        format_ids=request.format_ids,
    )
    return DownloadPlan(
        request=request,
        formats=selection.formats,
        container=selection.container,
    )


def validate_download_capabilities(
    plan: DownloadPlan,
    capabilities: FFmpegCapabilities | None,
) -> None:
    """Validate FFmpeg requirements for a resolved download."""

    if not plan.requires_ffmpeg:
        return

    if capabilities is None:
        raise ValidationError(
            "FFmpeg is required to merge or remux "
            "the selected formats."
        )

    if capabilities.find_muxer(
        plan.container.muxer
    ) is None:
        raise ValidationError(
            f"The installed FFmpeg build does not "
            f"support the '{plan.container.muxer}' muxer."
        )