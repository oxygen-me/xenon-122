"""Verification policies for downloaded media."""

from xenon.core.download import DownloadMode
from xenon.core.download_selection import (
    DownloadPlan,
    normalize_remote_codec,
)
from xenon.core.errors import YtDlpVerificationError
from xenon.core.ffmpeg_capabilities import CodecType
from xenon.core.media import MediaInfo
from xenon.core.remote_media import RemoteFormat


_CONTAINER_ALIASES = {
    "mp4": "mov",
    "ipod": "mov",
    "webm": "matroska",
    "adts": "aac",
    "mpeg": "mpeg",
    "opus": "ogg",
}


def _validate_streams(
    media: MediaInfo,
    *,
    video_codec: str | None,
    audio_codec: str | None,
) -> None:
    """Verify exact stream composition and codec identity."""

    expected_video = int(video_codec is not None)
    expected_audio = int(audio_codec is not None)

    if len(media.video_streams) != expected_video:
        raise YtDlpVerificationError(
            "Unexpected number of video streams."
        )

    if len(media.audio_streams) != expected_audio:
        raise YtDlpVerificationError(
            "Unexpected number of audio streams."
        )

    if len(media.streams) != (
        expected_video + expected_audio
    ):
        raise YtDlpVerificationError(
            "Unexpected additional media streams."
        )

    if video_codec is not None:
        actual = media.video_streams[0].codec_name

        if actual != video_codec:
            raise YtDlpVerificationError(
                "The video codec does not match "
                "the selected format."
            )

    if audio_codec is not None:
        actual = media.audio_streams[0].codec_name

        if actual != audio_codec:
            raise YtDlpVerificationError(
                "The audio codec does not match "
                "the selected format."
            )


def validate_download_source(
    selected: RemoteFormat,
    media: MediaInfo,
) -> None:
    """Verify an independently downloaded source."""

    video_codec = normalize_remote_codec(
        selected.video_codec,
        CodecType.VIDEO,
    )

    audio_codec = normalize_remote_codec(
        selected.audio_codec,
        CodecType.AUDIO,
    )

    if video_codec is None and audio_codec is None:
        raise YtDlpVerificationError(
            "The selected format has no known codecs."
        )

    _validate_streams(
        media,
        video_codec=video_codec,
        audio_codec=audio_codec,
    )


def validate_download_output(
    plan: DownloadPlan,
    media: MediaInfo,
) -> None:
    """Verify the final staged download."""

    video_codec = None
    audio_codec = None

    for selected in plan.formats:
        if selected.has_video:
            video_codec = normalize_remote_codec(
                selected.video_codec,
                CodecType.VIDEO,
            )

        if selected.has_audio:
            audio_codec = normalize_remote_codec(
                selected.audio_codec,
                CodecType.AUDIO,
            )

    mode = plan.request.mode

    if mode in (
        DownloadMode.VIDEO_ONLY,
        DownloadMode.VIDEO_AUDIO,
    ) and video_codec is None:
        raise YtDlpVerificationError(
            "The expected video codec is unknown."
        )

    if mode in (
        DownloadMode.AUDIO_ONLY,
        DownloadMode.VIDEO_AUDIO,
    ) and audio_codec is None:
        raise YtDlpVerificationError(
            "The expected audio codec is unknown."
        )

    if mode == DownloadMode.VIDEO_ONLY:
        audio_codec = None

    if mode == DownloadMode.AUDIO_ONLY:
        video_codec = None

    _validate_streams(
        media,
        video_codec=video_codec,
        audio_codec=audio_codec,
    )

    if (
        video_codec is not None
        and video_codec not in plan.container.video.codecs
    ):
        raise YtDlpVerificationError(
            "The output video codec is incompatible "
            "with the requested container."
        )

    if (
        audio_codec is not None
        and audio_codec not in plan.container.audio.codecs
    ):
        raise YtDlpVerificationError(
            "The output audio codec is incompatible "
            "with the requested container."
        )

    _validate_container(
        plan.container.muxer,
        media.format.format_name,
    )


def _validate_container(
    muxer: str,
    format_name: str | None,
) -> None:
    """Verify the reported container family."""

    if not format_name:
        raise YtDlpVerificationError(
            "The output container could not be identified."
        )

    reported = {
        name.strip()
        for name in format_name.split(",")
    }

    expected = _CONTAINER_ALIASES.get(
        muxer,
        muxer,
    )

    if expected not in reported and muxer not in reported:
        raise YtDlpVerificationError(
            "The output container does not match "
            "the requested format."
        )