from unittest.mock import Mock

import pytest

from xenon.tools.ffmpeg_locator import FFmpegLocator
from xenon.tools.ytdlp_locator import YtDlpLocator


@pytest.mark.parametrize("source", ["configured", "managed", "path"])
def test_ffmpeg_installation_requires_restart(
    tmp_path, monkeypatch, source
):
    directory = tmp_path / "ffmpeg" / "bin"

    configured = directory if source == "configured" else None

    which = Mock(
        side_effect=lambda name: (
            str(directory / name)
            if source == "path"
            else None
        )
    )

    monkeypatch.setattr(
        "xenon.tools.ffmpeg_locator.shutil.which",
        which,
    )

    monkeypatch.setattr(
        FFmpegLocator,
        "_validate_executable",
        staticmethod(lambda path, name: True),
    )

    locator = FFmpegLocator(
        managed_directory=directory,
        configured_directory=configured,
        freeze_missing_managed=True,
    )

    directory.mkdir(parents=True)
    (directory / "ffmpeg.exe").touch()
    (directory / "ffprobe.exe").touch()

    assert locator.locate() is None

    restarted = FFmpegLocator(
        managed_directory=directory,
        configured_directory=configured,
        freeze_missing_managed=True,
    )

    installation = restarted.locate()

    assert installation is not None
    assert installation.directory == directory.resolve()
    assert installation.source == (
        "configured" if source == "configured" else "managed"
    )


@pytest.mark.parametrize("source", ["configured", "managed", "path"])
def test_ytdlp_installation_requires_restart(
    tmp_path, monkeypatch, source
):
    directory = tmp_path / "yt-dlp"
    executable = directory / "yt-dlp.exe"

    configured = executable if source == "configured" else None

    monkeypatch.setattr(
        "xenon.tools.ytdlp_locator.shutil.which",
        Mock(
            return_value=(
                str(executable) if source == "path" else None
            )
        ),
    )

    monkeypatch.setattr(
        "xenon.tools.ytdlp_locator.run_managed",
        Mock(
            return_value=Mock(
                returncode=0,
                stdout="2026.01.15\n",
            )
        ),
    )

    locator = YtDlpLocator(
        managed_directory=directory,
        configured_path=configured,
        freeze_missing_managed=True,
    )

    directory.mkdir()
    executable.touch()

    assert locator.locate() is None

    restarted = YtDlpLocator(
        managed_directory=directory,
        configured_path=configured,
        freeze_missing_managed=True,
    )

    installation = restarted.locate()

    assert installation is not None
    assert installation.executable_path == executable.resolve()
    assert installation.source == (
        "configured" if source == "configured" else "managed"
    )
