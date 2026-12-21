"""Tests for Windows Job Object ownership."""

import ctypes
import logging

from unittest.mock import Mock

import pytest

from xenon.tools import windows_job
from xenon.tools.windows_job import WindowsJob


@pytest.fixture
def kernel32(monkeypatch):
    api = Mock()

    api.CreateJobObjectW.return_value = 100
    api.SetInformationJobObject.return_value = 1
    api.AssignProcessToJobObject.return_value = 1
    api.TerminateJobObject.return_value = 1
    api.CloseHandle.return_value = 1

    monkeypatch.setattr(
        windows_job,
        "_kernel32",
        api,
    )

    return api


def test_create_job(kernel32):
    with WindowsJob() as job:
        assert job.handle == 100
        assert not job.closed

    kernel32.CreateJobObjectW.assert_called_once_with(
        None,
        None,
    )


def test_job_is_configured(kernel32):
    with WindowsJob():
        kernel32.SetInformationJobObject.assert_called_once()

        arguments = (
            kernel32.SetInformationJobObject.call_args.args
        )

        assert arguments[0] == 100

        assert arguments[1] == (
            windows_job.JOB_OBJECT_EXTENDED_LIMIT_INFORMATION
        )

        assert arguments[3] == ctypes.sizeof(
            windows_job._ExtendedLimitInformation
        )


def test_kill_on_close_enabled(kernel32):
    def configure(handle, category, pointer, size):
        information = ctypes.cast(
            pointer,
            ctypes.POINTER(
                windows_job._ExtendedLimitInformation
            ),
        ).contents

        assert (
            information.BasicLimitInformation.LimitFlags
            == windows_job.JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        )

        return 1

    kernel32.SetInformationJobObject.side_effect = (
        configure
    )

    with WindowsJob():
        pass


def test_creation_failure(kernel32):
    kernel32.CreateJobObjectW.return_value = None

    ctypes.set_last_error(5)

    with pytest.raises(OSError):
        WindowsJob()

    kernel32.SetInformationJobObject.assert_not_called()
    kernel32.CloseHandle.assert_not_called()


def test_configuration_failure(kernel32):
    kernel32.SetInformationJobObject.return_value = 0

    ctypes.set_last_error(5)

    with pytest.raises(OSError):
        WindowsJob()

    kernel32.CloseHandle.assert_called_once_with(100)


def test_assign_process(kernel32):
    with WindowsJob() as job:
        job.assign(200)

    kernel32.AssignProcessToJobObject.assert_called_once_with(
        100,
        200,
    )


def test_assignment_failure(kernel32):
    kernel32.AssignProcessToJobObject.return_value = 0

    ctypes.set_last_error(5)

    with WindowsJob() as job:
        with pytest.raises(OSError):
            job.assign(200)

    kernel32.CloseHandle.assert_called_once_with(100)


def test_terminate_job(kernel32):
    with WindowsJob() as job:
        job.terminate()

    kernel32.TerminateJobObject.assert_called_once_with(
        100,
        1,
    )


@pytest.mark.parametrize(
    "exit_code",
    [0, 1, 2, 255],
)
def test_custom_exit_code(kernel32, exit_code):
    with WindowsJob() as job:
        job.terminate(exit_code)

    kernel32.TerminateJobObject.assert_called_once_with(
        100,
        exit_code,
    )


def test_termination_failure(kernel32):
    kernel32.TerminateJobObject.return_value = 0

    ctypes.set_last_error(5)

    with WindowsJob() as job:
        with pytest.raises(OSError):
            job.terminate()


def test_close_job(kernel32):
    job = WindowsJob()

    job.close()

    assert job.closed

    kernel32.CloseHandle.assert_called_once_with(100)


def test_close_is_idempotent(kernel32):
    job = WindowsJob()

    job.close()
    job.close()
    job.close()

    kernel32.CloseHandle.assert_called_once_with(100)


def test_close_failure(kernel32):
    job = WindowsJob()

    kernel32.CloseHandle.return_value = 0

    ctypes.set_last_error(6)

    with pytest.raises(OSError):
        job.close()

    assert not job.closed
    assert job.handle == 100

    kernel32.CloseHandle.return_value = 1

    job.close()

    assert job.closed


def test_closed_handle_rejected(kernel32):
    job = WindowsJob()
    job.close()

    with pytest.raises(RuntimeError):
        _ = job.handle


def test_closed_assignment_rejected(kernel32):
    job = WindowsJob()
    job.close()

    with pytest.raises(RuntimeError):
        job.assign(200)

    kernel32.AssignProcessToJobObject.assert_not_called()


def test_closed_termination_rejected(kernel32):
    job = WindowsJob()
    job.close()

    with pytest.raises(RuntimeError):
        job.terminate()

    kernel32.TerminateJobObject.assert_not_called()


def test_closed_context_rejected(kernel32):
    job = WindowsJob()
    job.close()

    with pytest.raises(RuntimeError):
        with job:
            pass


def test_context_closes_job(kernel32):
    with WindowsJob() as job:
        assert not job.closed

    assert job.closed


