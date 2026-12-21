"""Tests for managed FFmpeg executable validation."""

import subprocess

from unittest.mock import Mock

import pytest

from xenon.tools.ffmpeg_locator import FFmpegLocator


@pytest.fixture
def capture(monkeypatch):
    capture = Mock(
        return_value=subprocess.CompletedProcess(
            args=[],
            returncode=0,
            stdout="ffmpeg version 9.1\n",
            stderr="",
        )
    )

    monkeypatch.setattr(
        "xenon.tools.ffmpeg_locator.run_managed",
        capture,
    )

    return capture


@pytest.mark.parametrize(
    "name",
    ["ffmpeg", "ffprobe"],
)
def test_valid_executable(
    tmp_path,
    capture,
    name,
):
    executable = tmp_path / f"{name}.exe"

    capture.return_value.stdout = (
        f"{name} version 9.1\n"
    )

    assert FFmpegLocator._validate_executable(
        executable,
        name,
    )


@pytest.mark.parametrize(
    "name",
    ["ffmpeg", "ffprobe"],
)
def test_validation_command(
    tmp_path,
    capture,
    name,
):
    executable = tmp_path / f"{name}.exe"

    FFmpegLocator._validate_executable(
        executable,
        name,
    )

    capture.assert_called_once_with(
        [str(executable), "-version"],
        timeout=5,
    )


@pytest.mark.parametrize(
    "returncode",
    [1, 2, 7, 255],
)
def test_nonzero_exit(
    tmp_path,
    capture,
    returncode,
):
    capture.return_value.returncode = returncode

    assert not FFmpegLocator._validate_executable(
        tmp_path / "ffmpeg.exe",
        "ffmpeg",
    )


@pytest.mark.parametrize(
    "output",
    [
        "",
        " ",
        "unrecognized output",
        "ffmpeg",
        "ffmpeg version",
        "ffprobe version 9.1",
        "FFmpeg version 9.1",
        " ffmpeg version 9.1",
    ],
)
def test_invalid_version_output(
    tmp_path,
    capture,
    output,
):
    capture.return_value.stdout = output

    assert not FFmpegLocator._validate_executable(
        tmp_path / "ffmpeg.exe",
        "ffmpeg",
    )


@pytest.mark.parametrize(
    "error",
    [
        OSError("Unable to execute"),
        FileNotFoundError("Executable missing"),
        PermissionError("Access denied"),
        subprocess.TimeoutExpired(
            cmd="ffmpeg",
            timeout=5,
        ),
    ],
)
def test_execution_failure(
    tmp_path,
    capture,
    error,
):
    capture.side_effect = error

    assert not FFmpegLocator._validate_executable(
        tmp_path / "ffmpeg.exe",
        "ffmpeg",
    )


def test_valid_output_with_stderr(
    tmp_path,
    capture,
):
    capture.return_value.stderr = (
        "Example warning"
    )

    assert FFmpegLocator._validate_executable(
        tmp_path / "ffmpeg.exe",
        "ffmpeg",
    )


def test_rejects_wrong_executable(
    tmp_path,
    capture,
):
    capture.return_value.stdout = (
        "ffmpeg version 9.1\n"
    )

    assert not FFmpegLocator._validate_executable(
        tmp_path / "ffprobe.exe",
        "ffprobe",
    )