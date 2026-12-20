"""FFmpeg media conversion engine."""

from collections.abc import Callable
from dataclasses import replace
from time import monotonic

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
from xenon.core.errors import (
    FFmpegNotFoundError,
    OperationCancelledError,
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
        """Convert media and commit the resulting file."""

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
                "No valid FFmpeg installation was found."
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

            output_size = output.temporary_path.stat().st_size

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