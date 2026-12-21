"""Native Windows managed-process integration tests."""

import subprocess
import sys

import ctypes
import os
import time

from ctypes import wintypes

from concurrent.futures import ThreadPoolExecutor

import pytest

from xenon.tools.managed_process import ManagedProcess


TIMEOUT = 10


_PROCESS_SYNCHRONIZE = 0x00100000

_WAIT_OBJECT_0 = 0
_WAIT_TIMEOUT = 258


_native = ctypes.WinDLL(
    "kernel32",
    use_last_error=True,
)


_native.OpenProcess.argtypes = [
    wintypes.DWORD,
    wintypes.BOOL,
    wintypes.DWORD,
]

_native.OpenProcess.restype = wintypes.HANDLE


_native.WaitForSingleObject.argtypes = [
    wintypes.HANDLE,
    wintypes.DWORD,
]

_native.WaitForSingleObject.restype = wintypes.DWORD


_native.CloseHandle.argtypes = [
    wintypes.HANDLE,
]

_native.CloseHandle.restype = wintypes.BOOL


_native.GetCurrentProcess.argtypes = []

_native.GetCurrentProcess.restype = wintypes.HANDLE


_native.GetProcessHandleCount.argtypes = [
    wintypes.HANDLE,
    ctypes.POINTER(wintypes.DWORD),
]

_native.GetProcessHandleCount.restype = wintypes.BOOL


def open_process_handle(pid):
    handle = _native.OpenProcess(
        _PROCESS_SYNCHRONIZE,
        False,
        pid,
    )

    if not handle:
        raise ctypes.WinError(
            ctypes.get_last_error()
        )

    return handle


def assert_process_running(handle):
    assert _native.WaitForSingleObject(
        handle,
        0,
    ) == _WAIT_TIMEOUT


def assert_process_terminated(handle):
    assert _native.WaitForSingleObject(
        handle,
        TIMEOUT * 1000,
    ) == _WAIT_OBJECT_0


def process_handle_count():
    count = wintypes.DWORD()

    if not _native.GetProcessHandleCount(
        _native.GetCurrentProcess(),
        ctypes.byref(count),
    ):
        raise ctypes.WinError(
            ctypes.get_last_error()
        )

    return count.value


def wait_for_file(path):
    deadline = time.monotonic() + TIMEOUT

    while time.monotonic() < deadline:
        if path.is_file():
            content = path.read_text(
                encoding="utf-8"
            ).strip()

            if content:
                return content

        time.sleep(0.02)

    pytest.fail(
        f"Timed out waiting for {path.name}"
    )


@pytest.fixture
def tree_command(tmp_path):
    child_pid_file = tmp_path / "child.pid"
    grandchild_pid_file = tmp_path / "grandchild.pid"

    grandchild_source = (
        "import time; "
        "time.sleep(30)"
    )

    child_source = f"""
import subprocess
import sys
import time
from pathlib import Path

grandchild = subprocess.Popen(
    [
        sys.executable,
        "-u",
        "-c",
        {grandchild_source!r},
    ]
)

Path(sys.argv[1]).write_text(
    str(grandchild.pid),
    encoding="utf-8",
)

time.sleep(30)
"""

    parent_source = f"""
import subprocess
import sys
import time
from pathlib import Path

child = subprocess.Popen(
    [
        sys.executable,
        "-u",
        "-c",
        {child_source!r},
        sys.argv[2],
    ]
)

Path(sys.argv[1]).write_text(
    str(child.pid),
    encoding="utf-8",
)

time.sleep(30)
"""

    return (
        python_command(
            parent_source,
            str(child_pid_file),
            str(grandchild_pid_file),
        ),
        child_pid_file,
        grandchild_pid_file,
    )


def test_native_child_and_grandchild_termination(
    tree_command,
):
    command, child_file, grandchild_file = (
        tree_command
    )

    handles = []

    try:
        with ManagedProcess(command) as process:
            handles.append(
                open_process_handle(process.pid)
            )

            handles.append(
                open_process_handle(
                    int(wait_for_file(child_file))
                )
            )

            handles.append(
                open_process_handle(
                    int(wait_for_file(grandchild_file))
                )
            )

            for handle in handles:
                assert_process_running(handle)

            process.terminate_tree()

            assert process.wait(
                timeout=TIMEOUT
            ) != 0

            for handle in handles:
                assert_process_terminated(handle)

    finally:
        for handle in handles:
            _native.CloseHandle(handle)


