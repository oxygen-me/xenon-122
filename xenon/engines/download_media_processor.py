"""Media processing and verification for staged downloads."""

from collections.abc import Callable
from pathlib import Path

from xenon.core.download_output_validation import (
    validate_download_output,
    validate_download_source,
)
from xenon.core.download_selection import DownloadPlan
from xenon.core.errors import (
    MediaProbeError,
    OperationCancelledError,
    ValidationError,
    YtDlpVerificationError,
)
from xenon.core.media import MediaInfo
from xenon.core.remote_media import RemoteFormat
from xenon.engines.ffmpeg_process import (
    FFmpegProcessRunner,
)
from xenon.engines.ffmpeg_progress import FFmpegProgress
from xenon.engines.ffmpeg_stream_copy import (
    FFmpegStreamCopyCommandBuilder,
)
from xenon.engines.ffprobe import FFprobeEngine
from xenon.tools.ffmpeg_locator import FFmpegLocator


class DownloadMediaProcessor:
    """Processes downloaded sources without committing them."""

    def __init__(
        self,
        locator: FFmpegLocator,
    ) -> None:
        self._probe_engine = FFprobeEngine(locator)

        self._command_builder = (
            FFmpegStreamCopyCommandBuilder()
        )

        self._process_runner = FFmpegProcessRunner()

    def verify_source(
        self,
        executable: Path,
        path: Path,
        selected: RemoteFormat,
        *,
        is_cancelled: Callable[[], bool] | None = None,
    ) -> MediaInfo:
        """Inspect and verify a downloaded source."""

        self._check_cancellation(is_cancelled)

        self._file_size(path)

        media = self._probe(
            executable,
            path,
            is_cancelled=is_cancelled,
        )

        validate_download_source(
            selected,
            media,
        )

        self._check_cancellation(is_cancelled)

        return media

    def stream_copy(
        self,
        executable: Path,
        plan: DownloadPlan,
        sources: tuple[Path, ...],
        output_path: Path,
        *,
        is_cancelled: Callable[[], bool] | None = None,
        on_progress: Callable[[FFmpegProgress], None] | None = None,
    ) -> None:
        """Merge or remux previously verified sources."""

        self._check_cancellation(is_cancelled)

        command = self._command_builder.build(
            executable,
            plan,
            sources,
            output_path,
        )

        for source in sources:
            self._file_size(source)

        self._check_cancellation(is_cancelled)

        self._process_runner.run(
            command,
            is_cancelled=is_cancelled,
            on_progress=on_progress,
        )

        self._check_cancellation(is_cancelled)

    def verify_output(
        self,
        executable: Path,
        path: Path,
        plan: DownloadPlan,
        *,
        is_cancelled: Callable[[], bool] | None = None,
    ) -> int:
        """Verify final staged output and return its size."""

        self._check_cancellation(is_cancelled)

        output_size = self._file_size(path)

        media = self._probe(
            executable,
            path,
            is_cancelled=is_cancelled,
        )

        validate_download_output(
            plan,
            media,
        )

        self._check_cancellation(is_cancelled)

        return output_size

    def _probe(
        self,
        executable: Path,
        path: Path,
        *,
        is_cancelled: Callable[[], bool] | None = None,
    ) -> MediaInfo:
        try:
            media = self._probe_engine.probe_executable(
                executable,
                path,
                is_cancelled=is_cancelled,
            )

        except (MediaProbeError, ValidationError) as error:
            raise YtDlpVerificationError(
                f"Unable to inspect downloaded media: {error}"
            ) from error

        self._check_cancellation(is_cancelled)

        return media

    @staticmethod
    def _file_size(path: Path) -> int:
        try:
            if path.is_symlink() or not path.is_file():
                raise YtDlpVerificationError(
                    "Downloaded media is missing or invalid."
                )

            size = path.stat().st_size

        except OSError as error:
            raise YtDlpVerificationError(
                "Unable to access downloaded media."
            ) from error

        if size <= 0:
            raise YtDlpVerificationError(
                "Downloaded media is empty."
            )

        return size

    @staticmethod
    def _check_cancellation(
        is_cancelled: Callable[[], bool] | None,
    ) -> None:
        if is_cancelled is not None and is_cancelled():
            raise OperationCancelledError(
                "Download media processing was cancelled."
            )