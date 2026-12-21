"""Unit tests for managed Windows processes."""

import ctypes
import subprocess

from unittest.mock import Mock

import pytest

from xenon.tools import managed_process
from xenon.tools.managed_process import ManagedProcess


@pytest.fixture
def process(monkeypatch):
    monkeypatch.setattr(
        ManagedProcess,
        "_start",
        lambda self: None,
    )

    return ManagedProcess(
        ["example.exe"]
    )


@pytest.fixture
def kernel32(monkeypatch):
    api = Mock()

    api.WaitForSingleObject.return_value = 0
    api.GetExitCodeProcess.return_value = 1
    api.CloseHandle.return_value = 1

    monkeypatch.setattr(
        managed_process,
        "_kernel32",
        api,
    )

    return api


@pytest.mark.parametrize(
    "command",
    [
        None,
        "",
        "example.exe",
        (),
        [],
        [""],
        [None],
        [123],
        ["example.exe", None],
        ["example.exe", "invalid\0argument"],
    ],
)
def test_invalid_command(command):
    with pytest.raises(ValueError):
        ManagedProcess(command)


def test_command_is_copied(monkeypatch):
    monkeypatch.setattr(
        ManagedProcess,
        "_start",
        lambda self: None,
    )

    command = [
        "example.exe",
        "argument",
    ]

    process = ManagedProcess(command)

    command.append("additional")

    assert process._command == [
        "example.exe",
        "argument",
    ]


def test_initial_state(process):
    assert process.returncode is None
    assert not process.closed
    assert process.stdout is None
    assert process.stderr is None


def test_pid_before_start(process):
    with pytest.raises(RuntimeError):
        _ = process.pid


def test_pid(process):
    process._pid = 1234

    assert process.pid == 1234


def test_wait_without_handle(process):
    with pytest.raises(RuntimeError):
        process.wait()


def test_wait_for_completion(process, kernel32):
    process._process_handle = 100

    def get_exit_code(handle, pointer):
        pointer._obj.value = 7
        return 1

    kernel32.GetExitCodeProcess.side_effect = (
        get_exit_code
    )

    assert process.wait() == 7
    assert process.returncode == 7

    kernel32.WaitForSingleObject.assert_called_once_with(
        100,
        managed_process._INFINITE,
    )


def test_cached_returncode(process, kernel32):
    process._returncode = 3

    assert process.wait() == 3
    assert process.poll() == 3

    kernel32.WaitForSingleObject.assert_not_called()


@pytest.mark.parametrize(
    ("timeout", "milliseconds"),
    [
        (0, 0),
        (-1, 0),
        (0.0001, 1),
        (0.1, 100),
        (1, 1000),
        (5, 5000),
    ],
)
def test_wait_timeout_conversion(
    process,
    kernel32,
    timeout,
    milliseconds,
):
    process._process_handle = 100

    process.wait(timeout=timeout)

    kernel32.WaitForSingleObject.assert_called_once_with(
        100,
        milliseconds,
    )


@pytest.mark.parametrize(
    "timeout",
    [
        float("nan"),
        float("inf"),
        float("-inf"),
    ],
)
def test_invalid_timeout(
    process,
    kernel32,
    timeout,
):
    process._process_handle = 100

    with pytest.raises(ValueError):
        process.wait(timeout=timeout)

    kernel32.WaitForSingleObject.assert_not_called()


def test_wait_timeout(process, kernel32):
    process._process_handle = 100

    kernel32.WaitForSingleObject.return_value = (
        managed_process._WAIT_TIMEOUT
    )

    with pytest.raises(subprocess.TimeoutExpired):
        process.wait(timeout=0.1)

    assert process.returncode is None


def test_poll_running_process(process, kernel32):
    process._process_handle = 100

    kernel32.WaitForSingleObject.return_value = (
        managed_process._WAIT_TIMEOUT
    )

    assert process.poll() is None


def test_wait_failure(process, kernel32):
    process._process_handle = 100

    kernel32.WaitForSingleObject.return_value = (
        0xFFFFFFFF
    )

    ctypes.set_last_error(6)

    with pytest.raises(OSError):
        process.wait()


def test_exit_code_failure(process, kernel32):
    process._process_handle = 100

    kernel32.GetExitCodeProcess.return_value = 0

    ctypes.set_last_error(6)

    with pytest.raises(OSError):
        process.wait()


def test_terminate_tree(process):
    process._job = Mock()
    process._job.closed = False

    process.terminate_tree()

    process._job.terminate.assert_called_once_with()


def test_terminate_closed_job(process):
    process._job = Mock()
    process._job.closed = True

    process.terminate_tree()

    process._job.terminate.assert_not_called()


def test_terminate_without_job(process):
    process.terminate_tree()


def test_close_resources(process, kernel32):
    process._job = Mock()
    process._process_handle = 100

    process.stdout = Mock()
    process.stderr = Mock()

    process.close()

    process._job.close.assert_called_once_with()

    kernel32.CloseHandle.assert_called_once_with(
        100
    )

    process.stdout.close.assert_called_once_with()
    process.stderr.close.assert_called_once_with()

    assert process.closed
    assert process._process_handle is None


def test_close_is_idempotent(process):
    process._job = Mock()

    process.close()
    process.close()

    process._job.close.assert_called_once_with()


def test_context_management(process):
    with process as active:
        assert active is process
        assert not active.closed

    assert process.closed


def test_closed_context_rejected(process):
    process.close()

    with pytest.raises(RuntimeError):
        with process:
            pass


def test_context_cleanup_on_exception(process):
    with pytest.raises(ValueError):
        with process:
            raise ValueError("Operation failed")

    assert process.closed


def test_native_structure_layout():
    if ctypes.sizeof(ctypes.c_void_p) == 8:
        assert ctypes.sizeof(
            managed_process._StartupInfo
        ) == 104

        assert ctypes.sizeof(
            managed_process._StartupInfoEx
        ) == 112

        assert ctypes.sizeof(
            managed_process._ProcessInformation
        ) == 24


def test_close_retries_only_failed_resources(process, kernel32):
    process._job = Mock()
    process._process_handle = 100
    process.stdout = Mock()
    process.stderr = Mock()
    original = OSError("stdout closure failed")
    process.stdout.close.side_effect = [original, None]

    with pytest.raises(OSError) as raised:
        process.close()

    assert raised.value is original
    assert not process.closed
    assert process._process_handle is None
    process.stderr.close.assert_called_once_with()
    process.close()
    assert process.closed
    process._job.close.assert_called_once_with()
    process.stderr.close.assert_called_once_with()
    kernel32.CloseHandle.assert_called_once_with(100)


def test_termination_failure_attempts_job_close(process):
    process._job = Mock()
    process._job.closed = False
    original = OSError("Termination failed")
    process._job.terminate.side_effect = original
    with pytest.raises(OSError) as raised:
        process.terminate_tree()
    assert raised.value is original
    process._job.close.assert_called_once_with()


def test_close_wait_is_bounded(process, kernel32):
    process._process_handle = 100
    kernel32.WaitForSingleObject.return_value = 258
    with pytest.raises(subprocess.TimeoutExpired):
        process.close()
    kernel32.WaitForSingleObject.assert_called_once_with(100, 3000)
    assert not process.closed
    assert process._process_handle == 100
    kernel32.CloseHandle.assert_not_called()


def test_context_preserves_execution_failure(process):
    process._job = Mock()
    process._job.close.side_effect = OSError("Close failed")
    original = ValueError("Execution failed")
    with pytest.raises(ValueError) as raised:
        with process:
            raise original
    assert raised.value is original
