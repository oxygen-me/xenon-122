"""Tests for FFmpeg executable validation."""

import subprocess
from pathlib import Path

import pytest

from xenon.tools.ffmpeg_locator import FFmpegLocator


@pytest.mark.parametrize("name", ["ffmpeg", "ffprobe"])
def test_valid_executable(monkeypatch, name):
    executable = Path(f"{name}.exe")

    def fake_run(*args, **kwargs):
        return subprocess.CompletedProcess(
            args=args[0],
            returncode=0,
            stdout=f"{name} version 9.1",
            stderr="",
        )

    monkeypatch.setattr(
        "xenon.tools.ffmpeg_locator.run_managed",
        fake_run,
    )

    assert FFmpegLocator._validate_executable(executable, name)


def test_rejects_nonzero_exit_code(monkeypatch):
    def fake_run(*args, **kwargs):
        return subprocess.CompletedProcess(
            args=args[0],
            returncode=1,
            stdout="ffmpeg version 9.1",
            stderr="Execution failed.",
        )

    monkeypatch.setattr(
        "xenon.tools.ffmpeg_locator.run_managed",
        fake_run,
    )

    assert not FFmpegLocator._validate_executable(
        Path("ffmpeg.exe"),
        "ffmpeg",
    )


def test_rejects_incorrect_executable(monkeypatch):
    def fake_run(*args, **kwargs):
        return subprocess.CompletedProcess(
            args=args[0],
            returncode=0,
            stdout="Unrelated application",
            stderr="",
        )

    monkeypatch.setattr(
        "xenon.tools.ffmpeg_locator.run_managed",
        fake_run,
    )

    assert not FFmpegLocator._validate_executable(
        Path("ffmpeg.exe"),
        "ffmpeg",
    )


def test_rejects_execution_error(monkeypatch):
    def fake_run(*args, **kwargs):
        raise OSError("Invalid executable")

    monkeypatch.setattr(
        "xenon.tools.ffmpeg_locator.run_managed",
        fake_run,
    )

    assert not FFmpegLocator._validate_executable(
        Path("ffmpeg.exe"),
        "ffmpeg",
    )


def test_rejects_timeout(monkeypatch):
    def fake_run(*args, **kwargs):
        raise subprocess.TimeoutExpired(
            cmd=args[0],
            timeout=5,
        )

    monkeypatch.setattr(
        "xenon.tools.ffmpeg_locator.run_managed",
        fake_run,
    )

    assert not FFmpegLocator._validate_executable(
        Path("ffmpeg.exe"),
        "ffmpeg",
    )