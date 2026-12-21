"""Container compatibility policies for media conversion."""

from dataclasses import dataclass
from types import MappingProxyType

from xenon.core.conversion import (
    ConversionRequest,
    StreamMode,
)
from xenon.core.ffmpeg_capabilities import CodecType
from xenon.core.errors import ValidationError
from xenon.core.media import MediaInfo


@dataclass(frozen=True)
class StreamCompatibility:
    """Supported codecs and preferred encoders."""

    codecs: frozenset[str]
    encoders: tuple[str, ...]

    @property
    def supported(self) -> bool:
        return bool(self.codecs or self.encoders)


@dataclass(frozen=True)
class ContainerCompatibility:
    """Compatibility policy for an output format."""

    extension: str
    muxer: str

    video: StreamCompatibility
    audio: StreamCompatibility
    subtitles: StreamCompatibility

    def get_stream(
        self,
        codec_type: CodecType,
    ) -> StreamCompatibility:
        if codec_type == CodecType.VIDEO:
            return self.video

        if codec_type == CodecType.AUDIO:
            return self.audio

        if codec_type == CodecType.SUBTITLE:
            return self.subtitles

        raise ValueError(
            f"Unsupported codec type: {codec_type}"
        )


def _stream(
    codecs: str,
    encoders: str,
) -> StreamCompatibility:
    return StreamCompatibility(
        codecs=frozenset(codecs.split()),
        encoders=tuple(encoders.split()),
    )


_UNSUPPORTED = _stream("", "")


_MP4_VIDEO = _stream(
    "h264 hevc av1 mpeg4",
    "libx264 libx265 libsvtav1 libaom-av1 mpeg4",
)

_MP4_AUDIO = _stream(
    "aac mp3 alac ac3 eac3",
    "aac libmp3lame alac ac3 eac3",
)

_MP4_SUBTITLES = _stream(
    "mov_text",
    "mov_text",
)


_MATROSKA_VIDEO = _stream(
    "h264 hevc av1 vp8 vp9 mpeg4 mpeg2video "
    "mpeg1video ffv1 mjpeg theora",
    "libx264 libx265 libvpx-vp9 libvpx "
    "libsvtav1 libaom-av1 mpeg4 mpeg2video "
    "mpeg1video ffv1 mjpeg libtheora",
)

_MATROSKA_AUDIO = _stream(
    "aac mp3 mp2 opus vorbis flac ac3 eac3 "
    "dts truehd alac pcm_s16le pcm_s24le pcm_s32le",
    "aac libopus libmp3lame flac libvorbis "
    "ac3 eac3 mp2 alac pcm_s16le pcm_s24le pcm_s32le",
)

_MATROSKA_SUBTITLES = _stream(
    "subrip ass ssa webvtt hdmv_pgs_subtitle "
    "dvd_subtitle",
    "srt ass ssa webvtt dvdsub",
)


_WEBM_VIDEO = _stream(
    "vp8 vp9 av1",
    "libvpx-vp9 libvpx libsvtav1 libaom-av1",
)

_WEBM_AUDIO = _stream(
    "opus vorbis",
    "libopus libvorbis",
)

_WEBM_SUBTITLES = _stream(
    "webvtt",
    "webvtt",
)


_PCM_LE = _stream(
    "pcm_s16le pcm_s24le pcm_s32le "
    "pcm_f32le pcm_f64le pcm_u8",
    "pcm_s16le pcm_s24le pcm_s32le "
    "pcm_f32le pcm_f64le pcm_u8",
)

_PCM_BE = _stream(
    "pcm_s16be pcm_s24be pcm_s32be pcm_s8",
    "pcm_s16be pcm_s24be pcm_s32be pcm_s8",
)


_ASF_AUDIO = _stream(
    "wmav1 wmav2",
    "wmav2 wmav1",
)


_MPEG_AUDIO = _stream(
    "mp2 mp3 ac3",
    "mp2 libmp3lame ac3",
)


