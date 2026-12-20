"""FFmpeg media conversion engine."""

from collections.abc import Callable
from dataclasses import replace
from time import monotonic
from pathlib import Path

from xenon.core.conversion import (
    ConversionRequest,
    ConversionResult,
)
from xenon.core.conversion_execution_validation import (
    validate_conversion_execution,
)
from xenon.core.conversion_validation import (
    validate_conversion_request,
)
from xenon.core.conversion_media_validation import (
    validate_conversion_media,
)
from xenon.engines.ffprobe import FFprobeEngine
from xenon.core.errors import (
    FFmpegNotFoundError,
    OperationCancelledError,
    FFmpegExecutionError,
    FFmpegVerificationError,
    MediaProbeError,
    ValidationError,
)

from xenon.core.conversion_output_validation import (
    validate_conversion_output,
)

from xenon.engines.ffmpeg_capability_discovery import (
    FFmpegCapabilityDiscovery,
)
from xenon.engines.ffmpeg_command import (
    FFmpegCommandBuilder,
)
from xenon.engines.ffmpeg_output_formats import (
    resolve_output_format,
)
from xenon.engines.ffmpeg_process import (
    FFmpegProcessRunner,
)
from xenon.engines.ffmpeg_progress import (
    FFmpegProgress,
)
from xenon.tools.ffmpeg_locator import FFmpegLocator
from xenon.tools.output_transaction import OutputTransaction

from xenon.core.media import MediaInfo


class FFmpegEngine:
    """Performs transactional media conversions."""

    def __init__(
            self,
            locator: FFmpegLocator,
    ) -> None:
        self._locator = locator

        self._discovery = FFmpegCapabilityDiscovery(
            locator
        )

        self._probe_engine = FFprobeEngine(
            locator
        )

        self._command_builder = FFmpegCommandBuilder()

        self._process_runner = FFmpegProcessRunner()

    def convert(
        self,
        request: ConversionRequest,
        *,
        duration: float | None = None,
        is_cancelled: Callable[[], bool] | None = None,
        on_progress: Callable[[float], None] | None = None,
    ) -> ConversionResult:
        """Validate, execute and verify a media conversion."""

        started_at = monotonic()

        self._check_cancellation(is_cancelled)

        validate_conversion_request(request)

        request = replace(
            request,
            container=resolve_output_format(request),
        )

        installation = self._locator.locate()

        self._check_cancellation(is_cancelled)

        if installation is None:
            raise FFmpegNotFoundError(
                "FFmpeg is not available."
            )

        capabilities = self._discovery.discover_executable(
            installation.ffmpeg_path,
            is_cancelled=is_cancelled,
        )

        request = validate_conversion_execution(
            request,
            capabilities,
        )

        self._check_cancellation(is_cancelled)

        media = self._probe_engine.probe_executable(
            installation.ffprobe_path,
            request.input_path,
            is_cancelled=is_cancelled,
        )

        self._check_cancellation(is_cancelled)

        validate_conversion_media(
            request,
            media,
        )

        if duration is None:
            duration = media.format.duration

        last_percentage = -1.0

        def report_progress(
            progress: FFmpegProgress,
        ) -> None:
            nonlocal last_percentage

            if on_progress is None:
                return

            percentage = progress.percentage(duration)

            if percentage is None:
                return

            if percentage <= last_percentage:
                return

            last_percentage = percentage

            on_progress(percentage)

        with OutputTransaction(request) as output:
            command = self._command_builder.build(
                installation.ffmpeg_path,
                output.execution_request,
            )

            command[1:1] = [
                "-progress",
                "pipe:1",
                "-nostats",
                "-loglevel",
                "error",
            ]

            self._process_runner.run(
                command,
                is_cancelled=is_cancelled,
                on_progress=report_progress,
            )

            self._check_cancellation(is_cancelled)

            output_size = self._verify_output(
                installation.ffprobe_path,
                output.temporary_path,
                request,
                media,
                is_cancelled=is_cancelled,
            )

            self._check_cancellation(is_cancelled)

            destination = output.commit()

        return ConversionResult(
            input_path=request.input_path,
            output_path=destination,
            output_size=output_size,
            elapsed_time=monotonic() - started_at,
        )

    @staticmethod
    def _check_cancellation(
        is_cancelled: Callable[[], bool] | None,
    ) -> None:
        if is_cancelled is not None and is_cancelled():
            raise OperationCancelledError(
                "Media conversion was cancelled."
            )

    def _verify_output(
        self,
        executable: Path,
        path: Path,
        request: ConversionRequest,
        source: MediaInfo,
        *,
        is_cancelled: Callable[[], bool] | None = None,
    ) -> int:
        """Inspect staged output before allowing it to commit."""

        self._check_cancellation(is_cancelled)

        try:
            if path.is_symlink() or not path.is_file():
                raise FFmpegVerificationError(
                    "FFmpeg did not produce a regular output file."
                )

            output_size = path.stat().st_size

        except OSError as error:
            raise FFmpegVerificationError(
                "Unable to access the generated output file."
            ) from error

        if output_size <= 0:
            raise FFmpegVerificationError(
                "FFmpeg produced an empty output file."
            )

        try:
            output = self._probe_engine.probe_executable(
                executable,
                path,
                is_cancelled=is_cancelled,
            )

        except (MediaProbeError, ValidationError) as error:
            raise FFmpegVerificationError(
                f"Unable to inspect generated output: {error}"
            ) from error

        self._check_cancellation(is_cancelled)

        validate_conversion_output(
            request,
            source,
            output,
        )

        return output_size