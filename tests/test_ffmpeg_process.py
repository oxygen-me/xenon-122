"""Tests for FFmpeg subprocess management."""

import subprocess
import sys

from threading import Event, get_ident
from time import monotonic

import pytest

from xenon.core.errors import (
    FFmpegExecutionError,
    OperationCancelledError,
)
from xenon.engines.ffmpeg_process import (
    FFmpegProcessRunner,
)


def command(source):
    return [
        sys.executable,
        "-u",
        "-c",
        source,
    ]


@pytest.fixture
def runner():
    return FFmpegProcessRunner()


def test_successful_process(runner):
    runner.run(command("pass"))


def test_progress_callback(runner):
    records = []

    runner.run(
        command(
            "print('frame=100');"
            "print('out_time_us=5000000');"
            "print('progress=end')"
        ),
        on_progress=records.append,
    )

    assert len(records) == 1
    assert records[0].frame == 100
    assert records[0].output_time == 5
    assert records[0].ended


def test_multiple_progress_records(runner):
    records = []

    runner.run(
        command(
            "print('frame=10');"
            "print('progress=continue');"
            "print('frame=20');"
            "print('progress=end')"
        ),
        on_progress=records.append,
    )

    assert [record.frame for record in records] == [
        10,
        20,
    ]


def test_callback_thread(runner):
    calling_thread = get_ident()
    callback_threads = []

    runner.run(
        command("print('progress=end')"),
        on_progress=lambda _: callback_threads.append(
            get_ident()
        ),
    )

    assert callback_threads == [calling_thread]


def test_process_failure(runner):
    with pytest.raises(
        FFmpegExecutionError,
        match="Conversion failed",
    ):
        runner.run(
            command(
                "import sys;"
                "print('Conversion failed', file=sys.stderr);"
                "sys.exit(1)"
            )
        )


def test_failure_without_stderr(runner):
    with pytest.raises(
        FFmpegExecutionError,
        match="exited with code 2",
    ):
        runner.run(
            command("import sys; sys.exit(2)")
        )


def test_executable_failure(runner, monkeypatch):
    def fail(*args, **kwargs):
        raise FileNotFoundError("Missing executable")

    monkeypatch.setattr(
        subprocess,
        "Popen",
        fail,
    )

    with pytest.raises(
        FFmpegExecutionError,
        match="Missing executable",
    ):
        runner.run(["missing.exe"])


def test_cancel_before_execution(runner):
    with pytest.raises(OperationCancelledError):
        runner.run(
            command("pass"),
            is_cancelled=lambda: True,
        )


def test_cancel_running_process(runner):
    cancelled = Event()
    started_at = monotonic()

    with pytest.raises(OperationCancelledError):
        runner.run(
            command(
                "import time;"
                "print('progress=continue');"
                "time.sleep(10)"
            ),
            is_cancelled=cancelled.is_set,
            on_progress=lambda _: cancelled.set(),
        )

    assert monotonic() - started_at < 5


def test_large_stderr_output(runner):
    runner.run(
        command(
            "import sys;"
            "sys.stderr.write('x' * 1000000)"
        )
    )


def test_error_history_is_bounded(runner):
    with pytest.raises(FFmpegExecutionError) as error:
        runner.run(
            command(
                "import sys;"
                "[print(i, file=sys.stderr) "
                "for i in range(200)];"
                "sys.exit(1)"
            )
        )

    lines = str(error.value).splitlines()

    assert len(lines) == runner.ERROR_HISTORY_LIMIT
    assert lines[0] == "100"
    assert lines[-1] == "199"


def test_callback_failure_stops_process(runner):
    def fail(_):
        raise RuntimeError("Callback failed")

    started_at = monotonic()

    with pytest.raises(
        RuntimeError,
        match="Callback failed",
    ):
        runner.run(
            command(
                "import time;"
                "print('progress=continue');"
                "time.sleep(10)"
            ),
            on_progress=fail,
        )

    assert monotonic() - started_at < 5