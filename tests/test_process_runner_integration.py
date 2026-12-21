"""Native process runner lifecycle integration tests."""

import subprocess
import sys
import time

from pathlib import Path
from threading import enumerate as enumerate_threads

import pytest

from xenon.core.errors import (
    OperationCancelledError,
)
from xenon.engines.ffmpeg_process import (
    FFmpegProcessRunner,
)
from xenon.engines.ytdlp_process import (
    YtDlpProcessRunner,
)


TIMEOUT = 10


@pytest.fixture(
    params=[
        FFmpegProcessRunner,
        YtDlpProcessRunner,
    ],
    ids=[
        "ffmpeg",
        "ytdlp",
    ],
)
def runner(request):
    return request.param()


def python_command(source, *arguments):
    return [
        sys.executable,
        "-u",
        "-c",
        source,
        *arguments,
    ]


def assert_no_reader_threads():
    names = {
        thread.name
        for thread in enumerate_threads()
    }

    assert not names.intersection(
        {
            "ffmpeg-stdout",
            "ffmpeg-stderr",
            "ytdlp-stdout",
            "ytdlp-stderr",
        }
    )


def test_runner_parent_exit_with_descendant(
    runner,
):
    source = """
import subprocess
import sys

subprocess.Popen(
    [
        sys.executable,
        "-u",
        "-c",
        "import time; time.sleep(30)",
    ]
)
"""

    started = time.monotonic()

    runner.run(
        python_command(source)
    )

    assert time.monotonic() - started < TIMEOUT

    assert_no_reader_threads()


def test_runner_cancellation_with_descendant(
    runner,
    tmp_path,
):
    ready = tmp_path / "ready"

    source = """
import subprocess
import sys
import time
from pathlib import Path

subprocess.Popen(
    [
        sys.executable,
        "-u",
        "-c",
        "import time; time.sleep(30)",
    ]
)

Path(sys.argv[1]).touch()

time.sleep(30)
"""

    started = time.monotonic()

    def cancelled():
        return (
            ready.exists()
            or time.monotonic() - started > TIMEOUT
        )

    with pytest.raises(OperationCancelledError):
        runner.run(
            python_command(
                source,
                str(ready),
            ),
            is_cancelled=cancelled,
        )

    assert ready.exists()

    assert time.monotonic() - started < TIMEOUT

    assert_no_reader_threads()


def test_runner_failure_with_descendant(runner):
    source = """
import subprocess
import sys

subprocess.Popen(
    [
        sys.executable,
        "-u",
        "-c",
        "import time; time.sleep(30)",
    ]
)

print(
    "Expected execution failure",
    file=sys.stderr,
)

raise SystemExit(7)
"""

    from xenon.core.errors import (
        FFmpegExecutionError,
        YtDlpExecutionError,
    )

    exception_type = (
        FFmpegExecutionError
        if isinstance(
            runner,
            FFmpegProcessRunner,
        )
        else YtDlpExecutionError
    )

    started = time.monotonic()

    with pytest.raises(
        exception_type,
        match="Expected execution failure",
    ):
        runner.run(
            python_command(source)
        )

    assert time.monotonic() - started < TIMEOUT

    assert_no_reader_threads()


def test_runner_callback_failure_with_descendant(
    runner,
):
    if isinstance(
        runner,
        FFmpegProcessRunner,
    ):
        progress = (
            "frame=1\n"
            "out_time_us=1000000\n"
            "progress=continue"
        )

    else:
        progress = (
            'xenon-progress:'
            '{"status":"downloading",'
            '"downloaded_bytes":50,'
            '"total_bytes":100}'
        )

    source = f"""
import subprocess
import sys
import time

subprocess.Popen(
    [
        sys.executable,
        "-u",
        "-c",
        "import time; time.sleep(30)",
    ]
)

print({progress!r}, flush=True)

time.sleep(30)
"""

    def report(value):
        raise RuntimeError(
            "Callback failed"
        )

    started = time.monotonic()

    with pytest.raises(
        RuntimeError,
        match="Callback failed",
    ):
        runner.run(
            python_command(source),
            on_progress=report,
        )

    assert time.monotonic() - started < TIMEOUT

    assert_no_reader_threads()