from pathlib import Path
from unittest.mock import Mock

import pytest
from PySide6.QtWidgets import QMessageBox

from xenon.core.errors import FileOperationError
from xenon.core.events import EventBus
from xenon.core.event_types import TaskFinished
from xenon.core.library import LibraryEntry, LibraryStatistics, LibraryQuery
from xenon.core.tasks import Task
from xenon.gui.pages.library import LibraryPage
from xenon.services.library import LibraryIndexResult


@pytest.fixture
def context(qtbot):
    service = Mock()
    entry = LibraryEntry(Path(r'C:\Media\example.mp4'), 100, 123)
    service.query.return_value = (entry,)
    service.statistics.return_value = LibraryStatistics(1, 0, 100)
    bus = EventBus()
    manager = Mock()
    page = LibraryPage(service, bus, manager)
    qtbot.addWidget(page)
    yield page, service, bus, manager, entry
    page.dispose()


def test_inventory(context):
    page, service, _, _, entry = context
    page.reload()
    service.query.assert_called_once_with(LibraryQuery())
    assert page._tree.topLevelItem(0).text(0) == entry.path.name


def test_search(context):
    page, service, *_ = context
    page._search.setText('example')
    page.reload()
    assert service.query.call_args.args[0].search == 'example'


def test_import_completion(context):
    page, service, bus, manager, entry = context
    task = Task(name='Import media')
    service.submit_import.return_value = task
    manager.get.return_value = task
    page.import_paths((entry.path,))
    assert not page._buttons[0].isEnabled()
    task.result = LibraryIndexResult(1, 0, 0, ())
    bus.publish(TaskFinished(task.id, 'COMPLETED'))
    assert page._buttons[0].isEnabled()
    assert page._tree.topLevelItemCount() == 1


@pytest.mark.parametrize('confirmed', [True, False])
def test_remove(context, monkeypatch, confirmed):
    page, service, _, _, entry = context
    page.reload()
    page._tree.topLevelItem(0).setSelected(True)
    service.remove.return_value = 1
    monkeypatch.setattr(QMessageBox, 'question', lambda *args: QMessageBox.StandardButton.Yes if confirmed else QMessageBox.StandardButton.No)
    page.remove_selected()
    if confirmed:
        service.remove.assert_called_once_with((entry.path,))
    else:
        service.remove.assert_not_called()


def test_dispose(context):
    page, service, *_ = context
    page.dispose()
    page.reload()
    service.query.assert_not_called()
    assert not any(s.active for s in page._subscriptions)


@pytest.mark.parametrize("action", ["inspect", "convert"])
def test_open_available(context, tmp_path, action):
    page, service, *_ = context
    path = tmp_path / "media.mp4"
    path.touch()
    service.query.return_value = (LibraryEntry(path, 0, 0),)
    page.reload()
    page._tree.topLevelItem(0).setSelected(True)
    callback = Mock()
    getattr(page, f"{action}_requested").connect(callback)
    getattr(page, f"_{action}_button").click()
    callback.assert_called_once_with(path)


@pytest.mark.parametrize("missing", [True, False])
def test_open_unavailable(context, tmp_path, missing):
    page, service, *_ = context
    path = tmp_path / "missing.mp4"
    service.query.return_value = (LibraryEntry(path, 0, 0, missing=missing),)
    page.reload()
    page._tree.topLevelItem(0).setSelected(True)
    callback = Mock()
    page.inspect_requested.connect(callback)
    assert page._inspect_button.isEnabled() == (not missing)
    page._inspect_button.click()
    callback.assert_not_called()
    if not missing:
        assert "Unable to open media" in page._feedback.text()


def test_open_multiple(context):
    page, service, _, _, entry = context
    service.query.return_value = (entry, LibraryEntry(entry.path.with_name("other.mp4"), 0, 0))
    page.reload()
    page._tree.selectAll()
    assert not page._inspect_button.isEnabled()
    assert not page._convert_button.isEnabled()


def test_reload_error_clears_old_tooltip(context):
    page, service, *_ = context
    page._feedback.setToolTip('old indexing failure')
    service.query.side_effect = FileOperationError('storage failed')
    page.reload()
    assert page._feedback.text() == 'storage failed'
    assert page._feedback.toolTip() == ''


def test_cancelled_index_reloads_inventory(context):
    page, service, bus, manager, entry = context
    task = Task(name='Import media')
    service.submit_import.return_value = task
    manager.get.return_value = task
    page.import_paths((entry.path,))
    bus.publish(TaskFinished(task.id, 'CANCELLED'))
    assert page._tree.topLevelItemCount() == 1
    assert page._buttons[0].isEnabled()


def test_double_click_dispatch(context, tmp_path):
    page, service, *_ = context
    path = tmp_path / 'media.mp4'
    path.touch()
    service.query.return_value = (LibraryEntry(path, 0, 0),)
    page.reload()
    item = page._tree.topLevelItem(0)
    item.setSelected(True)
    callback = Mock()
    page.inspect_requested.connect(callback)
    page._tree.itemDoubleClicked.emit(item, 0)
    callback.assert_called_once_with(path)
