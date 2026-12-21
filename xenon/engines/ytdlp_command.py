"""Deterministic yt-dlp download command generation."""

from pathlib import Path

from xenon.core.download_validation import (
    validate_download_url,
)
from xenon.core.errors import ValidationError
from xenon.core.local_paths import validate_local_path
from xenon.engines.ytdlp_format_selector import (
    build_format_selector,
)


DOWNLOAD_PROGRESS_PREFIX = "xenon-progress:"


DOWNLOAD_PROGRESS_TEMPLATE = (
    "download:"
    + DOWNLOAD_PROGRESS_PREFIX
    + "{"
    + '"status":%(progress.status)j,'
    + '"downloaded_bytes":%(progress.downloaded_bytes)j,'
    + '"total_bytes":%(progress.total_bytes)j,'
    + '"total_bytes_estimate":'
    + "%(progress.total_bytes_estimate)j,"
    + '"speed":%(progress.speed)j,'
    + '"eta":%(progress.eta)j,'
    + '"fragment_index":%(progress.fragment_index)j,'
    + '"fragment_count":%(progress.fragment_count)j'
    + "}"
)


class YtDlpCommandBuilder:
    """Builds commands for individual remote format downloads."""

    def build(
        self,
        executable: Path,
        url: str,
        format_id: str,
        output_path: Path,
        *,
        ffmpeg_path: Path | None = None,
    ) -> list[str]:
        """Build a download command targeting a staged file."""

        validate_download_url(url)

        self._validate_output_path(output_path)

        selector = build_format_selector(
            (format_id,)
        )

        arguments = [
            str(executable),
            "--ignore-config",
            "--no-plugin-dirs",
            "--no-cache-dir",
            "--no-playlist",
            "--no-simulate",
            "--no-color",
            "--encoding",
            "utf-8",
            "--socket-timeout",
            "15",
            "--retries",
            "2",
            "--extractor-retries",
            "2",
            "--fragment-retries",
            "2",
            "--abort-on-unavailable-fragments",
            "--no-overwrites",
            "--no-continue",
            "--part",
            "--no-mtime",
            "--newline",
            "--progress",
            "--progress-delta",
            "0.1",
            "--output-na-placeholder",
            "null",
            "--progress-template",
            DOWNLOAD_PROGRESS_TEMPLATE,
            "--format",
            selector,
            "--output",
            self._escape_output_path(
                output_path
            ),
        ]

        if ffmpeg_path is not None:
            arguments.extend(
                [
                    "--ffmpeg-location",
                    str(ffmpeg_path),
                ]
            )

        arguments.extend(
            [
                "--",
                url,
            ]
        )

        return arguments

    @staticmethod
    def _validate_output_path(
        path: Path,
    ) -> None:
        if not isinstance(path, Path):
            raise ValidationError(
                "The download output must be "
                "a filesystem path."
            )

        validate_local_path(path)

        if not path.is_absolute():
            raise ValidationError(
                "The staged download path "
                "must be absolute."
            )

        if not path.name or path.name in {".", ".."}:
            raise ValidationError(
                "A download filename is required."
            )

        if not path.suffix:
            raise ValidationError(
                "The download filename "
                "requires an extension."
            )

    @staticmethod
    def _escape_output_path(
        path: Path,
    ) -> str:
        """Escape literal percent signs in output templates."""

        return str(path).replace("%", "%%")