_PROFILES = (
    ContainerCompatibility(
        ".mp4",
        "mp4",
        _MP4_VIDEO,
        _MP4_AUDIO,
        _MP4_SUBTITLES,
    ),
    ContainerCompatibility(
        ".mkv",
        "matroska",
        _MATROSKA_VIDEO,
        _MATROSKA_AUDIO,
        _MATROSKA_SUBTITLES,
    ),
    ContainerCompatibility(
        ".webm",
        "webm",
        _WEBM_VIDEO,
        _WEBM_AUDIO,
        _WEBM_SUBTITLES,
    ),
    ContainerCompatibility(
        ".mov",
        "mov",
        _stream(
            "h264 hevc mpeg4 prores mjpeg",
            "libx264 libx265 prores_ks prores mpeg4 mjpeg",
        ),
        _stream(
            "aac alac pcm_s16le pcm_s24le pcm_s32le",
            "aac alac pcm_s16le pcm_s24le pcm_s32le",
        ),
        _MP4_SUBTITLES,
    ),
    ContainerCompatibility(
        ".avi",
        "avi",
        _stream(
            "mpeg4 mjpeg mpeg2video ffv1",
            "mpeg4 mjpeg mpeg2video ffv1",
        ),
        _stream(
            "mp3 mp2 ac3 pcm_s16le",
            "libmp3lame mp2 ac3 pcm_s16le",
        ),
        _UNSUPPORTED,
    ),
    ContainerCompatibility(
        ".wmv",
        "asf",
        _stream(
            "wmv1 wmv2",
            "wmv2 wmv1",
        ),
        _ASF_AUDIO,
        _UNSUPPORTED,
    ),
    ContainerCompatibility(
        ".flv",
        "flv",
        _stream(
            "h264 flv1",
            "libx264 flv",
        ),
        _stream(
            "aac mp3",
            "aac libmp3lame",
        ),
        _UNSUPPORTED,
    ),
    ContainerCompatibility(
        ".ts",
        "mpegts",
        _stream(
            "h264 hevc mpeg2video",
            "libx264 libx265 mpeg2video",
        ),
        _stream(
            "aac mp2 mp3 ac3 eac3",
            "aac mp2 libmp3lame ac3 eac3",
        ),
        _stream(
            "dvb_subtitle",
            "dvbsub",
        ),
    ),
    ContainerCompatibility(
        ".mpg",
        "mpeg",
        _stream(
            "mpeg1video mpeg2video",
            "mpeg2video mpeg1video",
        ),
        _MPEG_AUDIO,
        _UNSUPPORTED,
    ),
    ContainerCompatibility(
        ".mp3",
        "mp3",
        _UNSUPPORTED,
        _stream("mp3", "libmp3lame"),
        _UNSUPPORTED,
    ),
    ContainerCompatibility(
        ".m4a",
        "ipod",
        _UNSUPPORTED,
        _stream("aac alac", "aac alac"),
        _UNSUPPORTED,
    ),
    ContainerCompatibility(
        ".wav",
        "wav",
        _UNSUPPORTED,
        _PCM_LE,
        _UNSUPPORTED,
    ),
    ContainerCompatibility(
        ".flac",
        "flac",
        _UNSUPPORTED,
        _stream("flac", "flac"),
        _UNSUPPORTED,
    ),
    ContainerCompatibility(
        ".aac",
        "adts",
        _UNSUPPORTED,
        _stream("aac", "aac"),
        _UNSUPPORTED,
    ),
    ContainerCompatibility(
        ".ogg",
        "ogg",
        _stream("theora", "libtheora"),
        _stream(
            "vorbis opus flac",
            "libvorbis libopus flac",
        ),
        _UNSUPPORTED,
    ),
    ContainerCompatibility(
        ".opus",
        "opus",
        _UNSUPPORTED,
        _stream("opus", "libopus"),
        _UNSUPPORTED,
    ),
    ContainerCompatibility(
        ".aiff",
        "aiff",
        _UNSUPPORTED,
        _PCM_BE,
        _UNSUPPORTED,
    ),
    ContainerCompatibility(
        ".wma",
        "asf",
        _UNSUPPORTED,
        _ASF_AUDIO,
        _UNSUPPORTED,
    ),
    ContainerCompatibility(
        ".mka",
        "matroska",
        _UNSUPPORTED,
        _MATROSKA_AUDIO,
        _UNSUPPORTED,
    ),
)


CONTAINER_COMPATIBILITY = MappingProxyType(
    {
        profile.extension: profile
        for profile in _PROFILES
    }
)

def get_container_compatibility(
    extension: str,
    muxer: str | None = None,
) -> ContainerCompatibility | None:
    """Return the matching output compatibility profile."""

    profile = CONTAINER_COMPATIBILITY.get(
        extension.lower()
    )

    if profile is None:
        return None

    if muxer is not None and profile.muxer != muxer:
        return None

    return profile


def supports_stream(
    profile: ContainerCompatibility,
    codec_type: CodecType,
) -> bool:
    """Return whether a stream category is supported."""

    return profile.get_stream(codec_type).supported


def supports_codec(
    profile: ContainerCompatibility,
    codec_type: CodecType,
    codec: str | None,
) -> bool:
    """Return whether a source codec is supported."""

    if codec is None:
        return False

    return (
        codec
        in profile.get_stream(codec_type).codecs
    )


