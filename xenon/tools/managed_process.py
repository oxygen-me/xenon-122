"""Managed Windows subprocess execution."""

import logging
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
CLEANUP_TIMEOUT = 3.0
logger = logging.getLogger(__name__)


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
        self._job_released = False
        self._released_streams: set[str] = set()

        self._start()

    def _start(self) -> None:
        descriptors: list[int] = []

        information = _ProcessInformation()

        assigned = False
        startup_failed = True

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

                creation_failed = True
                try:
                    for descriptor in child_descriptors:
                        os.set_inheritable(descriptor, True)

                    self._create_process(
                        child_descriptors,
                        information,
                    )
                    creation_failed = False

                finally:
                    reset_failures: list[BaseException] = []
                    for descriptor in child_descriptors:
                        try:
                            os.set_inheritable(descriptor, False)
                        except BaseException as error:
                            reset_failures.append(error)
                            logger.exception(
                                "Unable to reset startup descriptor inheritance."
                            )
                    if reset_failures and not creation_failed:
                        raise reset_failures[0]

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

            startup_failed = False

        except BaseException:
            # Adopt the handle even if creation succeeded before a later
            # startup step raised. An unassigned process is still suspended.
            if information.hProcess:
                self._process_handle = information.hProcess
                self._pid = information.dwProcessId
                if not assigned:
                    try:
                        if not _kernel32.TerminateProcess(
                            information.hProcess, 1
                        ):
                            _raise_windows_error()
                    except BaseException:
                        logger.exception("Unable to terminate suspended process.")
            try:
                self.close()
            except BaseException:
                logger.exception("Unable to roll back managed process.")
            raise

        finally:
            failures = []
            for release in ([lambda: _close_handle(information.hThread)]
                            if information.hThread else []):
                try:
                    release()
                except BaseException as error:
                    failures.append(error)
                    logger.exception("Unable to close startup thread handle.")
            for descriptor in descriptors:
                try:
                    os.close(descriptor)
                except BaseException as error:
                    failures.append(error)
                    logger.exception("Unable to close startup descriptor.")
            if failures and not startup_failed:
                try:
                    self.close()
                except BaseException:
                    logger.exception("Unable to roll back managed process.")
                raise failures[0]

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
                    math.ceil(min(timeout, 0xFFFFFFFE / 1000) * 1000),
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

        try:
            self._job.terminate()
        except BaseException:
            try:
                self._job.close()
                self._job_released = True
            except BaseException:
                logger.exception("Unable to close job after termination failure.")
            raise

    def close(self, *, skip_streams: bool = False) -> None:
        """Release independent resources, retaining failed ownership."""
        if self._closed:
            return

        failures: list[BaseException] = []

        def attempt(action):
            try:
                action()
                return True
            except BaseException as error:
                failures.append(error)
                logger.exception("Unable to release managed process resource.")
                return False

        if self._job is not None and not self._job_released:
            self._job_released = attempt(self._job.close)

        if self._process_handle is not None:
            if attempt(lambda: self.wait(timeout=CLEANUP_TIMEOUT)):
                if attempt(lambda: _close_handle(self._process_handle)):
                    self._process_handle = None

        if not skip_streams:
            for name in ("stdout", "stderr"):
                stream = getattr(self, name)
                if stream is not None and name not in self._released_streams:
                    if stream.closed is True or attempt(stream.close):
                        self._released_streams.add(name)

        self._closed = (
            (self._job is None or self._job_released)
            and self._process_handle is None
            and all(getattr(self, name) is None or name in self._released_streams
                    for name in ("stdout", "stderr"))
        )
        if failures:
            raise failures[0]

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
        try:
            self.close()
        except BaseException:
            if exc_type is None:
                raise
            logger.exception("Unable to close process while handling an exception.")
