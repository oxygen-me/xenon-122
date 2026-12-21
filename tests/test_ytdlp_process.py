"""Tests for yt-dlp subprocess management."""

import json
import subprocess
import sys

from collections import deque
from queue import Queue
from threading import Event, Lock, get_ident
from time import monotonic

import pytest

from xenon.core.errors import (
    OperationCancelledError,
    YtDlpExecutionError,
)
from xenon.engines.ytdlp_command import (
    DOWNLOAD_PROGRESS_PREFIX,
)
from xenon.engines.ytdlp_process import (
    YtDlpProcessRunner,
)


@pytest.fixture
def runner():
    return YtDlpProcessRunner()


def command(source):
    return [
        sys.executable,
        "-u",
        "-c",
        source,
    ]


def record(**values):
    return (
        DOWNLOAD_PROGRESS_PREFIX
        + json.dumps(
            {
                "status": "downloading",
                **values,
            }
        )
    )


def test_successful_process(runner):
    runner.run(command("pass"))


def test_progress_callback(runner):
    records = []

    line = record(
        downloaded_bytes=500,
        total_bytes=1000,
    )

    runner.run(
        command(f"print({line!r})"),
        on_progress=records.append,
    )

    assert len(records) == 1
    assert records[0].downloaded_bytes == 500
    assert records[0].percentage() == 50


def test_stderr_progress_callback(runner):
    records = []

    line = record(downloaded_bytes=500)

    runner.run(
        command(
            "import sys;"
            f"print({line!r}, file=sys.stderr)"
        ),
        on_progress=records.append,
    )

    assert len(records) == 1
    assert records[0].downloaded_bytes == 500


def test_progress_from_both_streams(runner):
    records = []

    first = record(downloaded_bytes=100)
    second = record(downloaded_bytes=200)

    runner.run(
        command(
            "import sys;"
            f"print({first!r});"
            f"print({second!r}, file=sys.stderr)"
        ),
        on_progress=records.append,
    )

    assert sorted(
        item.downloaded_bytes
        for item in records
    ) == [100, 200]


def test_multiple_progress_records(runner):
    records = []

    first = record(downloaded_bytes=100)
    second = record(downloaded_bytes=200)
    third = record(
        downloaded_bytes=300,
        status="finished",
    )

    runner.run(
        command(
            f"print({first!r});"
            f"print({second!r});"
            f"print({third!r})"
        ),
        on_progress=records.append,
    )

    assert [
        item.downloaded_bytes
        for item in records
    ] == [100, 200, 300]

    assert records[-1].ended


def test_callback_thread(runner):
    calling_thread = get_ident()
    callback_threads = []

    line = record()

    runner.run(
        command(f"print({line!r})"),
        on_progress=lambda _: callback_threads.append(
            get_ident()
        ),
    )

    assert callback_threads == [
        calling_thread
    ]


def test_no_progress_callback(runner):
    line = record()

    runner.run(
        command(f"print({line!r})")
    )


def test_unrelated_output_ignored(runner):
    records = []

    runner.run(
        command(
            "import sys;"
            "print('ordinary output');"
            "print('warning', file=sys.stderr)"
        ),
        on_progress=records.append,
    )

    assert records == []


def test_malformed_progress_ignored(runner):
    records = []

    invalid = (
        DOWNLOAD_PROGRESS_PREFIX + "{"
    )

    valid = record(downloaded_bytes=100)

    runner.run(
        command(
            f"print({invalid!r});"
            f"print({valid!r})"
        ),
        on_progress=records.append,
    )

    assert len(records) == 1
    assert records[0].downloaded_bytes == 100


def test_process_failure(runner):
    with pytest.raises(
        YtDlpExecutionError,
        match="Download failed",
    ):
        runner.run(
            command(
                "import sys;"
                "print('Download failed', file=sys.stderr);"
                "sys.exit(1)"
            )
        )


@pytest.mark.parametrize(
    "return_code",
    [1, 2, 5, 10],
)
def test_failure_without_stderr(
    runner,
    return_code,
):
    with pytest.raises(
        YtDlpExecutionError,
        match=f"exited with code {return_code}",
    ):
        runner.run(
            command(
                f"import sys; sys.exit({return_code})"
            )
        )


def test_progress_excluded_from_error_history(
    runner,
):
    line = record()

    with pytest.raises(
        YtDlpExecutionError
    ) as error:
        runner.run(
            command(
                "import sys;"
                f"print({line!r}, file=sys.stderr);"
                "print('Download failed', file=sys.stderr);"
                "sys.exit(1)"
            )
        )

    assert str(error.value) == "Download failed"


