"""Tests for yt-dlp installation discovery."""

import subprocess

from dataclasses import FrozenInstanceError
from pathlib import Path
from unittest.mock import Mock

import pytest

from xenon.tools.ytdlp_locator import (
    YtDlpInstallation,
    YtDlpLocator,
)


VERSION = "2026.01.15"


@pytest.fixture
def executable(tmp_path):
    path = tmp_path / "yt-dlp.exe"

    path.write_bytes(b"executable")

    return path


@pytest.fixture
def run_command(monkeypatch):
    run = Mock(
        return_value=subprocess.CompletedProcess(
            args=[],
            returncode=0,
            stdout=f"{VERSION}\n",
            stderr="",
        )
    )

    monkeypatch.setattr(
        "xenon.tools.ytdlp_locator.subprocess.run",
        run,
    )

    return run


@pytest.fixture
def which_command(monkeypatch):
    which = Mock(return_value=None)

    monkeypatch.setattr(
        "xenon.tools.ytdlp_locator.shutil.which",
        which,
    )

    return which


def test_installation_fields(executable):
    installation = YtDlpInstallation(
        executable_path=executable,
        version=VERSION,
        source="managed",
    )

    assert installation.executable_path == executable
    assert installation.version == VERSION
    assert installation.source == "managed"


def test_installation_is_immutable(executable):
    installation = YtDlpInstallation(
        executable_path=executable,
        version=VERSION,
        source="managed",
    )

    with pytest.raises(FrozenInstanceError):
        setattr(
            installation,
            "version",
            "2026.02.01",
        )


def test_validate_executable(
    executable,
    run_command,
):
    installation = YtDlpLocator._validate_executable(
        executable,
        "configured",
    )

    assert installation is not None

    assert installation.executable_path == (
        executable.resolve()
    )

    assert installation.version == VERSION
    assert installation.source == "configured"


