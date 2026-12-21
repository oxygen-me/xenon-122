"""Opt-in pytest plugin for isolated native integration test calls."""

import os
from pathlib import Path
import subprocess
import sys
import tempfile

import pytest

TIMEOUT = 60
MODULES = {
    "test_managed_process_integration.py",
    "test_managed_capture_integration.py",
    "test_process_runner_integration.py",
    "test_extraction_integration.py",
    "test_tool_discovery_integration.py",
}


@pytest.hookimpl(tryfirst=True)
def pytest_pyfunc_call(pyfuncitem):
    if os.environ.get("XENON_WATCHDOG_CHILD") == "1":
        return None
    if Path(pyfuncitem.path).name not in MODULES:
        return None

    env = dict(os.environ, XENON_WATCHDOG_CHILD="1")
    command = [sys.executable, "-m", "pytest", "-q", pyfuncitem.nodeid]
    # A file avoids waiting for EOF on inherited output pipes.
    with tempfile.TemporaryFile(mode="w+b") as output:
        child = subprocess.Popen(command, env=env, stdout=output,
                                 stderr=subprocess.STDOUT)
        try:
            code = child.wait(timeout=TIMEOUT)
        except subprocess.TimeoutExpired:
            child.kill()
            child.wait(timeout=5)
            pytest.fail(f"Native integration watchdog exceeded {TIMEOUT}s: "
                        f"{pyfuncitem.nodeid}", pytrace=False)
        finally:
            if child.poll() is None:
                child.kill()
                child.wait(timeout=5)
        if code:
            output.seek(0, os.SEEK_END)
            output.seek(max(0, output.tell() - 32768))
            pytest.fail(output.read().decode("utf-8", errors="replace"),
                        pytrace=False)
    return True