def supports_encoder(
    profile: ContainerCompatibility,
    codec_type: CodecType,
    encoder: str | None,
) -> bool:
    """Return whether an encoder is supported."""

    if encoder is None:
        return False

    return (
        encoder
        in profile.get_stream(codec_type).encoders
    )


def filter_compatible_encoders(
    profile: ContainerCompatibility,
    codec_type: CodecType,
    available_encoders: tuple[str, ...],
) -> tuple[str, ...]:
    """Return installed compatible encoders in preference order."""

    available = frozenset(available_encoders)

    return tuple(
        encoder
        for encoder in profile.get_stream(
            codec_type
        ).encoders
        if encoder in available
    )


def preferred_encoder(
    profile: ContainerCompatibility,
    codec_type: CodecType,
    available_encoders: tuple[str, ...],
) -> str | None:
    """Return the preferred installed compatible encoder."""

    compatible = filter_compatible_encoders(
        profile,
        codec_type,
        available_encoders,
    )

    return compatible[0] if compatible else None


def can_copy_streams(
    profile: ContainerCompatibility,
    codec_type: CodecType,
    codecs: tuple[str | None, ...],
) -> bool:
    """Return whether every source codec can be copied."""

    return bool(codecs) and all(
        supports_codec(
            profile,
            codec_type,
            codec,
        )
        for codec in codecs
    )


@dataclass(frozen=True)
class StreamRecommendation:
    """Recommended configuration for a stream category."""

    mode: StreamMode
    encoder: str | None = None
    reason: str | None = None

    @property
    def is_available(self) -> bool:
        return (
            self.mode != StreamMode.ENCODE
            or self.encoder is not None
        )


def recommend_stream_configuration(
    profile: ContainerCompatibility,
    codec_type: CodecType,
    source_codecs: tuple[str | None, ...],
    available_encoders: tuple[str, ...],
) -> StreamRecommendation:
    """Recommend a conservative output configuration."""

    if not source_codecs:
        return StreamRecommendation(
            mode=StreamMode.DISCARD,
            reason="No source streams.",
        )

    if not supports_stream(profile, codec_type):
        return StreamRecommendation(
            mode=StreamMode.DISCARD,
            reason=(
                "The output format does not support "
                "this stream category."
            ),
        )

    if can_copy_streams(
        profile,
        codec_type,
        source_codecs,
    ):
        return StreamRecommendation(
            mode=StreamMode.COPY,
        )

    encoder = preferred_encoder(
        profile,
        codec_type,
        available_encoders,
    )

    if encoder is None:
        return StreamRecommendation(
            mode=StreamMode.ENCODE,
            reason=(
                "No compatible encoder is available."
            ),
        )

    return StreamRecommendation(
        mode=StreamMode.ENCODE,
        encoder=encoder,
        reason=(
            "Source codecs require conversion "
            "for this output format."
        ),
    )


def validate_conversion_compatibility(
    request: ConversionRequest,
    media: MediaInfo | None = None,
) -> None:
    """Validate a request against the supported format policy."""

    profile = get_container_compatibility(
        request.output_path.suffix,
        request.container,
    )

    if profile is None:
        return

    categories = (
        (
            request.video,
            CodecType.VIDEO,
            media.video_streams if media else (),
        ),
        (
            request.audio,
            CodecType.AUDIO,
            media.audio_streams if media else (),
        ),
        (
            request.subtitles,
            CodecType.SUBTITLE,
            media.subtitle_streams if media else (),
        ),
    )

    for options, codec_type, streams in categories:
        if options.mode == StreamMode.DISCARD:
            continue

        # A retained but absent category produces no streams.
        if media is not None and not streams:
            continue

        category = codec_type.value

        if not supports_stream(profile, codec_type):
            raise ValidationError(
                f"{profile.extension} does not support "
                f"{category} streams."
            )

        if options.mode == StreamMode.ENCODE:
            if not supports_encoder(
                profile,
                codec_type,
                options.encoder,
            ):
                raise ValidationError(
                    f"Encoder '{options.encoder}' is not "
                    f"supported by the "
                    f"{profile.extension} compatibility policy."
                )

        elif options.mode == StreamMode.COPY:
            if media is None:
                continue

            for stream in streams:
                if not supports_codec(
                    profile,
                    codec_type,
                    stream.codec_name,
                ):
                    codec = (
                        stream.codec_name
                        or "unknown"
                    )

                    raise ValidationError(
                        f"Cannot copy {category} codec "
                        f"'{codec}' to {profile.extension}."
                    )