"""Managed subprocess execution with captured output."""

import math
import subprocess
import time

from collections.abc import Callable
from queue import Empty, Queue
from threading import Thread
from typing import TextIO

from xenon.core.errors import OperationCancelledError
from xenon.tools.managed_process import ManagedProcess
from xenon.tools.process_cleanup import cleanup_process, join_reader
from xenon.tools.output_limits import read_reporting_errors


POLL_INTERVAL = 0.1
CAPTURE_CHARACTER_LIMIT = 16 * 1024 * 1024


def run_managed(
    command: list[str],
    *,
    timeout: float | None = None,
    is_cancelled: Callable[[], bool] | None = None,
) -> subprocess.CompletedProcess[str]:
    """Execute a managed process and capture its output."""

    if timeout is not None:
        if not math.isfinite(timeout) or timeout < 0:
            raise ValueError(
                "The execution timeout must be finite "
                "and nonnegative."
            )

    _check_cancellation(is_cancelled)

    deadline = (
        None
        if timeout is None
        else time.monotonic() + timeout
    )

    process = ManagedProcess(command)

    readers: list[Thread] = []

    failed = True

    try:
        stdout: list[str] = []
        stderr: list[str] = []

        reader_errors: Queue[Exception] = Queue()

        assert process.stdout is not None
        assert process.stderr is not None

        stdout_reader = Thread(
            target=read_reporting_errors,
            args=(
                _read_stream,
                process.stdout,
                reader_errors,
                stdout,
                reader_errors,
            ),
            daemon=True,
            name="managed-capture-stdout",
        )

        stderr_reader = Thread(
            target=read_reporting_errors,
            args=(
                _read_stream,
                process.stderr,
                reader_errors,
                stderr,
                reader_errors,
            ),
            daemon=True,
            name="managed-capture-stderr",
        )

        for reader in (
            stdout_reader,
            stderr_reader,
        ):
            reader.start()
            readers.append(reader)

        while True:
            _check_cancellation(is_cancelled)
            _check_reader_errors(reader_errors)

            return_code = process.poll()

            if return_code is not None:
                break

            wait_timeout = POLL_INTERVAL

            if deadline is not None:
                remaining = deadline - time.monotonic()

                if remaining <= 0:
                    raise subprocess.TimeoutExpired(
                        command,
                        timeout,
                    )

                wait_timeout = min(
                    wait_timeout,
                    remaining,
                )

            try:
                process.wait(
                    timeout=wait_timeout
                )

            except subprocess.TimeoutExpired:
                continue

        process.terminate_tree()

        for reader in readers:
            join_reader(reader)

        _check_cancellation(is_cancelled)
        _check_reader_errors(reader_errors)

        result = subprocess.CompletedProcess(
            args=list(command),
            returncode=return_code,
            stdout="".join(stdout),
            stderr="".join(stderr),
        )

        failed = False

        return result

    finally:
        cleanup_process(
            process,
            readers,
            preserve_exception=failed,
        )


def _read_stream(
    stream: TextIO,
    output: list[str],
    reader_errors: Queue[Exception],
) -> None:
    """Consume a redirected output stream."""

    size = 0
    try:
        while True:
            chunk = stream.read(8192)

            if not chunk:
                break

            size += len(chunk)
            if size > CAPTURE_CHARACTER_LIMIT:
                raise OSError(f"Captured output exceeded {CAPTURE_CHARACTER_LIMIT} characters.")
            output.append(chunk)

    except Exception as error:
        reader_errors.put(error)


def _check_reader_errors(
    reader_errors: Queue[Exception],
) -> None:
    """Propagate failures encountered by output readers."""

    try:
        error = reader_errors.get_nowait()

    except Empty:
        return

    raise OSError(
        f"Unable to read subprocess output: {error}"
    ) from error


def _check_cancellation(
    is_cancelled: Callable[[], bool] | None,
) -> None:
    """Raise when subprocess execution is cancelled."""

    if is_cancelled is not None and is_cancelled():
        raise OperationCancelledError(
            "Subprocess execution was cancelled."
        )