def test_stdout_excluded_from_error_history(
    runner,
):
    with pytest.raises(
        YtDlpExecutionError
    ) as error:
        runner.run(
            command(
                "import sys;"
                "print('ordinary output');"
                "sys.exit(1)"
            )
        )

    assert str(error.value) == (
        "yt-dlp exited with code 1."
    )


def test_executable_failure(
    runner,
    monkeypatch,
):
    def fail(*args, **kwargs):
        raise FileNotFoundError(
            "Missing executable"
        )

    monkeypatch.setattr(
        "xenon.engines.ytdlp_process.ManagedProcess",
        fail,
    )

    with pytest.raises(
        YtDlpExecutionError,
        match="Missing executable",
    ):
        runner.run(["missing.exe"])


def test_cancel_before_execution(
    runner,
    monkeypatch,
):
    def unexpected(*args, **kwargs):
        pytest.fail(
            "Subprocess should not be started."
        )

    monkeypatch.setattr(
        "xenon.engines.ytdlp_process.ManagedProcess",
        unexpected,
    )

    with pytest.raises(
        OperationCancelledError
    ):
        runner.run(
            command("pass"),
            is_cancelled=lambda: True,
        )


def test_cancel_running_process(runner):
    cancelled = Event()
    started_at = monotonic()

    line = record()

    with pytest.raises(
        OperationCancelledError
    ):
        runner.run(
            command(
                "import time;"
                f"print({line!r});"
                "time.sleep(10)"
            ),
            is_cancelled=cancelled.is_set,
            on_progress=lambda _: cancelled.set(),
        )

    assert monotonic() - started_at < 5


def test_cancel_after_finished_record(runner):
    cancelled = Event()

    line = record(status="finished")

    with pytest.raises(
        OperationCancelledError
    ):
        runner.run(
            command(f"print({line!r})"),
            is_cancelled=cancelled.is_set,
            on_progress=lambda _: cancelled.set(),
        )


def test_callback_failure_stops_process(runner):
    def fail(_):
        raise RuntimeError("Callback failed")

    started_at = monotonic()

    line = record()

    with pytest.raises(
        RuntimeError,
        match="Callback failed",
    ):
        runner.run(
            command(
                "import time;"
                f"print({line!r});"
                "time.sleep(10)"
            ),
            on_progress=fail,
        )

    assert monotonic() - started_at < 5


def test_large_stdout_output(runner):
    runner.run(
        command(
            "import sys;"
            "sys.stdout.write('x' * 1000000)"
        )
    )


def test_large_stderr_output(runner):
    runner.run(
        command(
            "import sys;"
            "sys.stderr.write('x' * 1000000)"
        )
    )


def test_large_output_on_both_streams(runner):
    runner.run(
        command(
            "import sys;"
            "sys.stdout.write('x' * 1000000);"
            "sys.stderr.write('y' * 1000000)"
        )
    )


def test_error_history_is_bounded(runner):
    with pytest.raises(
        YtDlpExecutionError
    ) as error:
        runner.run(
            command(
                "import sys;"
                "[print(i, file=sys.stderr) "
                "for i in range(200)];"
                "sys.exit(1)"
            )
        )

    lines = str(error.value).splitlines()

    assert len(lines) == (
        runner.ERROR_HISTORY_LIMIT
    )

    assert lines[0] == "100"
    assert lines[-1] == "199"


def test_error_line_length_is_bounded(runner):
    with pytest.raises(
        YtDlpExecutionError
    ) as error:
        runner.run(
            command(
                "import sys;"
                "print('x' * 100000, file=sys.stderr);"
                "sys.exit(1)"
            )
        )

    assert len(str(error.value)) == (
        runner.ERROR_LINE_LIMIT
    )


def test_unicode_error_output(runner):
    message = "Download failed: 動画"

    with pytest.raises(
        YtDlpExecutionError
    ) as error:
        runner.run(
            command(
                "import sys;"
                "sys.stderr.reconfigure(encoding='utf-8');"
                f"print({message!r}, file=sys.stderr);"
                "sys.exit(1)"
            )
        )

    assert str(error.value) == message


def test_finished_record_does_not_override_failure(
    runner,
):
    line = record(status="finished")

    with pytest.raises(
        YtDlpExecutionError
    ):
        runner.run(
            command(
                "import sys;"
                f"print({line!r});"
                "sys.exit(1)"
            )
        )


