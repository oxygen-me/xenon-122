"""Tests for restart-bound dependency configuration."""

from pathlib import Path
from unittest.mock import Mock

import pytest

from xenon.core.errors import ConfigurationError
from xenon.core.settings import ApplicationSettings
from xenon.core.settings_persistence import SettingsStore
from xenon.services.settings import SettingsService


def test_loads_saved_settings():
    store = Mock(spec=SettingsStore)
    settings = ApplicationSettings(ffmpeg_directory=Path(r'C:\Tools'))
    store.load.return_value = settings
    service = SettingsService(store)
    assert service.active == service.saved == settings
    assert service.startup_error is None
    assert not service.restart_required


def test_save_requires_restart(tmp_path):
    store = SettingsStore(tmp_path / 'settings.json')
    service = SettingsService(store)
    settings = ApplicationSettings(ytdlp_path=Path(r'C:\Tools\yt-dlp.exe'))
    service.save(settings)
    assert service.active == ApplicationSettings()
    assert service.saved == settings
    assert service.restart_required
    restarted = SettingsService(store)
    assert restarted.active == settings
    assert not restarted.restart_required


def test_revert_clears_restart_required():
    store = Mock(spec=SettingsStore)
    store.load.return_value = ApplicationSettings()
    service = SettingsService(store)
    service.save(ApplicationSettings(ffmpeg_directory=Path(r'C:\Tools')))
    service.save(service.active)
    assert not service.restart_required


def test_failed_save_preserves_state():
    store = Mock(spec=SettingsStore)
    store.load.return_value = ApplicationSettings()
    store.save.side_effect = ConfigurationError('save failed')
    service = SettingsService(store)
    with pytest.raises(ConfigurationError):
        service.save(ApplicationSettings(ffmpeg_directory=Path(r'C:\Tools')))
    assert service.saved == service.active
    assert not service.restart_required


def test_invalid_configuration_preserved(tmp_path):
    path = tmp_path / 'settings.json'
    path.write_bytes(b'invalid')
    service = SettingsService(SettingsStore(path))
    assert service.active == ApplicationSettings()
    assert service.startup_error
    with pytest.raises(ConfigurationError):
        service.save(ApplicationSettings())
    assert path.read_bytes() == b'invalid'
