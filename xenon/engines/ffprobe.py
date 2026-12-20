"""FFprobe execution and media inspection."""

import json
import subprocess

from collections.abc import Callable
from pathlib import Path
from typing import Any

from xenon.core.errors import (
    ValidationError,
    OperationCancelledError,
    FFprobeNotFoundError,
    FFprobeExecutionError,
    FFprobeParseError,
)
from xenon.core.media import MediaInfo
from xenon.engines.ffprobe_parser import parse_media_info
from xenon.tools.ffmpeg_locator import FFmpegLocator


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
        """Inspect a media file and return typed media information."""

        data = self.probe_raw(
            path,
            is_cancelled=is_cancelled,
        )

        return parse_media_info(data)

    def probe_raw(
        self,
        path: Path,
        *,
        is_cancelled: Callable[[], bool] | None = None,
    ) -> dict[str, Any]:
        """Inspect a media file and return raw FFprobe data."""

        self._check_cancellation(is_cancelled)

        path = path.expanduser().resolve()

        if not path.is_file():
            raise ValidationError(f"Media file does not exist: {path}")

        installation = self._locator.locate()

        if installation is None:
            raise FFprobeNotFoundError(
                "No usable FFmpeg installation was found."
            )

        self._check_cancellation(is_cancelled)

        command = [
            str(installation.ffprobe_path),
            "-v", "error",
            "-show_format",
            "-show_streams",
            "-of", "json",
            "-i", str(path),
        ]

        output = self._execute(command, is_cancelled)

        try:
            data = json.loads(output)
        except json.JSONDecodeError as error:
            raise FFprobeParseError(
                "FFprobe returned invalid JSON."
            ) from error

        if not isinstance(data, dict):
            raise FFprobeParseError(
                "FFprobe returned an unexpected JSON structure."
            )

        return data

    @staticmethod
    def _execute(
        command: list[str],
        is_cancelled: Callable[[], bool] | None,
    ) -> str:
        try:
            process = subprocess.Popen(
                command,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                encoding="utf-8",
                errors="replace",
                creationflags=subprocess.CREATE_NO_WINDOW,
            )
        except OSError as error:
            raise FFprobeExecutionError(
                f"Failed to start FFprobe: {error}"
            ) from error

        try:
            while True:
                FFprobeEngine._check_cancellation(is_cancelled)

                try:
                    stdout, stderr = process.communicate(
                        timeout=0.1,
                    )
                    break
                except subprocess.TimeoutExpired:
                    continue

            if process.returncode != 0:
                raise FFprobeExecutionError(
                    stderr.strip()
                    or f"FFprobe exited with code {process.returncode}."
                )

            return stdout

        finally:
            if process.poll() is None:
                process.kill()
                process.communicate()

    @staticmethod
    def _check_cancellation(
        is_cancelled: Callable[[], bool] | None,
    ) -> None:
        if is_cancelled is not None and is_cancelled():
            raise OperationCancelledError(
                "Media inspection was cancelled."
            )