"""FFprobe execution and media inspection."""

import json

from collections.abc import Callable
from pathlib import Path

from xenon.core.errors import (
    ValidationError,
    OperationCancelledError,
    FFprobeNotFoundError,
    FFprobeExecutionError,
    FFprobeParseError,
)
from xenon.core.local_paths import validate_local_path
from xenon.core.media import MediaInfo
from xenon.engines.ffprobe_parser import parse_media_info
from xenon.tools.ffmpeg_locator import FFmpegLocator
from xenon.tools.managed_capture import run_managed


class FFprobeEngine:
    """Executes FFprobe against local media files."""

    def __init__(self, locator: FFmpegLocator) -> None:
        self._locator = locator

    def probe(
            self,
            path: Path,
            *,
            is_cancelled: Callable[[], bool] | None = None,
    ) -> MediaInfo:
        """Inspect media using the discovered installation."""

        return parse_media_info(
            self.probe_raw(
                path,
                is_cancelled=is_cancelled,
            )
        )

    def probe_raw(
            self,
            path: Path,
            *,
            is_cancelled: Callable[[], bool] | None = None,
    ) -> dict:
        """Return raw FFprobe media information."""

        self._check_cancellation(is_cancelled)

        path = self._resolve_input(path)

        installation = self._locator.locate()

        self._check_cancellation(is_cancelled)

        if installation is None:
            raise FFprobeNotFoundError(
                "FFprobe is not available."
            )

        return self._probe_raw_executable(
            installation.ffprobe_path,
            path,
            is_cancelled=is_cancelled,
        )

    def probe_executable(
            self,
            executable: Path,
            path: Path,
            *,
            is_cancelled: Callable[[], bool] | None = None,
    ) -> MediaInfo:
        """Inspect media using a selected FFprobe executable."""

        self._check_cancellation(is_cancelled)

        path = self._resolve_input(path)

        return parse_media_info(
            self._probe_raw_executable(
                executable,
                path,
                is_cancelled=is_cancelled,
            )
        )

    def _probe_raw_executable(
            self,
            executable: Path,
            path: Path,
            *,
            is_cancelled: Callable[[], bool] | None = None,
    ) -> dict:
        self._check_cancellation(is_cancelled)

        command = [
            str(executable),
            "-v",
            "error",
            "-show_format",
            "-show_streams",
            "-of",
            "json",
            "-protocol_whitelist",
            "file",
            "-i",
            str(path),
        ]

        output = self._execute(
            command,
            is_cancelled=is_cancelled,
        )

        self._check_cancellation(is_cancelled)

        try:
            data = json.loads(output)

        except json.JSONDecodeError as error:
            raise FFprobeParseError(
                "FFprobe returned invalid JSON."
            ) from error

        if not isinstance(data, dict):
            raise FFprobeParseError(
                "FFprobe returned an invalid response."
            )

        return data

    @staticmethod
    def _resolve_input(path: Path) -> Path:
        validate_local_path(path)

        try:
            expanded = path.expanduser()

            validate_local_path(expanded)

            resolved = expanded.resolve(strict=True)

            validate_local_path(resolved)

            if not resolved.is_file():
                raise ValidationError(
                    f"Input is not a regular file: {path}"
                )

            return resolved

        except (OSError, RuntimeError, ValueError) as error:
            raise ValidationError(
                f"Unable to resolve input file: {path}"
            ) from error

    @staticmethod
    def _execute(
            command: list[str],
            *,
            is_cancelled: Callable[[], bool] | None,
    ) -> str:
        FFprobeEngine._check_cancellation(is_cancelled)

        try:
            result = run_managed(
                command,
                is_cancelled=is_cancelled,
            )

        except OperationCancelledError as error:
            raise OperationCancelledError(
                "Media inspection was cancelled."
            ) from error

        except OSError as error:
            raise FFprobeExecutionError(
                f"Failed to execute FFprobe: {error}"
            ) from error

        FFprobeEngine._check_cancellation(is_cancelled)

        if result.returncode != 0:
            raise FFprobeExecutionError(
                result.stderr.strip()
                or (
                    "FFprobe exited with code "
                    f"{result.returncode}."
                )
            )

        return result.stdout

    @staticmethod
    def _check_cancellation(
        is_cancelled: Callable[[], bool] | None,
    ) -> None:
        if is_cancelled is not None and is_cancelled():
            raise OperationCancelledError(
                "Media inspection was cancelled."
            )
