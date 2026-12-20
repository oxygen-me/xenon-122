"""Deterministic FFmpeg conversion command generation."""

from pathlib import Path

from xenon.core.conversion import (
    AudioOptions,
    ConversionRequest,
    StreamMode,
    SubtitleOptions,
    VideoOptions,
)
from xenon.core.conversion_validation import (
    validate_conversion_request,
)
from xenon.engines.ffmpeg_encoder_options import (
    build_video_encoder_options,
)


class FFmpegCommandBuilder:
    """Translates conversion requests into FFmpeg commands."""

    def build(
        self,
        executable: Path,
        request: ConversionRequest,
    ) -> list[str]:
        """Build a complete FFmpeg command."""

        validate_conversion_request(request)

        arguments = [
            str(executable),
            "-hide_banner",
            "-nostdin",
            "-y" if request.overwrite else "-n",
            "-protocol_whitelist",
            "file",
            "-i",
            str(request.input_path),
        ]

        arguments.extend(
            self._build_stream_mapping(request)
        )

        arguments.extend(
            self._build_video_options(request.video)
        )

        arguments.extend(
            self._build_audio_options(request.audio)
        )

        arguments.extend(
            self._build_subtitle_options(
                request.subtitles
            )
        )

        arguments.extend(
            self._build_metadata_options(request)
        )

        if request.container is not None:
            arguments.extend(
                ["-f", request.container]
            )

        arguments.append(
            str(request.output_path)
        )

        return arguments

    @staticmethod
    def _build_stream_mapping(
        request: ConversionRequest,
    ) -> list[str]:
        arguments: list[str] = []

        categories = (
            ("v", request.video.mode),
            ("a", request.audio.mode),
            ("s", request.subtitles.mode),
        )

        for stream_type, mode in categories:
            if mode != StreamMode.DISCARD:
                arguments.extend(
                    ["-map", f"0:{stream_type}?"]
                )

        return arguments

    @staticmethod
    def _build_video_options(
        options: VideoOptions,
    ) -> list[str]:
        if options.mode == StreamMode.DISCARD:
            return ["-vn"]

        if options.mode == StreamMode.COPY:
            return ["-c:v", "copy"]

        assert options.encoder is not None

        arguments = [
            "-c:v",
            options.encoder,
        ]

        if options.bit_rate is not None:
            arguments.extend(
                ["-b:v", str(options.bit_rate)]
            )

        arguments.extend(
            build_video_encoder_options(options)
        )

        if (
            options.width is not None
            or options.height is not None
        ):
            width = (
                options.width
                if options.width is not None
                else -2
            )

            height = (
                options.height
                if options.height is not None
                else -2
            )

            arguments.extend(
                [
                    "-vf",
                    f"scale={width}:{height}",
                ]
            )

        if options.frame_rate is not None:
            arguments.extend(
                ["-r", str(options.frame_rate)]
            )

        return arguments

    @staticmethod
    def _build_audio_options(
        options: AudioOptions,
    ) -> list[str]:
        if options.mode == StreamMode.DISCARD:
            return ["-an"]

        if options.mode == StreamMode.COPY:
            return ["-c:a", "copy"]

        assert options.encoder is not None

        arguments = [
            "-c:a",
            options.encoder,
        ]

        if options.bit_rate is not None:
            arguments.extend(
                ["-b:a", str(options.bit_rate)]
            )

        if options.sample_rate is not None:
            arguments.extend(
                ["-ar", str(options.sample_rate)]
            )

        if options.channels is not None:
            arguments.extend(
                ["-ac", str(options.channels)]
            )

        return arguments

    @staticmethod
    def _build_subtitle_options(
            options: SubtitleOptions,
    ) -> list[str]:
        if options.mode == StreamMode.DISCARD:
            return ["-sn"]

        if options.mode == StreamMode.COPY:
            return ["-c:s", "copy"]

        assert options.encoder is not None

        return [
            "-c:s",
            options.encoder,
        ]

    @staticmethod
    def _build_metadata_options(
        request: ConversionRequest,
    ) -> list[str]:
        if request.preserve_metadata:
            return [
                "-map_metadata", "0",
            ]

        return [
            "-map_metadata", "-1",
            "-map_metadata:s", "-1",
            "-map_metadata:c", "-1",
        ]