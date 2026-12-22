import hashlib
from pathlib import Path
from threading import Event
from unittest.mock import Mock

import pytest

from xenon.core.errors import (
    OperationCancelledError,
    OperationError,
)
from xenon.core.workers import TaskContext
from xenon.tools import installer


@pytest.mark.parametrize("tool", ["ffmpeg", "yt-dlp"])
@pytest.mark.parametrize(
    "outcome", ["invalid", "cancelled", "success"]
)
def test_staged_installation(
    tmp_path, monkeypatch, tool, outcome
):
    root = tmp_path / "tools"
    cancellation = Event()
    progress = Mock()
    context = TaskContext(cancellation, progress)

    payload = b"synthetic executable"
    digest = hashlib.sha256(payload).hexdigest()

    def download(context, url, destination, limit):
        if destination.name == "checksum":
            text = digest
            if tool == "yt-dlp":
                text += "  yt-dlp.exe"
            data = text.encode("utf-8")
        else:
            data = payload

        destination.write_bytes(data)
        return hashlib.sha256(data).hexdigest()

    def extract_pair(context, archive, destination):
        destination.mkdir()
        (destination / "ffmpeg.exe").write_bytes(payload)
        (destination / "ffprobe.exe").write_bytes(payload)

    def validate(path, source):
        assert path.exists()
        assert not (root / tool).exists()

        if outcome == "invalid":
            return None

        if outcome == "cancelled":
            cancellation.set()

        return object()

    monkeypatch.setattr(installer, "download", download)
    monkeypatch.setattr(installer, "extract_pair", extract_pair)

    monkeypatch.setattr(
        installer.FFmpegLocator,
        "_validate_directory",
        staticmethod(validate),
    )

    monkeypatch.setattr(
        installer.YtDlpLocator,
        "_validate_executable",
        staticmethod(validate),
    )

    if outcome == "invalid":
        with pytest.raises(OperationError, match="validation"):
            installer.install(context, root, tool)

    elif outcome == "cancelled":
        with pytest.raises(OperationCancelledError):
            installer.install(context, root, tool)

    else:
        result = installer.install(context, root, tool)

        assert result == root / tool

        if tool == "ffmpeg":
            assert (result / "bin" / "ffmpeg.exe").is_file()
            assert (result / "bin" / "ffprobe.exe").is_file()
        else:
            assert (result / "yt-dlp.exe").is_file()

        progress.assert_called_with(100)

    assert not list(root.glob(".install-*"))

    if outcome != "success":
        assert not (root / tool).exists()
