"""Managed Windows subprocess execution."""

import ctypes
import msvcrt
import os
import subprocess

from ctypes import wintypes
from threading import Lock
from types import TracebackType
from typing import Self, TextIO

from xenon.tools.windows_job import WindowsJob


_CREATE_SUSPENDED = 0x00000004
_CREATE_NO_WINDOW = 0x08000000
_EXTENDED_STARTUPINFO_PRESENT = 0x00080000

_STARTF_USESTDHANDLES = 0x00000100
_PROC_THREAD_ATTRIBUTE_HANDLE_LIST = 0x00020002

_WAIT_OBJECT_0 = 0
_WAIT_TIMEOUT = 258
_INFINITE = 0xFFFFFFFF

_RESUME_FAILED = 0xFFFFFFFF

_CREATION_LOCK = Lock()


class _StartupInfo(ctypes.Structure):
    _fields_ = [
        ("cb", wintypes.DWORD),
        ("lpReserved", wintypes.LPWSTR),
        ("lpDesktop", wintypes.LPWSTR),
        ("lpTitle", wintypes.LPWSTR),
        ("dwX", wintypes.DWORD),
        ("dwY", wintypes.DWORD),
        ("dwXSize", wintypes.DWORD),
        ("dwYSize", wintypes.DWORD),
        ("dwXCountChars", wintypes.DWORD),
        ("dwYCountChars", wintypes.DWORD),
        ("dwFillAttribute", wintypes.DWORD),
        ("dwFlags", wintypes.DWORD),
        ("wShowWindow", wintypes.WORD),
        ("cbReserved2", wintypes.WORD),
        ("lpReserved2", ctypes.c_void_p),
        ("hStdInput", wintypes.HANDLE),
        ("hStdOutput", wintypes.HANDLE),
        ("hStdError", wintypes.HANDLE),
    ]


class _StartupInfoEx(ctypes.Structure):
    _fields_ = [
        ("StartupInfo", _StartupInfo),
        ("lpAttributeList", ctypes.c_void_p),
    ]


class _ProcessInformation(ctypes.Structure):
    _fields_ = [
        ("hProcess", wintypes.HANDLE),
        ("hThread", wintypes.HANDLE),
        ("dwProcessId", wintypes.DWORD),
        ("dwThreadId", wintypes.DWORD),
    ]


_kernel32 = ctypes.WinDLL(
    "kernel32",
    use_last_error=True,
)


_kernel32.InitializeProcThreadAttributeList.argtypes = [
    ctypes.c_void_p,
    wintypes.DWORD,
    wintypes.DWORD,
    ctypes.POINTER(ctypes.c_size_t),
]

_kernel32.InitializeProcThreadAttributeList.restype = (
    wintypes.BOOL
)


_kernel32.UpdateProcThreadAttribute.argtypes = [
    ctypes.c_void_p,
    wintypes.DWORD,
    ctypes.c_size_t,
    ctypes.c_void_p,
    ctypes.c_size_t,
    ctypes.c_void_p,
    ctypes.c_void_p,
]

_kernel32.UpdateProcThreadAttribute.restype = (
    wintypes.BOOL
)


_kernel32.DeleteProcThreadAttributeList.argtypes = [
    ctypes.c_void_p,
]

_kernel32.DeleteProcThreadAttributeList.restype = None


_kernel32.CreateProcessW.argtypes = [
    wintypes.LPCWSTR,
    wintypes.LPWSTR,
    ctypes.c_void_p,
    ctypes.c_void_p,
    wintypes.BOOL,
    wintypes.DWORD,
    ctypes.c_void_p,
    wintypes.LPCWSTR,
    ctypes.POINTER(_StartupInfoEx),
    ctypes.POINTER(_ProcessInformation),
]

_kernel32.CreateProcessW.restype = wintypes.BOOL


_kernel32.ResumeThread.argtypes = [
    wintypes.HANDLE,
]

_kernel32.ResumeThread.restype = wintypes.DWORD


_kernel32.WaitForSingleObject.argtypes = [
    wintypes.HANDLE,
    wintypes.DWORD,
]

_kernel32.WaitForSingleObject.restype = wintypes.DWORD


