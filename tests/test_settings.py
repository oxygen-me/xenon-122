from dataclasses import FrozenInstanceError
from pathlib import Path
from unittest.mock import patch

import pytest

from xenon.core.errors import ConfigurationError, ValidationError
from xenon.core.settings import ApplicationSettings, validate_settings
from xenon.core.settings_persistence import SettingsStore


def test_defaults(tmp_path):
    path = tmp_path / "settings.json"
    assert SettingsStore(path).load() == ApplicationSettings()
    assert not path.exists()


def test_immutable():
    with pytest.raises(FrozenInstanceError):
        ApplicationSettings().ffmpeg_directory = None


@pytest.mark.parametrize("settings", [
    ApplicationSettings(),
    ApplicationSettings(Path(r"C:\Tools\ffmpeg\bin"), Path(r"D:\Tools\yt-dlp.exe")),
])
def test_roundtrip(tmp_path, settings):
    path = tmp_path / "nested" / "settings.json"
    SettingsStore(path).save(settings)
    assert SettingsStore(path).load() == settings


@pytest.mark.parametrize("settings", [
    ApplicationSettings(ffmpeg_directory="C:\\Tools"),
    ApplicationSettings(ffmpeg_directory=Path("relative")),
    ApplicationSettings(ffmpeg_directory=Path(r"C:\Tools\..\bin")),
    ApplicationSettings(ffmpeg_directory=Path(r"\\server\share")),
    ApplicationSettings(ytdlp_path=Path(r"C:\Tools\NUL.exe")),
    ApplicationSettings(ytdlp_path=Path(r"C:\Tools\yt-dlp.txt")),
])
def test_invalid_settings(settings):
    with pytest.raises(ValidationError):
        validate_settings(settings)


@pytest.mark.parametrize("content", [
    b"", b"[]", b"\xff", b"{", b'{"version":2}',
    b'{"version":true,"ffmpeg_directory":null,"ytdlp_path":null}',
    b'{"version":1,"version":1,"ffmpeg_directory":null,"ytdlp_path":null}',
    b'{"version":1,"ffmpeg_directory":null}',
    b'{"version":1,"ffmpeg_directory":false,"ytdlp_path":null}',
    b'{"version":1,"ffmpeg_directory":"relative","ytdlp_path":null}',
])
def test_invalid_document_preserved(tmp_path, content):
    path = tmp_path / "settings.json"
    path.write_bytes(content)
    store = SettingsStore(path)
    with pytest.raises(ConfigurationError):
        store.load()
    with pytest.raises(ConfigurationError):
        store.save(ApplicationSettings())
    assert path.read_bytes() == content


def test_failed_replace(tmp_path):
    path = tmp_path / "settings.json"
    store = SettingsStore(path)
    store.save(ApplicationSettings())
    original = path.read_bytes()
    with patch("xenon.core.settings_persistence.os.replace", side_effect=PermissionError):
        with pytest.raises(ConfigurationError):
            store.save(ApplicationSettings(ffmpeg_directory=Path(r"C:\Tools")))
    assert path.read_bytes() == original
    assert not list(tmp_path.glob(".settings-*.tmp"))


def test_size_limit(tmp_path):
    path = tmp_path / "settings.json"
    store = SettingsStore(path)
    store.save(ApplicationSettings())
    with patch("xenon.core.settings_persistence.MAX_SETTINGS_BYTES", 8):
        with pytest.raises(ConfigurationError):
            store.load()
        with pytest.raises(ValidationError):
            store.save(ApplicationSettings())