def test_success_without_finished_record(runner):
    line = record(
        downloaded_bytes=50,
        total_bytes=100,
    )

    runner.run(
        command(f"print({line!r})")
    )


def test_runner_can_be_reused(runner):
    first = []
    second = []

    first_line = record(downloaded_bytes=100)
    second_line = record(downloaded_bytes=200)

    runner.run(
        command(f"print({first_line!r})"),
        on_progress=first.append,
    )

    runner.run(
        command(f"print({second_line!r})"),
        on_progress=second.append,
    )

    assert len(first) == 1
    assert len(second) == 1
    assert first[0].downloaded_bytes == 100
    assert second[0].downloaded_bytes == 200


def test_progress_queue_discards_oldest(runner):
    output = Queue(maxsize=2)

    runner._enqueue_progress(output, "first")
    runner._enqueue_progress(output, "second")
    runner._enqueue_progress(output, "third")

    assert output.qsize() == 2
    assert output.get_nowait() == "second"
    assert output.get_nowait() == "third"


def test_progress_queue_preserves_recent_records(
    runner,
):
    output = Queue(
        maxsize=runner.PROGRESS_QUEUE_LIMIT
    )

    for index in range(1000):
        runner._enqueue_progress(
            output,
            str(index),
        )

    assert output.qsize() == (
        runner.PROGRESS_QUEUE_LIMIT
    )

    assert output.get_nowait() == str(
        1000 - runner.PROGRESS_QUEUE_LIMIT
    )


def test_empty_reader_error_queue(runner):
    runner._check_reader_errors(Queue())


def test_reader_error_propagation(runner):
    errors = Queue()

    original = OSError("Reader failed")

    errors.put(original)

    with pytest.raises(
        YtDlpExecutionError,
        match="Reader failed",
    ) as error:
        runner._check_reader_errors(errors)

    assert error.value.__cause__ is original


def test_reader_failure_is_captured(runner):
    class BrokenStream:
        def readline(self, size):
            raise OSError("Broken stream")

    progress = Queue()
    reader_errors = Queue()
    errors = deque()

    runner._read_stream(
        BrokenStream(),
        progress,
        reader_errors,
        errors,
        Lock(),
        capture_errors=True,
    )

    error = reader_errors.get_nowait()

    assert isinstance(error, OSError)
    assert str(error) == "Broken stream"


@pytest.mark.parametrize(
    "capture_errors",
    [True, False],
)
def test_reader_routes_progress(
    runner,
    capture_errors,
):
    from io import StringIO

    line = record(downloaded_bytes=100)

    progress = Queue()
    reader_errors = Queue()
    errors = deque()

    runner._read_stream(
        StringIO(line + "\n"),
        progress,
        reader_errors,
        errors,
        Lock(),
        capture_errors=capture_errors,
    )

    assert progress.get_nowait() == line
    assert reader_errors.empty()
    assert not errors


@pytest.mark.parametrize(
    "capture_errors",
    [True, False],
)
def test_reader_routes_diagnostics(
    runner,
    capture_errors,
):
    from io import StringIO

    progress = Queue()
    reader_errors = Queue()
    errors = deque()

    runner._read_stream(
        StringIO("diagnostic message\n"),
        progress,
        reader_errors,
        errors,
        Lock(),
        capture_errors=capture_errors,
    )

    assert progress.empty()
    assert reader_errors.empty()

    assert list(errors) == (
        ["diagnostic message"]
        if capture_errors
        else []
    )


def test_reader_ignores_empty_lines(runner):
    from io import StringIO

    progress = Queue()
    reader_errors = Queue()
    errors = deque()

    runner._read_stream(
        StringIO("\n\r\n   \n"),
        progress,
        reader_errors,
        errors,
        Lock(),
        capture_errors=True,
    )

    assert progress.empty()
    assert reader_errors.empty()
    assert not errors


def test_reader_failure_stops_process(
    runner,
    monkeypatch,
):
    def fail(
        stream,
        progress_queue,
        reader_errors,
        errors,
        output_lock,
        *,
        capture_errors,
    ):
        reader_errors.put(
            OSError("Simulated reader failure")
        )

    monkeypatch.setattr(
        runner,
        "_read_stream",
        fail,
    )

    started_at = monotonic()

    with pytest.raises(
        YtDlpExecutionError,
        match="Simulated reader failure",
    ):
        runner.run(
            command(
                "import time; time.sleep(10)"
            )
        )

    assert monotonic() - started_at < 5