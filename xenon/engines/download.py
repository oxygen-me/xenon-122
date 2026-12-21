"""Transactional remote media download engine."""

from collections.abc import Callable
from pathlib import Path
from time import monotonic

from xenon.core.download import (
    DownloadRequest,
    DownloadResult,
)
from xenon.core.download_execution_validation import (
    validate_download_destination,
)
from xenon.core.download_selection import (
    resolve_download_plan,
    validate_download_capabilities,
)
from xenon.core.download_validation import (
    validate_download_request,
)
from xenon.core.errors import (
    FFmpegNotFoundError,
    OperationCancelledError,
    YtDlpNotFoundError,
)
from xenon.engines.download_media_processor import (
    DownloadMediaProcessor,
)
from xenon.engines.ffmpeg_capability_discovery import (
    FFmpegCapabilityDiscovery,
)
from xenon.engines.ffmpeg_progress import (
    FFmpegProgress,
)
from xenon.engines.ytdlp import YtDlpEngine
from xenon.engines.ytdlp_command import (
    YtDlpCommandBuilder,
)
from xenon.engines.ytdlp_process import (
    YtDlpProcessRunner,
)
from xenon.engines.ytdlp_progress import (
    YtDlpProgress,
)
from xenon.tools.download_output_transaction import (
    DownloadOutputTransaction,
)
from xenon.tools.ffmpeg_locator import FFmpegLocator
from xenon.tools.ytdlp_locator import YtDlpLocator


class DownloadEngine:
    """Performs transactional remote media downloads."""

    def __init__(
        self,
        ytdlp_locator: YtDlpLocator,
        ffmpeg_locator: FFmpegLocator,
    ) -> None:
        self._ytdlp_locator = ytdlp_locator
        self._ffmpeg_locator = ffmpeg_locator

        self._extraction_engine = YtDlpEngine(
            ytdlp_locator
        )

        self._discovery = FFmpegCapabilityDiscovery(
            ffmpeg_locator
        )

        self._command_builder = YtDlpCommandBuilder()
        self._process_runner = YtDlpProcessRunner()

        self._media_processor = DownloadMediaProcessor(
            ffmpeg_locator
        )

    def download(
        self,
        request: DownloadRequest,
        *,
        is_cancelled: Callable[[], bool] | None = None,
        on_progress: Callable[[float], None] | None = None,
    ) -> DownloadResult:
        """Download, process, verify and commit remote media."""

        started_at = monotonic()

        self._check_cancellation(is_cancelled)

        validate_download_request(request)

        transaction = DownloadOutputTransaction(
            request
        )

        validate_download_destination(
            transaction.destination,
            overwrite=request.overwrite,
        )

        last_percentage = -1.0

        def report_progress(
            percentage: float,
        ) -> None:
            nonlocal last_percentage

            if on_progress is None:
                return

            percentage = max(
                0.0,
                min(99.0, percentage),
            )

            if percentage <= last_percentage:
                return

            last_percentage = percentage

            on_progress(percentage)

        report_progress(0.0)

        self._check_cancellation(is_cancelled)

        ytdlp = self._ytdlp_locator.locate()

        self._check_cancellation(is_cancelled)

        if ytdlp is None:
            raise YtDlpNotFoundError(
                "yt-dlp is not available."
            )

        ffmpeg = self._ffmpeg_locator.locate()

        self._check_cancellation(is_cancelled)

        if ffmpeg is None:
            raise FFmpegNotFoundError(
                "FFmpeg and FFprobe are required "
                "for download execution."
            )

        media = self._extraction_engine.extract_executable(
            ytdlp.executable_path,
            request.url,
            is_cancelled=is_cancelled,
        )

        self._check_cancellation(is_cancelled)

        plan = resolve_download_plan(
            request,
            media,
        )

        capabilities = None

        if plan.requires_ffmpeg:
            capabilities = (
                self._discovery.discover_executable(
                    ffmpeg.ffmpeg_path,
                    is_cancelled=is_cancelled,
                )
            )

        self._check_cancellation(is_cancelled)

        validate_download_capabilities(
            plan,
            capabilities,
        )

        report_progress(5.0)

        self._check_cancellation(is_cancelled)

        download_end = (
            85.0
            if plan.requires_ffmpeg
            else 95.0
        )

        source_count = len(plan.formats)

        source_span = (
            download_end - 5.0
        ) / source_count

        with transaction as output:
            sources: list[Path] = []

            for index, selected in enumerate(
                plan.formats
            ):
                if plan.requires_ffmpeg:
                    source = output.source_path(
                        index,
                        selected.extension or "media",
                    )

                else:
                    source = output.temporary_path

                sources.append(source)

            for index, (selected, source) in enumerate(
                zip(plan.formats, sources, strict=True)
            ):
                self._check_cancellation(is_cancelled)

                source_start = (
                    5.0 + index * source_span
                )

                def report_download_progress(
                    progress: YtDlpProgress,
                ) -> None:
                    percentage = progress.percentage()

                    if percentage is None:
                        return

                    report_progress(
                        source_start
                        + source_span * percentage / 100
                    )

                command = self._command_builder.build(
                    ytdlp.executable_path,
                    request.url,
                    selected.format_id,
                    source,
                    ffmpeg_path=ffmpeg.ffmpeg_path,
                )

                self._process_runner.run(
                    command,
                    is_cancelled=is_cancelled,
                    on_progress=(
                        report_download_progress
                        if on_progress is not None
                        else None
                    ),
                )

                self._check_cancellation(is_cancelled)

                self._media_processor.verify_source(
                    ffmpeg.ffprobe_path,
                    source,
                    selected,
                    is_cancelled=is_cancelled,
                )

                self._check_cancellation(is_cancelled)

                report_progress(
                    source_start + source_span
                )

            if plan.requires_ffmpeg:
                self._check_cancellation(is_cancelled)

                def report_processing_progress(
                    progress: FFmpegProgress,
                ) -> None:
                    percentage = progress.percentage(
                        media.duration
                    )

                    if percentage is None:
                        return

                    report_progress(
                        85.0 + percentage / 10
                    )

                self._media_processor.stream_copy(
                    ffmpeg.ffmpeg_path,
                    plan,
                    tuple(sources),
                    output.temporary_path,
                    is_cancelled=is_cancelled,
                    on_progress=(
                        report_processing_progress
                        if on_progress is not None
                        else None
                    ),
                )

                self._check_cancellation(is_cancelled)

            report_progress(95.0)

            self._check_cancellation(is_cancelled)

            output_size = (
                self._media_processor.verify_output(
                    ffmpeg.ffprobe_path,
                    output.temporary_path,
                    plan,
                    is_cancelled=is_cancelled,
                )
            )

            self._check_cancellation(is_cancelled)

            report_progress(99.0)

            self._check_cancellation(is_cancelled)

            destination = output.commit()

        return DownloadResult(
            url=request.url,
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
                "Media download was cancelled."
            )