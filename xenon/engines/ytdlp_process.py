"""Execution and monitoring of yt-dlp subprocesses."""

from xenon.tools.managed_process import ManagedProcess
from xenon.tools.process_cleanup import cleanup_process, join_reader
from xenon.tools.output_limits import bounded_lines, read_reporting_errors

from collections import deque
from collections.abc import Callable
from queue import Empty, Full, Queue
from threading import Lock, Thread
from typing import TextIO

from xenon.core.errors import (
    OperationCancelledError,
    YtDlpExecutionError,
)
from xenon.engines.ytdlp_command import (
    DOWNLOAD_PROGRESS_PREFIX,
)
from xenon.engines.ytdlp_progress import (
    YtDlpProgress,
    YtDlpProgressParser,
)


class YtDlpProcessRunner:
    """Runs yt-dlp and consumes its progress output."""

    POLL_INTERVAL = 0.1
    ERROR_HISTORY_LIMIT = 100
    ERROR_LINE_LIMIT = 4096
    PROGRESS_QUEUE_LIMIT = 256
    PROGRESS_LINE_LIMIT = 16384

    def run(
            self,
            command: list[str],
            *,
            is_cancelled: Callable[[], bool] | None = None,
            on_progress: Callable[[YtDlpProgress], None] | None = None,
    ) -> None:
        """Execute yt-dlp until completion or cancellation."""

        self._check_cancellation(is_cancelled)

        try:
            process = ManagedProcess(command)

        except OSError as error:
            raise YtDlpExecutionError(
                f"Unable to execute yt-dlp: {error}"
            ) from error

        readers: list[Thread] = []

        failed = True

        try:
            progress_queue: Queue[str] = Queue(
                maxsize=self.PROGRESS_QUEUE_LIMIT
            )

            reader_errors: Queue[Exception] = Queue()

            errors: deque[str] = deque(
                maxlen=self.ERROR_HISTORY_LIMIT
            )

            output_lock = Lock()

            parser = YtDlpProgressParser()

            assert process.stdout is not None
            assert process.stderr is not None

            stdout_reader = Thread(
                target=read_reporting_errors,
                args=(
                    self._read_stream,
                    process.stdout,
                    reader_errors,
                    progress_queue,
                    reader_errors,
                    errors,
                    output_lock,
                ),
                kwargs={"capture_errors": False},
                daemon=True,
                name="ytdlp-stdout",
            )

            stderr_reader = Thread(
                target=read_reporting_errors,
                args=(
                    self._read_stream,
                    process.stderr,
                    reader_errors,
                    progress_queue,
                    reader_errors,
                    errors,
                    output_lock,
                ),
                kwargs={"capture_errors": True},
                daemon=True,
                name="ytdlp-stderr",
            )

            for reader in (
                    stdout_reader,
                    stderr_reader,
            ):
                reader.start()
                readers.append(reader)

            while True:
                self._check_cancellation(is_cancelled)

                self._check_reader_errors(
                    reader_errors
                )

                if process.poll() is not None:
                    break

                try:
                    line = progress_queue.get(
                        timeout=self.POLL_INTERVAL
                    )

                except Empty:
                    continue

                self._dispatch_progress(
                    parser,
                    line,
                    on_progress,
                )

            return_code = process.wait(timeout=3.0)

            process.terminate_tree()

            for reader in readers:
                join_reader(reader)

            self._check_cancellation(is_cancelled)

            self._check_reader_errors(
                reader_errors
            )

            while True:
                self._check_cancellation(is_cancelled)

                try:
                    line = progress_queue.get_nowait()

                except Empty:
                    break

                self._dispatch_progress(
                    parser,
                    line,
                    on_progress,
                )

            self._check_cancellation(is_cancelled)

            if return_code != 0:
                message = "\n".join(errors).strip()

                raise YtDlpExecutionError(
                    message
                    or (
                        "yt-dlp exited with code "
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

    def _read_stream(
        self,
        stream: TextIO,
        progress_queue: Queue[str],
        reader_errors: Queue[Exception],
        errors: deque[str],
        output_lock: Lock,
        *,
        capture_errors: bool,
    ) -> None:
        """Consume a subprocess output stream."""

        try:
            for line, truncated in bounded_lines(stream, self.PROGRESS_LINE_LIMIT):
                line = line.strip()

                if not line:
                    continue

                if line.startswith(
                    DOWNLOAD_PROGRESS_PREFIX
                ):
                    if truncated:
                        continue
                    with output_lock:
                        self._enqueue_progress(
                            progress_queue,
                            line,
                        )

                elif capture_errors:
                    with output_lock:
                        errors.append(
                            line[:self.ERROR_LINE_LIMIT]
                        )

        except Exception as error:
            reader_errors.put(error)

    @staticmethod
    def _enqueue_progress(
        output: Queue[str],
        line: str,
    ) -> None:
        """Retain recent progress without blocking readers."""

        try:
            output.put_nowait(line)

        except Full:
            try:
                output.get_nowait()

            except Empty:
                pass

            output.put_nowait(line)

    @staticmethod
    def _check_reader_errors(
        errors: Queue[Exception],
    ) -> None:
        try:
            error = errors.get_nowait()

        except Empty:
            return

        raise YtDlpExecutionError(
            f"Unable to read yt-dlp output: {error}"
        ) from error

    @staticmethod
    def _dispatch_progress(
        parser: YtDlpProgressParser,
        line: str,
        callback: Callable[[YtDlpProgress], None] | None,
    ) -> None:
        if callback is None:
            return

        progress = parser.feed(line)

        if progress is not None:
            callback(progress)

    @staticmethod
    def _check_cancellation(
        is_cancelled: Callable[[], bool] | None,
    ) -> None:
        if is_cancelled is not None and is_cancelled():
            raise OperationCancelledError(
                "yt-dlp execution was cancelled."
            )