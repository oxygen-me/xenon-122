"""Execution and monitoring of FFmpeg subprocesses."""

from collections import deque
from collections.abc import Callable
from queue import Empty, Full, Queue
from threading import Thread
from typing import TextIO

from xenon.core.errors import (
    FFmpegExecutionError,
    OperationCancelledError,
)
from xenon.engines.ffmpeg_progress import (
    FFmpegProgress,
    FFmpegProgressParser,
)
from xenon.tools.managed_process import ManagedProcess
from xenon.tools.process_cleanup import cleanup_process, join_reader
from xenon.tools.output_limits import bounded_lines, read_reporting_errors


class FFmpegProcessRunner:
    """Runs FFmpeg and consumes its progress output."""

    POLL_INTERVAL = 0.1
    ERROR_HISTORY_LIMIT = 100
    ERROR_LINE_LIMIT = 4096
    PROGRESS_QUEUE_LIMIT = 256

    def run(
        self,
        command: list[str],
        *,
        is_cancelled: Callable[[], bool] | None = None,
        on_progress: Callable[[FFmpegProgress], None] | None = None,
    ) -> None:
        """Execute FFmpeg until completion or cancellation."""

        self._check_cancellation(is_cancelled)

        try:
            process = ManagedProcess(command)

        except OSError as error:
            raise FFmpegExecutionError(
                f"Unable to execute FFmpeg: {error}"
            ) from error

        readers: list[Thread] = []

        failed = True

        try:
            progress_queue: Queue[FFmpegProgress] = Queue(maxsize=self.PROGRESS_QUEUE_LIMIT)
            reader_errors: Queue[Exception] = Queue()

            errors: deque[str] = deque(
                maxlen=self.ERROR_HISTORY_LIMIT
            )


            assert process.stdout is not None
            assert process.stderr is not None

            stdout_reader = Thread(
                target=read_reporting_errors,
                args=(
                    self._read_stdout,
                    process.stdout,
                    reader_errors,
                    progress_queue,
                ),
                daemon=True,
                name="ffmpeg-stdout",
            )

            stderr_reader = Thread(
                target=read_reporting_errors,
                args=(
                    self._read_stderr,
                    process.stderr,
                    reader_errors,
                    errors,
                ),
                daemon=True,
                name="ffmpeg-stderr",
            )

            for reader in (
                stdout_reader,
                stderr_reader,
            ):
                reader.start()
                readers.append(reader)

            while True:
                self._check_cancellation(is_cancelled)

                self._check_reader_errors(reader_errors)

                if process.poll() is not None:
                    break

                try:
                    line = progress_queue.get(
                        timeout=self.POLL_INTERVAL
                    )

                except Empty:
                    continue

                if on_progress is not None:
                    on_progress(line)

            return_code = process.wait(timeout=3.0)

            process.terminate_tree()

            for reader in readers:
                join_reader(reader)

            self._check_reader_errors(reader_errors)

            while True:
                self._check_cancellation(is_cancelled)

                try:
                    line = progress_queue.get_nowait()

                except Empty:
                    break

                if on_progress is not None:
                    on_progress(line)

            self._check_cancellation(is_cancelled)

            if return_code != 0:
                message = "\n".join(errors).strip()

                raise FFmpegExecutionError(
                    message
                    or (
                        "FFmpeg exited with code "
                        f"{return_code}."
                    )
                )

            failed = False

        finally:
            cleanup_process(
                process,
                readers,
                preserve_exception=failed,
            )

    def _read_stdout(self, stream: TextIO, output: Queue[FFmpegProgress]) -> None:
        parser = FFmpegProgressParser()
        for line, truncated in bounded_lines(stream, self.ERROR_LINE_LIMIT):
            if truncated:
                parser = FFmpegProgressParser()
                continue
            progress = parser.feed(line)
            if progress is not None:
                try:
                    output.put_nowait(progress)
                except Full:
                    try:
                        output.get_nowait()
                    except Empty:
                        pass
                    output.put_nowait(progress)

    def _read_stderr(self, stream: TextIO, output: deque[str]) -> None:
        for line, _ in bounded_lines(stream, self.ERROR_LINE_LIMIT):
            output.append(line.rstrip())

    @staticmethod
    def _check_reader_errors(errors: Queue[Exception]) -> None:
        try:
            error = errors.get_nowait()
        except Empty:
            return
        raise FFmpegExecutionError(f"Unable to read FFmpeg output: {error}") from error

    @staticmethod
    def _check_cancellation(
        is_cancelled: Callable[[], bool] | None,
    ) -> None:
        if is_cancelled is not None and is_cancelled():
            raise OperationCancelledError(
                "FFmpeg execution was cancelled."
            )