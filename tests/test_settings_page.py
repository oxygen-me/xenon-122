from pathlib import Path
from unittest.mock import Mock

import pytest

from xenon.core.errors import ConfigurationError
from xenon.core.events import EventBus
from xenon.core.settings import ApplicationSettings
from xenon.core.settings_persistence import SettingsStore
from xenon.core.tool_availability import FFmpegAvailability, YtDlpAvailability
from xenon.gui.pages.settings import SettingsPage
from xenon.services.settings import SettingsService


@pytest.fixture
def context(qtbot):
    store = Mock(spec=SettingsStore)
    store.load.return_value = ApplicationSettings()
    service = SettingsService(store)
    page = SettingsPage(service, EventBus(), Mock(availability=FFmpegAvailability()), Mock(availability=YtDlpAvailability()))
    qtbot.addWidget(page)
    yield page, service, store
    page.dispose()


def test_save_pending(context):
    page, service, store = context
    page._ffmpeg_path.setText(r'C:\Tools')
    page._save_button.click()
    assert service.saved.ffmpeg_directory == Path(r'C:\Tools')
    assert service.active == ApplicationSettings()
    assert 'Restart required' in page._notice.text()
    store.save.assert_called_once_with(service.saved)


def test_defaults_and_revert_do_not_save(context):
    page, service, store = context
    page._ffmpeg_path.setText(r'C:\Tools')
    page._defaults_button.click()
    assert not page._ffmpeg_path.text()
    page._ytdlp_path.setText(r'C:\Tools\yt-dlp.exe')
    page._revert_button.click()
    assert not page._ytdlp_path.text()
    store.save.assert_not_called()


def test_failed_save(context):
    page, service, store = context
    store.save.side_effect = ConfigurationError('save failed')
    page._ffmpeg_path.setText(r'C:\Tools')
    page._save_button.click()
    assert page._feedback.text() == 'save failed'
    assert service.saved == service.active
    assert page._ffmpeg_path.text() == r'C:\Tools'


def test_dispose(context):
    page, _, _ = context
    page.dispose()
    assert all(not subscription.active for subscription in page._subscriptions)
