"""Native integration tests for managed output capture."""

import subprocess
import sys
import time

from concurrent.futures import ThreadPoolExecutor
from threading import enumerate as enumerate_threads

import pytest

from xenon.core.errors import OperationCancelledError
from xenon.tools.managed_capture import run_managed


TIMEOUT = 10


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


def assert_no_capture_threads():
    names = {
        thread.name
        for thread in enumerate_threads()
    }

    assert not names.intersection(
        {
            "managed-capture-stdout",
            "managed-capture-stderr",
        }
    )


def test_native_capture():
    result = run_managed(
        python_command(
            "print('captured output')"
        ),
        timeout=TIMEOUT,
    )

    assert result.returncode == 0
    assert result.stdout == "captured output\n"
    assert result.stderr == ""

    assert_no_capture_threads()


def test_native_capture_both_streams():
    result = run_managed(
        python_command(
            "import sys; "
            "print('output'); "
            "print('error', file=sys.stderr)"
        ),
        timeout=TIMEOUT,
    )

    assert result.returncode == 0
    assert result.stdout == "output\n"
    assert result.stderr == "error\n"


@pytest.mark.parametrize(
    "returncode",
    [0, 1, 7, 255, 259],
)
def test_native_capture_returncode(returncode):
    result = run_managed(
        python_command(
            f"raise SystemExit({returncode})"
        ),
        timeout=TIMEOUT,
    )

    assert result.returncode == returncode


def test_native_capture_large_stdout():
    size = 2_000_000

    result = run_managed(
        python_command(
            "import sys; "
            f"sys.stdout.write('x' * {size})"
        ),
        timeout=TIMEOUT,
    )

    assert result.returncode == 0
    assert result.stdout == "x" * size


def test_native_capture_large_stderr():
    size = 2_000_000

    result = run_managed(
        python_command(
            "import sys; "
            f"sys.stderr.write('x' * {size})"
        ),
        timeout=TIMEOUT,
    )

    assert result.returncode == 0
    assert result.stderr == "x" * size


def test_native_capture_large_both_streams():
    source = """
import sys

for _ in range(256):
    sys.stdout.write("a" * 8192)
    sys.stderr.write("b" * 8192)
"""

    result = run_managed(
        python_command(source),
        timeout=TIMEOUT,
    )

    assert result.returncode == 0

    assert result.stdout == (
        "a" * (256 * 8192)
    )

    assert result.stderr == (
        "b" * (256 * 8192)
    )


def test_native_capture_unicode():
    result = run_managed(
        python_command(
            "import sys; "
            "sys.stdout.buffer.write("
            "'日本語'.encode('utf-8'))"
        ),
        timeout=TIMEOUT,
    )

    assert result.stdout == "日本語"


def test_native_capture_invalid_utf8():
    result = run_managed(
        python_command(
            "import sys; "
            "sys.stdout.buffer.write(b'\\xff')"
        ),
        timeout=TIMEOUT,
    )

    assert result.stdout == "\ufffd"


def test_native_capture_without_final_newline():
    result = run_managed(
        python_command(
            "import sys; "
            "sys.stdout.write('no newline')"
        ),
        timeout=TIMEOUT,
    )

    assert result.stdout == "no newline"


def test_native_capture_timeout():
    started = time.monotonic()

    with pytest.raises(
        subprocess.TimeoutExpired
    ):
        run_managed(
            python_command(
                "import time; time.sleep(30)"
            ),
            timeout=0.2,
        )

    assert time.monotonic() - started < TIMEOUT

    assert_no_capture_threads()


def test_native_capture_cancellation():
    started = time.monotonic()

    def cancelled():
        return (
            time.monotonic() - started >= 0.2
        )

    with pytest.raises(OperationCancelledError):
        run_managed(
            python_command(
                "import time; time.sleep(30)"
            ),
            timeout=TIMEOUT,
            is_cancelled=cancelled,
        )

    assert time.monotonic() - started < TIMEOUT

    assert_no_capture_threads()


def test_native_capture_missing_executable(
    tmp_path,
):
    with pytest.raises(OSError):
        run_managed(
            [
                str(tmp_path / "missing.exe")
            ],
            timeout=TIMEOUT,
        )


def test_native_capture_parent_exit_with_descendant():
    source = """
import subprocess
import sys

subprocess.Popen(
    [
        sys.executable,
        "-u",
        "-c",
        "import time; time.sleep(30)",
    ]
)

print("parent completed")
"""

    started = time.monotonic()

    result = run_managed(
        python_command(source),
        timeout=TIMEOUT,
    )

    assert result.returncode == 0
    assert result.stdout == "parent completed\n"

    assert time.monotonic() - started < TIMEOUT

    assert_no_capture_threads()


def test_native_capture_timeout_with_descendant(
    tmp_path,
):
    ready = tmp_path / "ready"

    source = """
import subprocess
import sys
import time
from pathlib import Path

subprocess.Popen(
    [
        sys.executable,
        "-u",
        "-c",
        "import time; time.sleep(30)",
    ]
)

Path(sys.argv[1]).touch()

time.sleep(30)
"""

    started = time.monotonic()

    with pytest.raises(
        subprocess.TimeoutExpired
    ):
        run_managed(
            python_command(
                source,
                str(ready),
            ),
            timeout=3,
        )

    assert ready.exists()

    assert time.monotonic() - started < TIMEOUT

    assert_no_capture_threads()


def test_native_capture_cancellation_with_descendant(
    tmp_path,
):
    ready = tmp_path / "ready"

    source = """
import subprocess
import sys
import time
from pathlib import Path

subprocess.Popen(
    [
        sys.executable,
        "-u",
        "-c",
        "import time; time.sleep(30)",
    ]
)

Path(sys.argv[1]).touch()

time.sleep(30)
"""

    started = time.monotonic()

    with pytest.raises(OperationCancelledError):
        run_managed(
            python_command(
                source,
                str(ready),
            ),
            timeout=TIMEOUT,
            is_cancelled=ready.exists,
        )

    assert ready.exists()

    assert time.monotonic() - started < TIMEOUT

    assert_no_capture_threads()


def test_native_concurrent_capture():
    def execute(index):
        result = run_managed(
            python_command(
                "import sys; "
                "print(sys.argv[1]); "
                "print(sys.argv[1], file=sys.stderr)",
                str(index),
            ),
            timeout=TIMEOUT,
        )

        assert result.returncode == 0

        return (
            result.stdout.strip(),
            result.stderr.strip(),
        )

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
        (str(index), str(index))
        for index in range(12)
    ]

    assert_no_capture_threads()


def test_native_repeated_capture():
    for index in range(20):
        result = run_managed(
            python_command(
                f"print({index})"
            ),
            timeout=TIMEOUT,
        )

        assert result.returncode == 0

        assert result.stdout == (
            f"{index}\n"
        )

    assert_no_capture_threads()