def test_validation_command(
    executable,
    run_command,
):
    YtDlpLocator._validate_executable(
        executable,
        "managed",
    )

    run_command.assert_called_once_with(
        [
            str(executable.resolve()),
            "--ignore-config",
            "--version",
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=5,
        creationflags=subprocess.CREATE_NO_WINDOW,
        check=False,
    )


def test_missing_executable(
    tmp_path,
    run_command,
):
    installation = YtDlpLocator._validate_executable(
        tmp_path / "missing.exe",
        "configured",
    )

    assert installation is None

    run_command.assert_not_called()


def test_directory_is_not_executable(
    tmp_path,
    run_command,
):
    installation = YtDlpLocator._validate_executable(
        tmp_path,
        "configured",
    )

    assert installation is None

    run_command.assert_not_called()


@pytest.mark.parametrize(
    "version",
    [
        "2025.12.31",
        "2026.01.01",
        "2026.01.15.123456",
        "2026.01.15-dev",
        "2026.01.15+custom",
    ],
)
def test_valid_version(
    executable,
    run_command,
    version,
):
    run_command.return_value.stdout = version

    installation = YtDlpLocator._validate_executable(
        executable,
        "managed",
    )

    assert installation is not None
    assert installation.version == version


@pytest.mark.parametrize(
    "version",
    [
        "",
        " ",
        "unknown",
        "1.0.0",
        "yt-dlp version 2026.01.15",
        "ffmpeg version 8.0",
        "2026.01.15\nunexpected output",
        "2026.01.15 unexpected output",
        "2026.01",
        "2026.1.1",
    ],
)
def test_invalid_version(
    executable,
    run_command,
    version,
):
    run_command.return_value.stdout = version

    installation = YtDlpLocator._validate_executable(
        executable,
        "managed",
    )

    assert installation is None


def test_version_whitespace_removed(
    executable,
    run_command,
):
    run_command.return_value.stdout = (
        f"  {VERSION}\r\n"
    )

    installation = YtDlpLocator._validate_executable(
        executable,
        "managed",
    )

    assert installation is not None
    assert installation.version == VERSION


@pytest.mark.parametrize(
    "returncode",
    [1, 2, -1],
)
def test_nonzero_exit_code(
    executable,
    run_command,
    returncode,
):
    run_command.return_value.returncode = returncode

    installation = YtDlpLocator._validate_executable(
        executable,
        "managed",
    )

    assert installation is None


@pytest.mark.parametrize(
    "error",
    [
        OSError("execution failed"),
        PermissionError("access denied"),
        FileNotFoundError("executable missing"),
        subprocess.TimeoutExpired(
            cmd="yt-dlp.exe",
            timeout=5,
        ),
    ],
)
def test_execution_failure(
    executable,
    run_command,
    error,
):
    run_command.side_effect = error

    installation = YtDlpLocator._validate_executable(
        executable,
        "managed",
    )

    assert installation is None


def test_configured_installation_preferred(
    executable,
    tmp_path,
    run_command,
    which_command,
):
    managed = tmp_path / "managed"
    managed.mkdir()

    (managed / "yt-dlp.exe").write_bytes(
        b"managed executable"
    )

    locator = YtDlpLocator(
        managed_directory=managed,
        configured_path=executable,
    )

    installation = locator.locate()

    assert installation is not None

    assert installation.source == "configured"

    assert installation.executable_path == (
        executable.resolve()
    )

    run_command.assert_called_once()
    which_command.assert_not_called()


def test_managed_installation_used(
    executable,
    run_command,
    which_command,
):
    locator = YtDlpLocator(
        managed_directory=executable.parent,
    )

    installation = locator.locate()

    assert installation is not None
    assert installation.source == "managed"

    assert installation.executable_path == (
        executable.resolve()
    )

    which_command.assert_not_called()


def test_missing_configured_installation_falls_back(
    executable,
    tmp_path,
    run_command,
    which_command,
):
    locator = YtDlpLocator(
        managed_directory=executable.parent,
        configured_path=tmp_path / "missing.exe",
    )

    installation = locator.locate()

    assert installation is not None
    assert installation.source == "managed"

    run_command.assert_called_once()
    which_command.assert_not_called()


def test_invalid_configured_installation_falls_back(
    executable,
    tmp_path,
    run_command,
    which_command,
):
    configured = tmp_path / "configured.exe"

    configured.write_bytes(b"invalid executable")

    run_command.side_effect = [
        subprocess.CompletedProcess(
            args=[],
            returncode=1,
            stdout="",
            stderr="invalid executable",
        ),
        subprocess.CompletedProcess(
            args=[],
            returncode=0,
            stdout=VERSION,
            stderr="",
        ),
    ]

    locator = YtDlpLocator(
        managed_directory=executable.parent,
        configured_path=configured,
    )

    installation = locator.locate()

    assert installation is not None
    assert installation.source == "managed"

    assert run_command.call_count == 2

    which_command.assert_not_called()


def test_path_installation_used(
    executable,
    tmp_path,
    run_command,
    which_command,
):
    which_command.return_value = str(executable)

    locator = YtDlpLocator(
        managed_directory=tmp_path / "missing",
    )

    installation = locator.locate()

    assert installation is not None
    assert installation.source == "path"

    assert installation.executable_path == (
        executable.resolve()
    )

    which_command.assert_called_once_with(
        "yt-dlp.exe"
    )


def test_managed_installation_preferred_over_path(
    executable,
    run_command,
    which_command,
):
    which_command.return_value = str(executable)

    locator = YtDlpLocator(
        managed_directory=executable.parent,
    )

    installation = locator.locate()

    assert installation is not None
    assert installation.source == "managed"

    which_command.assert_not_called()


def test_invalid_managed_installation_falls_back(
    executable,
    tmp_path,
    run_command,
    which_command,
):
    managed = tmp_path / "managed"
    managed.mkdir()

    (managed / "yt-dlp.exe").write_bytes(
        b"invalid executable"
    )

    which_command.return_value = str(executable)

    run_command.side_effect = [
        subprocess.CompletedProcess(
            args=[],
            returncode=1,
            stdout="",
            stderr="invalid executable",
        ),
        subprocess.CompletedProcess(
            args=[],
            returncode=0,
            stdout=VERSION,
            stderr="",
        ),
    ]

    locator = YtDlpLocator(
        managed_directory=managed,
    )

    installation = locator.locate()

    assert installation is not None
    assert installation.source == "path"

    assert run_command.call_count == 2


def test_invalid_path_installation(
    executable,
    tmp_path,
    run_command,
    which_command,
):
    which_command.return_value = str(executable)

    run_command.return_value.returncode = 1

    locator = YtDlpLocator(
        managed_directory=tmp_path / "missing",
    )

    assert locator.locate() is None


def test_missing_path_installation(
    tmp_path,
    run_command,
    which_command,
):
    which_command.return_value = str(
        tmp_path / "missing.exe"
    )

    locator = YtDlpLocator(
        managed_directory=tmp_path / "managed",
    )

    assert locator.locate() is None

    run_command.assert_not_called()


def test_no_installation_found(
    tmp_path,
    run_command,
    which_command,
):
    locator = YtDlpLocator(
        managed_directory=tmp_path / "managed",
        configured_path=tmp_path / "configured.exe",
    )

    assert locator.locate() is None

    run_command.assert_not_called()

    which_command.assert_called_once_with(
        "yt-dlp.exe"
    )