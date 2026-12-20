
import pytest

from pathlib import Path

from xenon.tools.ffmpeg_locator import FFmpegLocator

@pytest.fixture(autouse=True)
def mock_executable_validation(monkeypatch):
    monkeypatch.setattr(
        FFmpegLocator,
        "_validate_executable",
        staticmethod(lambda executable, expected_name: True),
    )


def create_installation(directory: Path) -> None:
    directory.mkdir(parents=True, exist_ok=True)

    (directory / "ffmpeg.exe").touch()
    (directory / "ffprobe.exe").touch()


def test_locates_configured_installation(tmp_path):
    configured = tmp_path / "configured"
    managed = tmp_path / "managed"

    create_installation(configured)
    create_installation(managed)

    locator = FFmpegLocator(
        managed_directory=managed,
        configured_directory=configured,
    )

    installation = locator.locate()

    assert installation is not None
    assert installation.source == "configured"
    assert installation.directory == configured


def test_falls_back_to_managed_installation(tmp_path):
    managed = tmp_path / "managed"
    create_installation(managed)

    locator = FFmpegLocator(
        managed_directory=managed,
    )

    installation = locator.locate()

    assert installation is not None
    assert installation.source == "managed"


def test_rejects_incomplete_installation(tmp_path, monkeypatch):
    managed = tmp_path / "managed"
    managed.mkdir()

    (managed / "ffmpeg.exe").touch()

    monkeypatch.setattr(
        "xenon.tools.ffmpeg_locator.shutil.which",
        lambda executable: None,
    )

    locator = FFmpegLocator(managed_directory=managed)

    assert locator.locate() is None


def test_configured_installation_takes_priority(tmp_path):
    configured = tmp_path / "configured"
    managed = tmp_path / "managed"

    create_installation(configured)
    create_installation(managed)

    locator = FFmpegLocator(
        managed_directory=managed,
        configured_directory=configured,
    )

    installation = locator.locate()

    assert installation is not None
    assert installation.source == "configured"


def test_missing_installations_return_none(tmp_path, monkeypatch):
    managed = tmp_path / "missing"

    monkeypatch.setattr(
        "xenon.tools.ffmpeg_locator.shutil.which",
        lambda executable: None,
    )

    locator = FFmpegLocator(managed_directory=managed)

    assert locator.locate() is None
