"""yt-dlp execution and remote media extraction."""

import json

from collections.abc import Callable
from pathlib import Path
from typing import Any

from xenon.core.download_validation import validate_download_url
from xenon.core.errors import (
    OperationCancelledError,
    YtDlpNotFoundError,
    YtDlpExecutionError,
    YtDlpExtractionError,
    YtDlpParseError,
)
from xenon.core.remote_media import RemoteMediaInfo
from xenon.engines.ytdlp_parser import parse_remote_media
from xenon.tools.ytdlp_locator import YtDlpLocator
from xenon.tools.managed_capture import run_managed


class YtDlpEngine:
    """Executes yt-dlp for remote media operations."""

    def __init__(
        self,
        locator: YtDlpLocator,
    ) -> None:
        self._locator = locator

    def extract(
        self,
        url: str,
        *,
        is_cancelled: Callable[[], bool] | None = None,
    ) -> RemoteMediaInfo:
        """Extract media using the discovered installation."""

        data = self.extract_raw(
            url,
            is_cancelled=is_cancelled,
        )

        self._check_cancellation(is_cancelled)

        result = parse_remote_media(
            data,
            url=url,
        )

        self._check_cancellation(is_cancelled)

        return result

    def extract_raw(
        self,
        url: str,
        *,
        is_cancelled: Callable[[], bool] | None = None,
    ) -> dict[str, Any]:
        """Return raw yt-dlp media information."""

        self._check_cancellation(is_cancelled)

        validate_download_url(url)

        installation = self._locator.locate()

        self._check_cancellation(is_cancelled)

        if installation is None:
            raise YtDlpNotFoundError(
                "yt-dlp is not available."
            )

        return self._extract_raw_executable(
            installation.executable_path,
            url,
            is_cancelled=is_cancelled,
        )

    def extract_executable(
        self,
        executable: Path,
        url: str,
        *,
        is_cancelled: Callable[[], bool] | None = None,
    ) -> RemoteMediaInfo:
        """Extract media using a selected yt-dlp executable."""

        self._check_cancellation(is_cancelled)

        validate_download_url(url)

        data = self._extract_raw_executable(
            executable,
            url,
            is_cancelled=is_cancelled,
        )

        self._check_cancellation(is_cancelled)

        result = parse_remote_media(
            data,
            url=url,
        )

        self._check_cancellation(is_cancelled)

        return result

    def _extract_raw_executable(
        self,
        executable: Path,
        url: str,
        *,
        is_cancelled: Callable[[], bool] | None = None,
    ) -> dict[str, Any]:
        self._check_cancellation(is_cancelled)

        command = self._build_extraction_command(
            executable,
            url,
        )

        output = self._execute(
            command,
            is_cancelled=is_cancelled,
        )

        self._check_cancellation(is_cancelled)

        try:
            data = json.loads(output)

        except (ValueError, RecursionError) as error:
            raise YtDlpParseError(
                "yt-dlp returned invalid JSON."
            ) from error

        if not isinstance(data, dict):
            raise YtDlpParseError(
                "yt-dlp returned an invalid response."
            )

        self._check_cancellation(is_cancelled)

        return data

    @staticmethod
    def _build_extraction_command(
        executable: Path,
        url: str,
    ) -> list[str]:
        return [
            str(executable),
            "--ignore-config",
            "--no-plugin-dirs",
            "--no-cache-dir",
            "--no-playlist",
            "--simulate",
            "--skip-download",
            "--dump-single-json",
            "--no-progress",
            "--no-color",
            "--encoding",
            "utf-8",
            "--socket-timeout",
            "15",
            "--retries",
            "2",
            "--extractor-retries",
            "2",
            "--",
            url,
        ]

    @staticmethod
    def _execute(
            command: list[str],
            *,
            is_cancelled: Callable[[], bool] | None,
    ) -> str:
        YtDlpEngine._check_cancellation(is_cancelled)

        try:
            result = run_managed(
                command,
                is_cancelled=is_cancelled,
            )

        except OperationCancelledError as error:
            raise OperationCancelledError(
                "Remote media extraction was cancelled."
            ) from error

        except OSError as error:
            raise YtDlpExecutionError(
                f"Failed to execute yt-dlp: {error}"
            ) from error

        YtDlpEngine._check_cancellation(is_cancelled)

        if result.returncode != 0:
            raise YtDlpExtractionError(
                result.stderr.strip()
                or (
                    "yt-dlp exited with code "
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
                "Remote media extraction was cancelled."
            )
