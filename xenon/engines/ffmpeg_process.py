"""Execution and monitoring of FFmpeg subprocesses."""

import subprocess

from collections import deque
from collections.abc import Callable
from queue import Empty, Queue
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


class FFmpegProcessRunner:
    """Runs FFmpeg and consumes its progress output."""

    POLL_INTERVAL = 0.1
    ERROR_HISTORY_LIMIT = 100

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
            process = subprocess.Popen(
                command,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                encoding="utf-8",
                errors="replace",
                creationflags=subprocess.CREATE_NO_WINDOW,
            )

        except OSError as error:
            raise FFmpegExecutionError(
                f"Unable to execute FFmpeg: {error}"
            ) from error

        progress_queue: Queue[str] = Queue()

        errors: deque[str] = deque(
            maxlen=self.ERROR_HISTORY_LIMIT
        )

        parser = FFmpegProgressParser()

        readers: list[Thread] = []

        try:
            assert process.stdout is not None
            assert process.stderr is not None

            stdout_reader = Thread(
                target=self._read_stdout,
                args=(process.stdout, progress_queue),
                name="ffmpeg-stdout",
            )

            stderr_reader = Thread(
                target=self._read_stderr,
                args=(process.stderr, errors),
                name="ffmpeg-stderr",
            )

            for reader in (stdout_reader, stderr_reader):
                reader.start()
                readers.append(reader)

            while True:
                self._check_cancellation(is_cancelled)

                try:
                    line = progress_queue.get(
                        timeout=self.POLL_INTERVAL
                    )

                except Empty:
                    if process.poll() is not None:
                        break

                    continue

                self._dispatch_progress(
                    parser,
                    line,
                    on_progress,
                )

            return_code = process.wait()

            for reader in readers:
                reader.join()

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

                raise FFmpegExecutionError(
                    message
                    or f"FFmpeg exited with code {return_code}."
                )

        finally:
            if process.poll() is None:
                try:
                    process.kill()

                except ProcessLookupError:
                    pass

            process.wait()

            for reader in readers:
                reader.join()

            if process.stdout is not None:
                process.stdout.close()

            if process.stderr is not None:
                process.stderr.close()

    @staticmethod
    def _read_stdout(
        stream: TextIO,
        output: Queue[str],
    ) -> None:
        for line in stream:
            output.put(line)

    @staticmethod
    def _read_stderr(
        stream: TextIO,
        output: deque[str],
    ) -> None:
        for line in stream:
            output.append(line.rstrip())

    @staticmethod
    def _dispatch_progress(
        parser: FFmpegProgressParser,
        line: str,
        callback: Callable[[FFmpegProgress], None] | None,
    ) -> None:
        progress = parser.feed(line)

        if progress is not None and callback is not None:
            callback(progress)

    @staticmethod
    def _check_cancellation(
        is_cancelled: Callable[[], bool] | None,
    ) -> None:
        if is_cancelled is not None and is_cancelled():
            raise OperationCancelledError(
                "FFmpeg execution was cancelled."
            )