"""Discovery of capabilities exposed by FFmpeg."""

import subprocess

from collections.abc import Callable
from pathlib import Path

from xenon.tools.managed_capture import run_managed

from xenon.core.errors import (
    FFmpegCapabilityError,
    FFmpegExecutionError,
    FFmpegNotFoundError,
    OperationCancelledError,
)
from xenon.core.ffmpeg_capabilities import (
    FFmpegCapabilities,
)
from xenon.engines.ffmpeg_capability_parser import (
    parse_codecs,
    parse_formats,
    parse_hardware_accelerators,
)
from xenon.tools.ffmpeg_locator import FFmpegLocator


class FFmpegCapabilityDiscovery:
    """Queries an installed FFmpeg executable."""

    QUERY_TIMEOUT = 15

    def __init__(
        self,
        locator: FFmpegLocator,
    ) -> None:
        self._locator = locator

    def discover(
            self,
            *,
            is_cancelled: Callable[[], bool] | None = None,
    ) -> FFmpegCapabilities:
        """Discover the installed FFmpeg build's capabilities."""

        self._check_cancellation(is_cancelled)

        installation = self._locator.locate()

        self._check_cancellation(is_cancelled)

        if installation is None:
            raise FFmpegNotFoundError(
                "No valid FFmpeg installation was found."
            )

        return self.discover_executable(
            installation.ffmpeg_path,
            is_cancelled=is_cancelled,
        )

    def discover_executable(
            self,
            executable: Path,
            *,
            is_cancelled: Callable[[], bool] | None = None,
    ) -> FFmpegCapabilities:
        """Discover capabilities of a specific executable."""

        self._check_cancellation(is_cancelled)

        encoders = parse_codecs(
            self._query(
                executable,
                "-encoders",
                is_cancelled,
            )
        )

        decoders = parse_codecs(
            self._query(
                executable,
                "-decoders",
                is_cancelled,
            )
        )

        muxers = parse_formats(
            self._query(
                executable,
                "-muxers",
                is_cancelled,
            )
        )

        demuxers = parse_formats(
            self._query(
                executable,
                "-demuxers",
                is_cancelled,
            )
        )

        hardware_accelerators = parse_hardware_accelerators(
            self._query(
                executable,
                "-hwaccels",
                is_cancelled,
            )
        )

        if not encoders:
            raise FFmpegCapabilityError(
                "FFmpeg returned no recognizable encoders."
            )

        if not decoders:
            raise FFmpegCapabilityError(
                "FFmpeg returned no recognizable decoders."
            )

        if not muxers:
            raise FFmpegCapabilityError(
                "FFmpeg returned no recognizable muxers."
            )

        if not demuxers:
            raise FFmpegCapabilityError(
                "FFmpeg returned no recognizable demuxers."
            )

        return FFmpegCapabilities(
            encoders=encoders,
            decoders=decoders,
            muxers=muxers,
            demuxers=demuxers,
            hardware_accelerators=hardware_accelerators,
        )

    def _query(
            self,
            executable: Path,
            argument: str,
            is_cancelled: Callable[[], bool] | None,
    ) -> str:
        self._check_cancellation(is_cancelled)

        command = [
            str(executable),
            "-hide_banner",
            argument,
        ]

        try:
            result = run_managed(
                command,
                timeout=self.QUERY_TIMEOUT,
                is_cancelled=is_cancelled,
            )

        except OperationCancelledError as error:
            raise OperationCancelledError(
                "FFmpeg capability discovery was cancelled."
            ) from error

        except subprocess.TimeoutExpired as error:
            raise FFmpegCapabilityError(
                f"FFmpeg capability query timed out: "
                f"{argument}"
            ) from error

        except OSError as error:
            raise FFmpegExecutionError(
                f"Unable to execute FFmpeg: {error}"
            ) from error

        self._check_cancellation(is_cancelled)

        if result.returncode != 0:
            message = (
                    result.stderr.strip()
                    or f"FFmpeg exited with code "
                       f"{result.returncode}."
            )

            raise FFmpegExecutionError(message)

        return result.stdout

    @staticmethod
    def _check_cancellation(
        is_cancelled: Callable[[], bool] | None,
    ) -> None:
        if is_cancelled is not None and is_cancelled():
            raise OperationCancelledError(
                "FFmpeg capability discovery was cancelled."
            )