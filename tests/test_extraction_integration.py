"""Native integration tests for managed metadata execution."""

import json
import sys
import time
from threading import enumerate as enumerate_threads

import pytest

from xenon.core.errors import (
    FFprobeExecutionError,
    OperationCancelledError,
    YtDlpExecutionError,
    YtDlpExtractionError,
)
from xenon.engines.ffprobe import FFprobeEngine
from xenon.engines.ytdlp import YtDlpEngine

TIMEOUT = 10


@pytest.fixture(params=[
    (FFprobeEngine, FFprobeExecutionError, FFprobeExecutionError),
    (YtDlpEngine, YtDlpExecutionError, YtDlpExtractionError),
], ids=["ffprobe", "ytdlp"])
def execution(request):
    engine, startup_error, exit_error = request.param
    return engine._execute, startup_error, exit_error


def command(source, *args):
    return [sys.executable, "-u", "-c", source, *args]


def assert_no_readers():
    assert not {
        "managed-capture-stdout", "managed-capture-stderr"
    }.intersection(t.name for t in enumerate_threads())


@pytest.mark.parametrize("source, expected", [
    ("print('metadata')", "metadata\n"),
    ("import sys; print('metadata'); print('warning', file=sys.stderr)", "metadata\n"),
    ("import sys; sys.stdout.buffer.write('日本語 — Café'.encode('utf-8'))", "日本語 — Café"),
    ("import sys; sys.stdout.write('no newline')", "no newline"),
    ("import sys; sys.stdout.buffer.write(bytes([255]))", "\ufffd"),
])
def test_native_output(execution, source, expected):
    execute, _, _ = execution
    assert execute(command(source), is_cancelled=None) == expected
    assert_no_readers()


def test_native_json(execution):
    execute, _, _ = execution
    data = {"id": "example", "duration": 120.5}
    assert json.loads(execute(command(f"print({json.dumps(data)!r})"), is_cancelled=None)) == data


def test_native_large_output(execution):
    execute, _, _ = execution
    source = "import sys\nfor _ in range(256):\n sys.stdout.write('a'*8192)\n sys.stderr.write('b'*8192)"
    assert execute(command(source), is_cancelled=None) == "a" * (256 * 8192)
    assert_no_readers()


def test_native_missing_executable(execution, tmp_path):
    execute, startup_error, _ = execution
    with pytest.raises(startup_error):
        execute([str(tmp_path / "missing.exe")], is_cancelled=None)


@pytest.mark.parametrize("stderr, message", [
    ("Expected extraction failure", "Expected extraction failure"),
    ("", "exited with code 7"),
])
def test_native_nonzero_exit(execution, stderr, message):
    execute, _, exit_error = execution
    with pytest.raises(exit_error, match=message):
        execute(command(f"import sys; sys.stderr.write({stderr!r}); raise SystemExit(7)"), is_cancelled=None)
    assert_no_readers()


def test_native_pre_cancelled(execution):
    execute, _, _ = execution
    with pytest.raises(OperationCancelledError):
        execute(["missing.exe"], is_cancelled=lambda: True)


def test_native_cancelled(execution):
    execute, _, _ = execution
    started = time.monotonic()
    with pytest.raises(OperationCancelledError):
        execute(command("import time; time.sleep(30)"),
                is_cancelled=lambda: time.monotonic() - started >= 0.2)
    assert time.monotonic() - started < TIMEOUT
    assert_no_readers()


@pytest.mark.parametrize("fail", [False, True])
def test_native_parent_exit_with_descendant(execution, fail):
    execute, _, exit_error = execution
    source = """
import subprocess
import sys
subprocess.Popen([sys.executable, "-u", "-c", "import time; time.sleep(30)"])
print("metadata")
"""
    started = time.monotonic()
    if fail:
        source += "\nprint('Extraction failed', file=sys.stderr)\nraise SystemExit(7)"
        with pytest.raises(exit_error, match="Extraction failed"):
            execute(command(source), is_cancelled=None)
    else:
        assert execute(command(source), is_cancelled=None) == "metadata\n"
    assert time.monotonic() - started < TIMEOUT
    assert_no_readers()


@pytest.mark.parametrize("callback_fails", [False, True])
def test_native_cancel_with_descendant(execution, tmp_path, callback_fails):
    execute, _, _ = execution
    ready = tmp_path / "ready"
    source = """
import subprocess
import sys
import time
from pathlib import Path
subprocess.Popen([sys.executable, "-u", "-c", "import time; time.sleep(30)"])
Path(sys.argv[1]).touch()
time.sleep(30)
"""
    started = time.monotonic()

    def cancelled():
        if ready.exists():
            if callback_fails:
                raise RuntimeError("Cancellation callback failed")
            return True
        return time.monotonic() - started >= TIMEOUT

    expected = RuntimeError if callback_fails else OperationCancelledError
    with pytest.raises(expected):
        execute(command(source, str(ready)), is_cancelled=cancelled)
    assert ready.exists()
    assert time.monotonic() - started < TIMEOUT
    assert_no_readers()
