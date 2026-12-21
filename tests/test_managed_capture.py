"""Unit tests for managed subprocess output capture."""

import io
import subprocess

from queue import Queue
from unittest.mock import Mock

import pytest

from xenon.core.errors import OperationCancelledError
from xenon.tools.managed_capture import (
    _check_cancellation,
    _check_reader_errors,
    _read_stream,
    run_managed,
)


@pytest.fixture
def process(monkeypatch):
    process = Mock()

    process.stdout = io.StringIO(
        "standard output\n"
    )

    process.stderr = io.StringIO(
        "standard error\n"
    )

    process.poll.return_value = 0
    process.wait.return_value = 0

    factory = Mock(return_value=process)

    monkeypatch.setattr(
        "xenon.tools.managed_capture.ManagedProcess",
        factory,
    )

    return process, factory


def test_capture_result(process):
    _, factory = process

    command = [
        "example.exe",
        "--version",
    ]

    result = run_managed(command)

    assert isinstance(
        result,
        subprocess.CompletedProcess,
    )

    assert result.args == command
    assert result.returncode == 0
    assert result.stdout == "standard output\n"
    assert result.stderr == "standard error\n"

    factory.assert_called_once_with(command)


def test_result_command_is_copied(process):
    command = ["example.exe"]

    result = run_managed(command)

    command.append("additional")

    assert result.args == ["example.exe"]


@pytest.mark.parametrize(
    "returncode",
    [0, 1, 2, 7, 255, 259],
)
def test_returncode(process, returncode):
    native, _ = process

    native.poll.return_value = returncode
    native.wait.return_value = returncode

    result = run_managed(
        ["example.exe"]
    )

    assert result.returncode == returncode


def test_empty_output(process):
    native, _ = process

    native.stdout = io.StringIO("")
    native.stderr = io.StringIO("")

    result = run_managed(
        ["example.exe"]
    )

    assert result.stdout == ""
    assert result.stderr == ""


def test_output_preserved(process):
    native, _ = process

    native.stdout = io.StringIO(
        "  first\n\nsecond\n  "
    )

    result = run_managed(
        ["example.exe"]
    )

    assert result.stdout == (
        "  first\n\nsecond\n  "
    )


def test_cleanup_after_success(process):
    native, _ = process

    run_managed(
        ["example.exe"]
    )

    native.terminate_tree.assert_called()
    native.wait.assert_called()
    native.close.assert_called_once_with()


def test_cleanup_after_nonzero_exit(process):
    native, _ = process

    native.poll.return_value = 1
    native.wait.return_value = 1

    result = run_managed(
        ["example.exe"]
    )

    assert result.returncode == 1

    native.close.assert_called_once_with()


def test_startup_failure(process):
    _, factory = process

    factory.side_effect = OSError(
        "Executable unavailable"
    )

    with pytest.raises(
        OSError,
        match="Executable unavailable",
    ):
        run_managed(
            ["example.exe"]
        )


@pytest.mark.parametrize(
    "timeout",
    [
        -1,
        -0.1,
        float("nan"),
        float("inf"),
        float("-inf"),
    ],
)
def test_invalid_timeout(process, timeout):
    _, factory = process

    with pytest.raises(ValueError):
        run_managed(
            ["example.exe"],
            timeout=timeout,
        )

    factory.assert_not_called()


def test_cancel_before_start(process):
    _, factory = process

    with pytest.raises(OperationCancelledError):
        run_managed(
            ["example.exe"],
            is_cancelled=lambda: True,
        )

    factory.assert_not_called()


def test_cancel_during_execution(process):
    native, _ = process

    native.poll.return_value = None

    cancelled = Mock(
        side_effect=[
            False,
            True,
        ]
    )

    with pytest.raises(OperationCancelledError):
        run_managed(
            ["example.exe"],
            is_cancelled=cancelled,
        )

    native.terminate_tree.assert_called()
    native.close.assert_called_once_with()


def test_cancel_after_completion(process):
    native, _ = process

    cancelled = Mock(
        side_effect=[
            False,
            False,
            True,
        ]
    )

    with pytest.raises(OperationCancelledError):
        run_managed(
            ["example.exe"],
            is_cancelled=cancelled,
        )

    native.close.assert_called_once_with()


def test_poll_until_completion(process):
    native, _ = process

    native.poll.side_effect = [
        None,
        None,
        0,
    ]

    result = run_managed(
        ["example.exe"]
    )

    assert result.returncode == 0

    assert native.poll.call_count == 3


def test_wait_timeout_is_retried(process):
    native, _ = process

    native.poll.side_effect = [
        None,
        0,
    ]

    native.wait.side_effect = [
        subprocess.TimeoutExpired(
            "example.exe",
            0.1,
        ),
        0,
    ]

    result = run_managed(
        ["example.exe"]
    )

    assert result.returncode == 0


def test_execution_timeout(process):
    native, _ = process

    native.poll.return_value = None

    with pytest.raises(
        subprocess.TimeoutExpired
    ):
        run_managed(
            ["example.exe"],
            timeout=0,
        )

    native.terminate_tree.assert_called()
    native.close.assert_called_once_with()


def test_reader_failure(process):
    native, _ = process

    native.stdout = Mock()

    native.stdout.read.side_effect = OSError(
        "Pipe read failed"
    )

    with pytest.raises(
        OSError,
        match="Pipe read failed",
    ):
        run_managed(
            ["example.exe"]
        )

    native.close.assert_called_once_with()


def test_cleanup_preserves_cancellation(process):
    native, _ = process

    native.close.side_effect = OSError(
        "Close failed"
    )

    cancelled = Mock(
        side_effect=[
            False,
            True,
        ]
    )

    with pytest.raises(OperationCancelledError):
        run_managed(
            ["example.exe"],
            is_cancelled=cancelled,
        )


def test_cleanup_failure_after_success(process):
    native, _ = process

    native.close.side_effect = OSError(
        "Close failed"
    )

    with pytest.raises(
        OSError,
        match="Close failed",
    ):
        run_managed(
            ["example.exe"]
        )


def test_read_stream():
    output = []
    errors = Queue()

    _read_stream(
        io.StringIO("example output"),
        output,
        errors,
    )

    assert "".join(output) == "example output"
    assert errors.empty()


def test_read_stream_large_output():
    content = "x" * 100_000

    output = []
    errors = Queue()

    _read_stream(
        io.StringIO(content),
        output,
        errors,
    )

    assert "".join(output) == content
    assert len(output) > 1
    assert errors.empty()


def test_read_stream_failure():
    stream = Mock()

    error = OSError(
        "Unable to read"
    )

    stream.read.side_effect = error

    output = []
    errors = Queue()

    _read_stream(
        stream,
        output,
        errors,
    )

    assert errors.get_nowait() is error


def test_check_empty_reader_errors():
    _check_reader_errors(
        Queue()
    )


def test_check_reader_errors():
    errors = Queue()

    original = ValueError(
        "Reader failed"
    )

    errors.put(original)

    with pytest.raises(
        OSError,
        match="Reader failed",
    ) as captured:
        _check_reader_errors(errors)

    assert captured.value.__cause__ is original


def test_no_cancellation_callback():
    _check_cancellation(None)


def test_false_cancellation_callback():
    _check_cancellation(
        lambda: False
    )


def test_true_cancellation_callback():
    with pytest.raises(OperationCancelledError):
        _check_cancellation(
            lambda: True
        )