def test_native_context_terminates_descendants(
    tree_command,
):
    command, child_file, grandchild_file = (
        tree_command
    )

    handles = []

    try:
        with ManagedProcess(command) as process:
            handles.append(
                open_process_handle(process.pid)
            )

            handles.append(
                open_process_handle(
                    int(wait_for_file(child_file))
                )
            )

            handles.append(
                open_process_handle(
                    int(wait_for_file(grandchild_file))
                )
            )

        for handle in handles:
            assert_process_terminated(handle)

    finally:
        for handle in handles:
            _native.CloseHandle(handle)


def test_native_descendant_after_parent_exit(
    tmp_path,
):
    pid_file = tmp_path / "child.pid"

    source = """
import subprocess
import sys
from pathlib import Path

child = subprocess.Popen(
    [
        sys.executable,
        "-u",
        "-c",
        "import time; time.sleep(30)",
    ]
)

Path(sys.argv[1]).write_text(
    str(child.pid),
    encoding="utf-8",
)

print("parent completed")
"""

    handle = None

    try:
        with ManagedProcess(
            python_command(
                source,
                str(pid_file),
            )
        ) as process:
            assert process.wait(
                timeout=TIMEOUT
            ) == 0

            handle = open_process_handle(
                int(wait_for_file(pid_file))
            )

            assert_process_running(handle)

            process.terminate_tree()

            assert_process_terminated(handle)

            assert process.stdout.read().strip() == (
                "parent completed"
            )

            assert process.returncode == 0

    finally:
        if handle is not None:
            _native.CloseHandle(handle)


def test_native_assignment_failure_cleanup(
    monkeypatch,
):
    from xenon.tools.windows_job import WindowsJob

    def fail(self, process_handle):
        raise OSError("Assignment failed")

    monkeypatch.setattr(
        WindowsJob,
        "assign",
        fail,
    )

    command = python_command(
        "import time; time.sleep(30)"
    )

    def execute():
        with pytest.raises(
            OSError,
            match="Assignment failed",
        ):
            ManagedProcess(command)

    # Warm up the assignment failure path.
    execute()

    before = process_handle_count()

    for _ in range(10):
        execute()

    after = process_handle_count()

    assert after <= before + 2


def test_native_handle_count_after_execution():
    with ManagedProcess(
        python_command("pass")
    ) as process:
        assert process.wait(
            timeout=TIMEOUT
        ) == 0

    before = process_handle_count()

    for _ in range(30):
        with ManagedProcess(
            python_command("pass")
        ) as process:
            assert process.wait(
                timeout=TIMEOUT
            ) == 0

    after = process_handle_count()

    assert after <= before + 2


def test_native_handle_count_after_termination():
    command = python_command(
        "import time; time.sleep(30)"
    )

    def execute():
        with ManagedProcess(command) as process:
            process.terminate_tree()

            assert process.wait(
                timeout=TIMEOUT
            ) != 0

    # Warm up the termination path.
    execute()

    before = process_handle_count()

    for _ in range(20):
        execute()

    after = process_handle_count()

    assert after <= before + 2


def test_native_handle_count_after_startup_failure(
    tmp_path,
):
    command = [
        str(tmp_path / "missing.exe")
    ]

    before = process_handle_count()

    for _ in range(20):
        with pytest.raises(OSError):
            ManagedProcess(command)

    after = process_handle_count()

    assert after <= before + 2


def python_command(
    source: str,
    *arguments: str,
) -> list[str]:
    return [
        sys.executable,
        "-u",
        "-c",
        source,
        *arguments,
    ]


def test_native_process_creation():
    with ManagedProcess(
        python_command("pass")
    ) as process:
        assert process.pid > 0
        assert process.wait(timeout=TIMEOUT) == 0


@pytest.mark.parametrize(
    "exit_code",
    [0, 1, 2, 7, 255, 259],
)
def test_native_exit_codes(exit_code):
    with ManagedProcess(
        python_command(
            f"raise SystemExit({exit_code})"
        )
    ) as process:
        assert process.wait(
            timeout=TIMEOUT
        ) == exit_code

        assert process.poll() == exit_code