def test_context_closes_on_exception(kernel32):
    with pytest.raises(
        ValueError,
        match="Operation failed",
    ):
        with WindowsJob():
            raise ValueError("Operation failed")

    kernel32.CloseHandle.assert_called_once_with(100)


def test_independent_jobs(kernel32):
    kernel32.CreateJobObjectW.side_effect = [
        100,
        200,
    ]

    with WindowsJob() as first:
        with WindowsJob() as second:
            assert first.handle != second.handle

            first.terminate()

            assert not second.closed

            kernel32.TerminateJobObject.assert_called_once_with(
                100,
                1,
            )

        assert second.closed
        assert not first.closed

    assert first.closed


def test_native_job_creation():
    with WindowsJob() as job:
        assert job.handle > 0
        assert not job.closed

    assert job.closed


def test_native_empty_job_termination():
    with WindowsJob() as job:
        job.terminate()


def test_native_independent_jobs():
    with WindowsJob() as first:
        with WindowsJob() as second:
            assert first.handle != second.handle

            first.close()

            assert first.closed
            assert not second.closed


def test_native_repeated_creation():
    for _ in range(50):
        with WindowsJob() as job:
            assert not job.closed

        assert job.closed


def test_native_structure_layout():
    if ctypes.sizeof(ctypes.c_void_p) == 8:
        assert ctypes.sizeof(
            windows_job._BasicLimitInformation
        ) == 64

        assert ctypes.sizeof(
            windows_job._ExtendedLimitInformation
        ) == 144

    assert ctypes.sizeof(
        windows_job._IoCounters
    ) == 48


def test_configuration_failure_preserved_when_close_fails(
    kernel32,
    caplog,
):
    original = OSError("Configuration failed")
    secondary = OSError("Closure failed")

    kernel32.SetInformationJobObject.side_effect = (
        original
    )

    kernel32.CloseHandle.side_effect = secondary

    with caplog.at_level(logging.ERROR):
        with pytest.raises(OSError) as raised:
            WindowsJob()

    assert raised.value is original

    kernel32.CloseHandle.assert_called_once_with(
        100
    )

    assert "Closure failed" in caplog.text


def test_native_configuration_error_preserved(
    kernel32,
):
    def configure(*args):
        ctypes.set_last_error(5)
        return 0

    def close(handle):
        ctypes.set_last_error(6)
        return 0

    kernel32.SetInformationJobObject.side_effect = (
        configure
    )

    kernel32.CloseHandle.side_effect = close

    with pytest.raises(OSError) as raised:
        WindowsJob()

    assert raised.value.winerror == 5


def test_unexpected_configuration_exception(
    kernel32,
):
    original = RuntimeError(
        "Unexpected configuration failure"
    )

    kernel32.SetInformationJobObject.side_effect = (
        original
    )

    with pytest.raises(RuntimeError) as raised:
        WindowsJob()

    assert raised.value is original

    kernel32.CloseHandle.assert_called_once_with(
        100
    )


def test_configuration_base_exception(
    kernel32,
):
    original = KeyboardInterrupt()

    kernel32.SetInformationJobObject.side_effect = (
        original
    )

    with pytest.raises(KeyboardInterrupt) as raised:
        WindowsJob()

    assert raised.value is original

    kernel32.CloseHandle.assert_called_once_with(
        100
    )


def test_context_propagates_close_failure(
    kernel32,
):
    job = WindowsJob()

    original = OSError("Closure failed")

    kernel32.CloseHandle.side_effect = original

    with pytest.raises(OSError) as raised:
        with job:
            pass

    assert raised.value is original

    assert not job.closed

    kernel32.CloseHandle.side_effect = None

    job.close()

    assert job.closed


def test_context_preserves_original_exception(
    kernel32,
    caplog,
):
    job = WindowsJob()

    original = ValueError("Operation failed")

    kernel32.CloseHandle.side_effect = OSError(
        "Closure failed"
    )

    with caplog.at_level(logging.ERROR):
        with pytest.raises(ValueError) as raised:
            with job:
                raise original

    assert raised.value is original

    assert "Closure failed" in caplog.text

    assert not job.closed

    kernel32.CloseHandle.side_effect = None

    job.close()

    assert job.closed


def test_context_preserves_base_exception(
    kernel32,
):
    job = WindowsJob()

    original = KeyboardInterrupt()

    kernel32.CloseHandle.side_effect = OSError(
        "Closure failed"
    )

    with pytest.raises(KeyboardInterrupt) as raised:
        with job:
            raise original

    assert raised.value is original

    kernel32.CloseHandle.side_effect = None

    job.close()

    assert job.closed


def test_close_can_be_retried_after_failure(
    kernel32,
):
    job = WindowsJob()

    kernel32.CloseHandle.side_effect = [
        OSError("Closure failed"),
        1,
    ]

    with pytest.raises(OSError):
        job.close()

    assert not job.closed
    assert job.handle == 100

    job.close()
    job.close()

    assert job.closed

    assert kernel32.CloseHandle.call_count == 2