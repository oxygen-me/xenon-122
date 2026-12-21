"""Fault injection at managed process startup boundaries."""

import io
from unittest.mock import Mock

import pytest

from xenon.tools import managed_process as module
from xenon.tools.managed_process import ManagedProcess


@pytest.mark.parametrize("stage", [
    "pipe", "create", "assign", "stdout", "stderr", "resume",
    "thread_close", "reset", "create_and_reset",
])
def test_startup_rollback(monkeypatch, stage):
    original = OSError("startup failure")
    reset_error = OSError("reset failure")
    descriptors = set()
    resets = []
    streams = []
    closed_handles = []
    job = Mock()
    api = Mock()
    api.WaitForSingleObject.return_value = 0
    api.GetExitCodeProcess.return_value = 1
    api.TerminateProcess.return_value = 1
    api.ResumeThread.return_value = 1
    fake_os = Mock()
    fake_os.O_RDONLY = 0
    fake_os.O_BINARY = 0
    fake_os.devnull = "NUL"

    def open_fd(*args):
        descriptors.add(10)
        return 10

    def pipe():
        if 11 not in descriptors:
            pair = (11, 12)
        elif stage == "pipe":
            raise original
        else:
            pair = (13, 14)
        descriptors.update(pair)
        return pair

    def close_fd(fd):
        descriptors.remove(fd)

    def inherit(fd, enabled):
        if not enabled:
            resets.append(fd)
            if fd == 10 and stage in {"reset", "create_and_reset"}:
                raise reset_error

    def create(self, fds, info):
        if stage in {"create", "create_and_reset"}:
            raise original
        info.hProcess = 100
        info.hThread = 101
        info.dwProcessId = 123

    def fdopen(fd, *args, **kwargs):
        if (fd == 11 and stage == "stdout") or (fd == 13 and stage == "stderr"):
            raise original
        descriptors.remove(fd)
        stream = io.StringIO()
        streams.append(stream)
        return stream

    def close_handle(handle):
        if handle == 101 and stage == "thread_close":
            raise original
        closed_handles.append(handle)

    fake_os.open.side_effect = open_fd
    fake_os.pipe.side_effect = pipe
    fake_os.close.side_effect = close_fd
    fake_os.set_inheritable.side_effect = inherit
    fake_os.fdopen.side_effect = fdopen
    if stage == "assign":
        job.assign.side_effect = original
    if stage == "resume":
        api.ResumeThread.side_effect = original

    monkeypatch.setattr(module, "os", fake_os)
    monkeypatch.setattr(module, "WindowsJob", lambda: job)
    monkeypatch.setattr(module, "_kernel32", api)
    monkeypatch.setattr(module, "_close_handle", close_handle)
    monkeypatch.setattr(ManagedProcess, "_create_process", create)

    with pytest.raises(OSError) as caught:
        ManagedProcess(["example.exe"])

    assert caught.value is (reset_error if stage == "reset" else original)
    assert not descriptors
    assert all(stream.closed for stream in streams)
    job.close.assert_called_once()
    if stage != "pipe":
        assert resets == [10, 12, 14]
    if stage not in {"pipe", "create", "create_and_reset"}:
        assert 100 in closed_handles
        if stage != "thread_close":
            assert 101 in closed_handles
    if stage in {"assign", "reset"}:
        api.TerminateProcess.assert_called_once_with(100, 1)
