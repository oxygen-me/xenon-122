"""Lossless FFmpeg command construction for downloads."""

from pathlib import Path

from xenon.core.conversion_compatibility import (
    get_container_compatibility,
)
from xenon.core.download import DownloadMode
from xenon.core.download_selection import DownloadPlan
from xenon.core.errors import ValidationError
from xenon.core.local_paths import validate_local_path
from xenon.core.remote_media import RemoteFormatType


class FFmpegStreamCopyCommandBuilder:
    """Constructs explicit merge and remux commands."""

    def build(
        self,
        executable: Path,
        plan: DownloadPlan,
        sources: tuple[Path, ...],
        output_path: Path,
    ) -> list[str]:
        """Build a lossless media processing command."""

        if not isinstance(sources, tuple):
            raise ValidationError(
                "Download sources must be supplied "
                "as a tuple."
            )

        if len(sources) not in (1, 2):
            raise ValidationError(
                "One or two download sources are required."
            )

        if len(sources) != len(plan.formats):
            raise ValidationError(
                "Download sources do not match "
                "the selected formats."
            )

        self._validate_path(output_path)

        profile = get_container_compatibility(
            output_path.suffix,
            plan.container.muxer,
        )

        if profile != plan.container:
            raise ValidationError(
                "The output path does not match "
                "the selected container."
            )

        for source in sources:
            self._validate_path(source)

            if source == output_path:
                raise ValidationError(
                    "Source and output paths must differ."
                )

        if len(set(sources)) != len(sources):
            raise ValidationError(
                "Duplicate download sources are invalid."
            )

        arguments = [
            str(executable),
            "-hide_banner",
            "-nostdin",
            "-n",
            "-progress",
            "pipe:1",
            "-nostats",
            "-loglevel",
            "error",
        ]

        for source in sources:
            arguments.extend(
                [
                    "-protocol_whitelist",
                    "file",
                    "-i",
                    str(source),
                ]
            )

        arguments.extend(
            self._build_mapping(plan)
        )

        arguments.extend(
            [
                "-c",
                "copy",
                "-map_metadata",
                "0",
                "-map_chapters",
                "-1",
                "-f",
                plan.container.muxer,
                str(output_path),
            ]
        )

        return arguments

    @staticmethod
    def _validate_path(path: Path) -> None:
        if not isinstance(path, Path):
            raise ValidationError(
                "Media paths must be filesystem paths."
            )

        validate_local_path(path)

        if not path.is_absolute():
            raise ValidationError(
                "Media paths must be absolute."
            )

        if not path.name or not path.suffix:
            raise ValidationError(
                "Media paths require a filename "
                "and extension."
            )

    @staticmethod
    def _build_mapping(
        plan: DownloadPlan,
    ) -> list[str]:
        video_inputs = []
        audio_inputs = []

        for index, selected in enumerate(plan.formats):
            if selected.format_type == RemoteFormatType.UNKNOWN:
                raise ValidationError(
                    "Unknown source stream composition."
                )

            if selected.has_video:
                video_inputs.append(index)

            if selected.has_audio:
                audio_inputs.append(index)

        mode = plan.request.mode

        expected = {
            DownloadMode.VIDEO_AUDIO: (1, 1),
            DownloadMode.VIDEO_ONLY: (1, 0),
            DownloadMode.AUDIO_ONLY: (0, 1),
        }

        if mode not in expected:
            raise ValidationError(
                "Unsupported download mode."
            )

        if (
            len(video_inputs),
            len(audio_inputs),
        ) != expected[mode]:
            raise ValidationError(
                "Invalid download stream composition."
            )

        arguments = []

        if video_inputs:
            arguments.extend(
                [
                    "-map",
                    f"{video_inputs[0]}:v:0",
                ]
            )

        if audio_inputs:
            arguments.extend(
                [
                    "-map",
                    f"{audio_inputs[0]}:a:0",
                ]
            )

        return arguments