def test_native_stdout():
    with ManagedProcess(
        python_command(
            "print('standard output')"
        )
    ) as process:
        assert process.wait(timeout=TIMEOUT) == 0

        assert process.stdout.read().strip() == (
            "standard output"
        )


def test_native_stderr():
    with ManagedProcess(
        python_command(
            "import sys; "
            "print('standard error', file=sys.stderr)"
        )
    ) as process:
        assert process.wait(timeout=TIMEOUT) == 0

        assert process.stderr.read().strip() == (
            "standard error"
        )


def test_native_stdin_is_closed():
    with ManagedProcess(
        python_command(
            "import sys; print(repr(sys.stdin.read()))"
        )
    ) as process:
        assert process.wait(timeout=TIMEOUT) == 0

        assert process.stdout.read().strip() == "''"


def test_native_unicode_output():
    with ManagedProcess(
        python_command(
            "import sys; "
            "sys.stdout.buffer.write("
            "'日本語'.encode('utf-8'))"
        )
    ) as process:
        assert process.wait(timeout=TIMEOUT) == 0

        assert process.stdout.read() == "日本語"


def test_native_invalid_utf8():
    with ManagedProcess(
        python_command(
            "import sys; "
            "sys.stdout.buffer.write(b'\\xff')"
        )
    ) as process:
        assert process.wait(timeout=TIMEOUT) == 0

        assert process.stdout.read() == "\ufffd"


@pytest.mark.parametrize(
    "argument",
    [
        "",
        "with spaces",
        "日本語",
        'embedded"quote',
        "trailing\\",
        "multiple words\\",
        "100% complete",
    ],
)
def test_native_argument_preservation(argument):
    with ManagedProcess(
        python_command(
            "import sys; "
            "sys.stdout.buffer.write("
            "sys.argv[1].encode('utf-8'))",
            argument,
        )
    ) as process:
        assert process.wait(timeout=TIMEOUT) == 0

        assert process.stdout.read() == argument


def test_native_missing_executable(tmp_path):
    with pytest.raises(OSError):
        ManagedProcess(
            [
                str(
                    tmp_path / "missing.exe"
                )
            ]
        )


def test_native_wait_timeout():
    with ManagedProcess(
        python_command(
            "import time; time.sleep(30)"
        )
    ) as process:
        with pytest.raises(subprocess.TimeoutExpired):
            process.wait(timeout=0.1)

        assert process.poll() is None

        process.terminate_tree()

        assert process.wait(
            timeout=TIMEOUT
        ) != 0


def test_native_termination():
    with ManagedProcess(
        python_command(
            "import time; time.sleep(30)"
        )
    ) as process:
        process.terminate_tree()

        assert process.wait(
            timeout=TIMEOUT
        ) != 0


def test_native_context_cleanup():
    with ManagedProcess(
        python_command(
            "import time; time.sleep(30)"
        )
    ) as process:
        assert process.poll() is None

    assert process.closed
    assert process.returncode is not None


def test_native_independent_processes():
    command = python_command(
        "import time; time.sleep(30)"
    )

    with ManagedProcess(command) as first:
        with ManagedProcess(command) as second:
            first.terminate_tree()

            assert first.wait(
                timeout=TIMEOUT
            ) != 0

            assert second.poll() is None

            second.terminate_tree()

            assert second.wait(
                timeout=TIMEOUT
            ) != 0


def test_native_concurrent_creation():
    def execute(index):
        with ManagedProcess(
            python_command(
                f"print({index})"
            )
        ) as process:
            assert process.wait(
                timeout=TIMEOUT
            ) == 0

            return process.stdout.read().strip()

    with ThreadPoolExecutor(
        max_workers=4
    ) as executor:
        results = list(
            executor.map(
                execute,
                range(12),
            )
        )

    assert results == [
        str(index)
        for index in range(12)
    ]


def test_native_repeated_execution():
    for _ in range(20):
        with ManagedProcess(
            python_command("pass")
        ) as process:
            assert process.wait(
                timeout=TIMEOUT
            ) == 0

        assert process.closed
        assert process._process_handle is None