_kernel32.GetExitCodeProcess.argtypes = [
    wintypes.HANDLE,
    ctypes.POINTER(wintypes.DWORD),
]

_kernel32.GetExitCodeProcess.restype = wintypes.BOOL


_kernel32.TerminateProcess.argtypes = [
    wintypes.HANDLE,
    wintypes.UINT,
]

_kernel32.TerminateProcess.restype = wintypes.BOOL


_kernel32.CloseHandle.argtypes = [
    wintypes.HANDLE,
]

_kernel32.CloseHandle.restype = wintypes.BOOL


def _raise_windows_error() -> None:
    raise ctypes.WinError(
        ctypes.get_last_error()
    )


def _close_handle(handle: int) -> None:
    if not _kernel32.CloseHandle(handle):
        _raise_windows_error()


class ManagedProcess:
    """Owns a Windows process and its descendant processes."""

    def __init__(
        self,
        command: list[str],
    ) -> None:
        if not isinstance(command, list) or not command:
            raise ValueError(
                "A nonempty command list is required."
            )

        if any(
            not isinstance(argument, str)
            or "\0" in argument
            for argument in command
        ):
            raise ValueError(
                "Invalid command argument."
            )

        if not command[0]:
            raise ValueError(
                "An executable is required."
            )

        self._command = list(command)
        self._job: WindowsJob | None = None
        self._process_handle: int | None = None
        self._pid: int | None = None
        self._returncode: int | None = None

        self.stdout: TextIO | None = None
        self.stderr: TextIO | None = None

        self._closed = False

        self._start()

    def _start(self) -> None:
        descriptors: list[int] = []

        information = _ProcessInformation()

        assigned = False

        try:
            self._job = WindowsJob()

            stdin_fd = os.open(
                os.devnull,
                os.O_RDONLY | os.O_BINARY,
            )

            descriptors.append(stdin_fd)

            stdout_read, stdout_write = os.pipe()

            descriptors.extend(
                (stdout_read, stdout_write)
            )

            stderr_read, stderr_write = os.pipe()

            descriptors.extend(
                (stderr_read, stderr_write)
            )

            with _CREATION_LOCK:
                child_descriptors = (
                    stdin_fd,
                    stdout_write,
                    stderr_write,
                )

                try:
                    for descriptor in child_descriptors:
                        os.set_inheritable(
                            descriptor,
                            True,
                        )

                    self._create_process(
                        child_descriptors,
                        information,
                    )

                finally:
                    for descriptor in child_descriptors:
                        os.set_inheritable(
                            descriptor,
                            False,
                        )

            self._process_handle = information.hProcess
            self._pid = information.dwProcessId

            self._job.assign(
                self._process_handle
            )

            assigned = True

            for descriptor in child_descriptors:
                os.close(descriptor)
                descriptors.remove(descriptor)

            self.stdout = os.fdopen(
                stdout_read,
                "r",
                encoding="utf-8",
                errors="replace",
            )

            descriptors.remove(stdout_read)

            self.stderr = os.fdopen(
                stderr_read,
                "r",
                encoding="utf-8",
                errors="replace",
            )

            descriptors.remove(stderr_read)

            result = _kernel32.ResumeThread(
                information.hThread
            )

            if result == _RESUME_FAILED:
                _raise_windows_error()

        except BaseException:
            try:
                if information.hProcess:
                    if assigned:
                        self._job.terminate()

                    else:
                        if not _kernel32.TerminateProcess(
                            information.hProcess,
                            1,
                        ):
                            _raise_windows_error()

                    _kernel32.WaitForSingleObject(
                        information.hProcess,
                        _INFINITE,
                    )

            finally:
                try:
                    self.close()

                finally:
                    if (
                        information.hProcess
                        and self._pid is None
                    ):
                        _close_handle(
                            information.hProcess
                        )

            raise

        finally:
            try:
                if information.hThread:
                    _close_handle(
                        information.hThread
                    )

            finally:
                for descriptor in descriptors:
                    os.close(descriptor)

    def _create_process(
        self,
        descriptors: tuple[int, int, int],
        information: _ProcessInformation,
    ) -> None:
        handles = (
            wintypes.HANDLE * 3
        )(
            *(
                msvcrt.get_osfhandle(descriptor)
                for descriptor in descriptors
            )
        )

        size = ctypes.c_size_t()

        _kernel32.InitializeProcThreadAttributeList(
            None,
            1,
            0,
            ctypes.byref(size),
        )

        if not size.value:
            _raise_windows_error()

        buffer = ctypes.create_string_buffer(
            size.value
        )

        attributes = ctypes.cast(
            buffer,
            ctypes.c_void_p,
        )

        if not _kernel32.InitializeProcThreadAttributeList(
            attributes,
            1,
            0,
            ctypes.byref(size),
        ):
            _raise_windows_error()

        try:
            if not _kernel32.UpdateProcThreadAttribute(
                attributes,
                0,
                _PROC_THREAD_ATTRIBUTE_HANDLE_LIST,
                ctypes.cast(
                    handles,
                    ctypes.c_void_p,
                ),
                ctypes.sizeof(handles),
                None,
                None,
            ):
                _raise_windows_error()

            startup = _StartupInfoEx()

            startup.StartupInfo.cb = (
                ctypes.sizeof(startup)
            )

            startup.StartupInfo.dwFlags = (
                _STARTF_USESTDHANDLES
            )

            startup.StartupInfo.hStdInput = handles[0]
            startup.StartupInfo.hStdOutput = handles[1]
            startup.StartupInfo.hStdError = handles[2]

            startup.lpAttributeList = attributes

            command_line = ctypes.create_unicode_buffer(
                subprocess.list2cmdline(
                    self._command
                )
            )

            flags = (
                _CREATE_SUSPENDED
                | _CREATE_NO_WINDOW
                | _EXTENDED_STARTUPINFO_PRESENT
            )

            if not _kernel32.CreateProcessW(
                None,
                command_line,
                None,
                None,
                True,
                flags,
                None,
                None,
                ctypes.byref(startup),
                ctypes.byref(information),
            ):
                _raise_windows_error()

        finally:
            _kernel32.DeleteProcThreadAttributeList(
                attributes
            )

    @property
    def pid(self) -> int:
        if self._pid is None:
            raise RuntimeError(
                "The process has not started."
            )

        return self._pid

    @property
    def returncode(self) -> int | None:
        return self._returncode

    @property
    def closed(self) -> bool:
        return self._closed

    def poll(self) -> int | None:
        if self._returncode is not None:
            return self._returncode

        try:
            return self.wait(timeout=0)

        except subprocess.TimeoutExpired:
            return None

    def wait(
        self,
        timeout: float | None = None,
    ) -> int:
        if self._returncode is not None:
            return self._returncode

        if self._process_handle is None:
            raise RuntimeError(
                "The process handle is closed."
            )

        if timeout is None:
            milliseconds = _INFINITE

        else:
            import math

            if not math.isfinite(timeout):
                raise ValueError(
                    "The timeout must be finite."
                )

            milliseconds = min(
                0xFFFFFFFE,
                max(
                    0,
                    math.ceil(timeout * 1000),
                ),
            )

        result = _kernel32.WaitForSingleObject(
            self._process_handle,
            milliseconds,
        )

        if result == _WAIT_TIMEOUT:
            raise subprocess.TimeoutExpired(
                self._command,
                timeout,
            )

        if result != _WAIT_OBJECT_0:
            _raise_windows_error()

        exit_code = wintypes.DWORD()

        if not _kernel32.GetExitCodeProcess(
            self._process_handle,
            ctypes.byref(exit_code),
        ):
            _raise_windows_error()

        self._returncode = exit_code.value

        return self._returncode

    def terminate_tree(self) -> None:
        """Terminate the process and remaining descendants."""

        if self._job is None or self._job.closed:
            return

        self._job.terminate()

    def close(self) -> None:
        """Terminate remaining processes and release resources."""

        if self._closed:
            return

        if self._job is not None:
            self._job.close()

        if self._process_handle is not None:
            self.wait()

            _close_handle(
                self._process_handle
            )

            self._process_handle = None

        if self.stdout is not None:
            self.stdout.close()

        if self.stderr is not None:
            self.stderr.close()

        self._closed = True

    def __enter__(self) -> Self:
        if self._closed:
            raise RuntimeError(
                "The managed process is closed."
            )

        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_value: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        self.close()