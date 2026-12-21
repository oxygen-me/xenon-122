"""Windows Job Object ownership and process containment."""

import ctypes
import logging

from ctypes import wintypes
from types import TracebackType
from typing import Self

logger = logging.getLogger(__name__)

JOB_OBJECT_EXTENDED_LIMIT_INFORMATION = 9
JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE = 0x00002000


class _BasicLimitInformation(ctypes.Structure):
    _fields_ = [
        ("PerProcessUserTimeLimit", ctypes.c_int64),
        ("PerJobUserTimeLimit", ctypes.c_int64),
        ("LimitFlags", wintypes.DWORD),
        ("MinimumWorkingSetSize", ctypes.c_size_t),
        ("MaximumWorkingSetSize", ctypes.c_size_t),
        ("ActiveProcessLimit", wintypes.DWORD),
        ("Affinity", ctypes.c_size_t),
        ("PriorityClass", wintypes.DWORD),
        ("SchedulingClass", wintypes.DWORD),
    ]


class _IoCounters(ctypes.Structure):
    _fields_ = [
        ("ReadOperationCount", ctypes.c_uint64),
        ("WriteOperationCount", ctypes.c_uint64),
        ("OtherOperationCount", ctypes.c_uint64),
        ("ReadTransferCount", ctypes.c_uint64),
        ("WriteTransferCount", ctypes.c_uint64),
        ("OtherTransferCount", ctypes.c_uint64),
    ]


class _ExtendedLimitInformation(ctypes.Structure):
    _fields_ = [
        ("BasicLimitInformation", _BasicLimitInformation),
        ("IoInfo", _IoCounters),
        ("ProcessMemoryLimit", ctypes.c_size_t),
        ("JobMemoryLimit", ctypes.c_size_t),
        ("PeakProcessMemoryUsed", ctypes.c_size_t),
        ("PeakJobMemoryUsed", ctypes.c_size_t),
    ]


_kernel32 = ctypes.WinDLL(
    "kernel32",
    use_last_error=True,
)


_kernel32.CreateJobObjectW.argtypes = [
    ctypes.c_void_p,
    wintypes.LPCWSTR,
]

_kernel32.CreateJobObjectW.restype = wintypes.HANDLE


_kernel32.SetInformationJobObject.argtypes = [
    wintypes.HANDLE,
    ctypes.c_int,
    ctypes.c_void_p,
    wintypes.DWORD,
]

_kernel32.SetInformationJobObject.restype = wintypes.BOOL


_kernel32.AssignProcessToJobObject.argtypes = [
    wintypes.HANDLE,
    wintypes.HANDLE,
]

_kernel32.AssignProcessToJobObject.restype = wintypes.BOOL


_kernel32.TerminateJobObject.argtypes = [
    wintypes.HANDLE,
    wintypes.UINT,
]

_kernel32.TerminateJobObject.restype = wintypes.BOOL


_kernel32.CloseHandle.argtypes = [
    wintypes.HANDLE,
]

_kernel32.CloseHandle.restype = wintypes.BOOL


class WindowsJob:
    """Owns an isolated Windows Job Object."""

    def __init__(self) -> None:
        self._handle: int | None = None

        handle = _kernel32.CreateJobObjectW(
            None,
            None,
        )

        if not handle:
            raise ctypes.WinError(
                ctypes.get_last_error()
            )

        self._handle = handle

        try:
            information = _ExtendedLimitInformation()

            information.BasicLimitInformation.LimitFlags = (
                JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
            )

            if not _kernel32.SetInformationJobObject(
                    handle,
                    JOB_OBJECT_EXTENDED_LIMIT_INFORMATION,
                    ctypes.byref(information),
                    ctypes.sizeof(information),
            ):
                raise ctypes.WinError(
                    ctypes.get_last_error()
                )

        except BaseException:
            try:
                self.close()

            except BaseException:
                logger.exception(
                    "Unable to release Windows Job Object "
                    "after initialization failure."
                )

            raise

    @property
    def closed(self) -> bool:
        """Return whether the job handle is closed."""

        return self._handle is None

    @property
    def handle(self) -> int:
        """Return the active native job handle."""

        if self._handle is None:
            raise RuntimeError(
                "The Windows Job Object is closed."
            )

        return self._handle

    def assign(self, process_handle: int) -> None:
        """Assign a process to this job."""

        if not _kernel32.AssignProcessToJobObject(
            self.handle,
            process_handle,
        ):
            raise ctypes.WinError(
                ctypes.get_last_error()
            )

    def terminate(self, exit_code: int = 1) -> None:
        """Terminate processes belonging to this job."""

        if not _kernel32.TerminateJobObject(
            self.handle,
            exit_code,
        ):
            raise ctypes.WinError(
                ctypes.get_last_error()
            )

    def close(self) -> None:
        """Close the job and terminate remaining processes."""

        if self._handle is None:
            return

        if not _kernel32.CloseHandle(
            self._handle
        ):
            raise ctypes.WinError(
                ctypes.get_last_error()
            )

        self._handle = None

    def __enter__(self) -> Self:
        if self.closed:
            raise RuntimeError(
                "The Windows Job Object is closed."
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

            logger.exception(
                "Unable to close Windows Job Object "
                "while handling an exception."
            )