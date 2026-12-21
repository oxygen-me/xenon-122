"""Tests for the conversion workspace."""

from pathlib import Path
from unittest.mock import Mock

import pytest

from PySide6.QtCore import QMimeData, QUrl
from PySide6.QtWidgets import QFileDialog

from xenon.core.conversion import (
    AudioOptions,
    ConversionRequest,
    StreamMode,
    SubtitleOptions,
    VideoOptions,
)
from xenon.core.errors import ValidationError
from xenon.gui.conversion_presentation import (
    CONTAINER_OPTIONS,
)
from xenon.gui.pages.convert import ConvertPage


@pytest.fixture
def page(qt_app):
    page = ConvertPage()

    yield page

    page.close()
    page.deleteLater()


@pytest.fixture
def input_path(tmp_path):
    path = tmp_path / "input.mkv"

    path.write_bytes(b"input media")

    return path


def select_container(page, extension):
    index = next(
        index
        for index, option in enumerate(CONTAINER_OPTIONS)
        if option.extension == extension
    )

    page._container_combo.setCurrentIndex(index)


def make_drop_event(*urls):
    mime_data = QMimeData()
    mime_data.setUrls(list(urls))

    event = Mock()
    event.mimeData.return_value = mime_data

    return event


def test_initial_state(page):
    assert page.input_path is None
    assert page.output_path is None
    assert not page.output_is_custom

    assert page.container.extension == ".mp4"


def test_initial_controls(page):
    assert page._input_browse_button.isEnabled()
    assert page._container_combo.isEnabled()

    assert not page._output_browse_button.isEnabled()
    assert not page._reset_output_button.isEnabled()


def test_select_input(page, input_path):
    page.select_file(input_path)

    assert page.input_path == input_path.resolve()

    assert page._input_field.text() == str(
        input_path.resolve()
    )


def test_suggests_output(page, input_path):
    page.select_file(input_path)

    assert page.output_path == (
        input_path.parent / "input.converted.mp4"
    )

    assert not page.output_is_custom


def test_select_input_enables_output(page, input_path):
    page.select_file(input_path)

    assert page._output_browse_button.isEnabled()

    assert not page._reset_output_button.isEnabled()


def test_input_changed_signal(page, input_path):
    callback = Mock()

    page.input_changed.connect(callback)

    page.select_file(input_path)

    callback.assert_called_once_with(
        input_path.resolve()
    )


def test_output_changed_signal(page, input_path):
    callback = Mock()

    page.output_changed.connect(callback)

    page.select_file(input_path)

    callback.assert_called_once_with(
        page.output_path
    )


def test_missing_input_rejected(page, tmp_path):
    with pytest.raises(ValidationError):
        page.select_file(
            tmp_path / "missing.mkv"
        )

    assert page.input_path is None
    assert page.output_path is None


def test_directory_input_rejected(page, tmp_path):
    with pytest.raises(ValidationError):
        page.select_file(tmp_path)

    assert page.input_path is None


def test_failed_selection_preserves_input(
    page,
    input_path,
):
    page.select_file(input_path)

    original_output = page.output_path

    with pytest.raises(ValidationError):
        page.select_file(
            input_path.parent / "missing.mkv"
        )

    assert page.input_path == input_path
    assert page.output_path == original_output


def test_change_container(page, input_path):
    page.select_file(input_path)

    select_container(page, ".mkv")

    assert page.container.extension == ".mkv"

    assert page.output_path.name == (
        "input.converted.mkv"
    )


def test_container_selected_before_input(
    page,
    input_path,
):
    select_container(page, ".flac")

    page.select_file(input_path)

    assert page.output_path.suffix == ".flac"


def test_container_changed_signal(page):
    callback = Mock()

    page.container_changed.connect(callback)

    select_container(page, ".webm")

    callback.assert_called_once_with(
        page.container
    )


def test_custom_destination(
    page,
    input_path,
    tmp_path,
):
    page.select_file(input_path)

    destination = tmp_path / "custom.mp4"

    page.set_output_path(destination)

    assert page.output_path == destination
    assert page.output_is_custom

    assert page._reset_output_button.isEnabled()


def test_destination_without_extension(
    page,
    input_path,
    tmp_path,
):
    page.select_file(input_path)

    page.set_output_path(tmp_path / "custom")

    assert page.output_path.name == "custom.mp4"


def test_destination_extension_corrected(
    page,
    input_path,
    tmp_path,
):
    page.select_file(input_path)

    page.set_output_path(
        tmp_path / "custom.avi"
    )

    assert page.output_path.name == "custom.mp4"


def test_custom_destination_preserved_on_container_change(
    page,
    input_path,
    tmp_path,
):
    page.select_file(input_path)

    directory = tmp_path / "custom_directory"
    directory.mkdir()

    page.set_output_path(
        directory / "custom.mp4"
    )

    select_container(page, ".webm")

    assert page.output_path == (
        directory / "custom.webm"
    )

    assert page.output_is_custom


def test_reset_destination(
    page,
    input_path,
    tmp_path,
):
    page.select_file(input_path)

    suggested = page.output_path

    page.set_output_path(
        tmp_path / "custom.mp4"
    )

    page.reset_output_path()

    assert page.output_path == suggested
    assert not page.output_is_custom

    assert not page._reset_output_button.isEnabled()


def test_new_input_resets_custom_destination(
    page,
    input_path,
    tmp_path,
):
    page.select_file(input_path)

    page.set_output_path(
        tmp_path / "custom.mp4"
    )

    second_input = tmp_path / "second.mkv"
    second_input.write_bytes(b"second input")

    page.select_file(second_input)

    assert not page.output_is_custom

    assert page.output_path.name == (
        "second.converted.mp4"
    )


def test_output_requires_input(page, tmp_path):
    with pytest.raises(ValidationError):
        page.set_output_path(
            tmp_path / "output.mp4"
        )


def test_missing_output_directory(
    page,
    input_path,
    tmp_path,
):
    page.select_file(input_path)

    with pytest.raises(ValidationError):
        page.set_output_path(
            tmp_path / "missing" / "output.mp4"
        )


def test_output_cannot_replace_input(
    page,
    input_path,
):
    page.select_file(input_path)

    select_container(page, ".mkv")

    with pytest.raises(
        ValidationError,
        match="cannot replace",
    ):
        page.set_output_path(input_path)


def test_existing_destination_not_modified(
    page,
    input_path,
    tmp_path,
):
    page.select_file(input_path)

    destination = tmp_path / "existing.mp4"

    destination.write_bytes(b"existing media")

    page.set_output_path(destination)

    assert page.output_path == destination

    assert destination.read_bytes() == (
        b"existing media"
    )


def test_suggestion_avoids_existing_output(
    page,
    input_path,
):
    existing = input_path.parent / "input.converted.mp4"

    existing.write_bytes(b"existing media")

    page.select_file(input_path)

    assert page.output_path.name == (
        "input.converted.2.mp4"
    )


def test_browse_input(
    page,
    input_path,
    monkeypatch,
):
    monkeypatch.setattr(
        QFileDialog,
        "getOpenFileName",
        Mock(
            return_value=(str(input_path), "")
        ),
    )

    page._input_browse_button.click()

    assert page.input_path == input_path


def test_cancel_input_dialog(page, monkeypatch):
    monkeypatch.setattr(
        QFileDialog,
        "getOpenFileName",
        Mock(return_value=("", "")),
    )

    page._input_browse_button.click()

    assert page.input_path is None


def test_browse_output(
    page,
    input_path,
    tmp_path,
    monkeypatch,
):
    page.select_file(input_path)

    destination = tmp_path / "custom.mp4"

    monkeypatch.setattr(
        QFileDialog,
        "getSaveFileName",
        Mock(
            return_value=(str(destination), "")
        ),
    )

    page._output_browse_button.click()

    assert page.output_path == destination


def test_cancel_output_dialog(
    page,
    input_path,
    monkeypatch,
):
    page.select_file(input_path)

    original = page.output_path

    monkeypatch.setattr(
        QFileDialog,
        "getSaveFileName",
        Mock(return_value=("", "")),
    )

    page._output_browse_button.click()

    assert page.output_path == original
    assert not page.output_is_custom


def test_valid_dropped_file(page, input_path):
    event = make_drop_event(
        QUrl.fromLocalFile(str(input_path))
    )

    assert page._get_dropped_file(event) == input_path


def test_multiple_dropped_files(page, input_path):
    url = QUrl.fromLocalFile(str(input_path))

    event = make_drop_event(url, url)

    assert page._get_dropped_file(event) is None


def test_remote_url_rejected(page):
    event = make_drop_event(
        QUrl("https://example.com/video.mp4")
    )

    assert page._get_dropped_file(event) is None


def test_dropped_directory_rejected(page, tmp_path):
    event = make_drop_event(
        QUrl.fromLocalFile(str(tmp_path))
    )

    assert page._get_dropped_file(event) is None


def test_dropped_missing_file_rejected(page, tmp_path):
    event = make_drop_event(
        QUrl.fromLocalFile(
            str(tmp_path / "missing.mp4")
        )
    )

    assert page._get_dropped_file(event) is None


def test_drop_selects_input(page, input_path):
    event = make_drop_event(
        QUrl.fromLocalFile(str(input_path))
    )

    page.dropEvent(event)

    assert page.input_path == input_path

    event.acceptProposedAction.assert_called_once()


def test_invalid_drop_ignored(page):
    event = make_drop_event(
        QUrl("https://example.com/video.mp4")
    )

    page.dropEvent(event)

    assert page.input_path is None

    event.ignore.assert_called_once()


@pytest.mark.parametrize(
    "path",
    [
        Path(r"C:input.mp4"),
        Path(r"\\server\share\input.mp4"),
        Path("input.mp4:stream"),
    ],
)
def test_unsupported_input_path(page, path):
    with pytest.raises(ValidationError):
        page.select_file(path)


@pytest.mark.parametrize(
    "path",
    [
        Path(r"C:output.mp4"),
        Path(r"\\server\share\output.mp4"),
        Path("output.mp4:stream"),
        Path("NUL.mp4"),
    ],
)
def test_unsupported_output_path(
    page,
    input_path,
    path,
):
    page.select_file(input_path)

    with pytest.raises(ValidationError):
        page.set_output_path(path)


def test_build_request_requires_input(page):
    with pytest.raises(
        ValidationError,
        match="Select an input",
    ):
        page.build_request()


def test_build_default_request(page, input_path):
    page.select_file(input_path)

    request = page.build_request()

    assert isinstance(request, ConversionRequest)

    assert request.input_path == input_path.resolve()
    assert request.output_path == page.output_path
    assert request.container == "mp4"

    assert request.video == VideoOptions()
    assert request.audio == AudioOptions()
    assert request.subtitles == SubtitleOptions()

    assert request.preserve_metadata
    assert not request.overwrite


def test_build_request_uses_selected_container(
    page,
    input_path,
):
    page.select_file(input_path)

    select_container(page, ".mkv")

    request = page.build_request()

    assert request.container == "matroska"
    assert request.output_path.suffix == ".mkv"


def test_build_request_uses_custom_destination(
    page,
    input_path,
    tmp_path,
):
    page.select_file(input_path)

    destination = tmp_path / "custom.mp4"

    page.set_output_path(destination)

    assert (
        page.build_request().output_path
        == destination
    )


def test_build_request_video_options(
    page,
    input_path,
):
    page.select_file(input_path)

    panel = page._video_panel

    panel.set_mode(StreamMode.ENCODE)
    panel.set_encoder("libx264")

    panel._width.setValue(1280)
    panel._height.setValue(720)
    panel._quality.setValue(23)
    panel._preset_combo.setCurrentText("fast")

    request = page.build_request()

    assert request.video == VideoOptions(
        mode=StreamMode.ENCODE,
        encoder="libx264",
        quality=23,
        preset="fast",
        width=1280,
        height=720,
    )


def test_build_request_audio_options(
    page,
    input_path,
):
    page.select_file(input_path)

    panel = page._audio_panel

    panel.set_mode(StreamMode.ENCODE)
    panel.set_encoder("aac")

    panel._bit_rate.setValue(192)
    panel._sample_rate.setValue(48_000)
    panel._channels.setValue(2)

    request = page.build_request()

    assert request.audio == AudioOptions(
        mode=StreamMode.ENCODE,
        encoder="aac",
        bit_rate=192_000,
        sample_rate=48_000,
        channels=2,
    )


def test_build_request_subtitle_options(
    page,
    input_path,
):
    page.select_file(input_path)

    panel = page._subtitle_panel

    panel.set_mode(StreamMode.ENCODE)
    panel.set_encoder("mov_text")

    request = page.build_request()

    assert request.subtitles == SubtitleOptions(
        mode=StreamMode.ENCODE,
        encoder="mov_text",
    )


def test_build_request_discards_video(
    page,
    input_path,
):
    page.select_file(input_path)

    page._video_panel.set_mode(StreamMode.DISCARD)

    request = page.build_request()

    assert request.video.mode == StreamMode.DISCARD
    assert request.audio.mode == StreamMode.COPY


def test_build_request_discards_subtitles(
    page,
    input_path,
):
    page.select_file(input_path)

    page._subtitle_panel.set_mode(
        StreamMode.DISCARD
    )

    request = page.build_request()

    assert (
        request.subtitles.mode
        == StreamMode.DISCARD
    )


def test_build_request_rejects_all_discarded(
    page,
    input_path,
):
    page.select_file(input_path)

    page._video_panel.set_mode(StreamMode.DISCARD)
    page._audio_panel.set_mode(StreamMode.DISCARD)
    page._subtitle_panel.set_mode(StreamMode.DISCARD)

    with pytest.raises(ValidationError):
        page.build_request()


def test_build_request_without_metadata(
    page,
    input_path,
):
    page.select_file(input_path)

    page._preserve_metadata.setChecked(False)

    assert not page.build_request().preserve_metadata


def test_build_request_explicit_overwrite(
    page,
    input_path,
):
    page.select_file(input_path)

    request = page.build_request(overwrite=True)

    assert request.overwrite


def test_build_request_existing_output_no_overwrite(
    page,
    input_path,
    tmp_path,
):
    page.select_file(input_path)

    destination = tmp_path / "existing.mp4"
    destination.write_bytes(b"existing")

    page.set_output_path(destination)

    request = page.build_request()

    assert not request.overwrite

    assert destination.read_bytes() == b"existing"


def test_video_configuration_changed_signal(page):
    callback = Mock()

    page.configuration_changed.connect(callback)

    page._video_panel.set_mode(StreamMode.ENCODE)

    callback.assert_called_once_with()


def test_audio_configuration_changed_signal(page):
    callback = Mock()

    page.configuration_changed.connect(callback)

    page._audio_panel.set_mode(StreamMode.ENCODE)

    callback.assert_called_once_with()


def test_subtitle_configuration_changed_signal(page):
    callback = Mock()

    page.configuration_changed.connect(callback)

    page._subtitle_panel.set_mode(StreamMode.DISCARD)

    callback.assert_called_once_with()


def test_metadata_configuration_changed_signal(page):
    callback = Mock()

    page.configuration_changed.connect(callback)

    page._preserve_metadata.setChecked(False)

    callback.assert_called_once_with()


def test_build_request_does_not_create_output(
    page,
    input_path,
):
    page.select_file(input_path)

    request = page.build_request()

    assert not request.output_path.exists()


def test_configuration_snapshot_stable(
    page,
    input_path,
):
    page.select_file(input_path)

    assert (
        page._configuration_snapshot()
        == page._configuration_snapshot()
    )


def test_configuration_snapshot_tracks_metadata(
    page,
    input_path,
):
    page.select_file(input_path)

    previous = page._configuration_snapshot()

    page._preserve_metadata.setChecked(False)

    assert (
        page._configuration_snapshot()
        != previous
    )


def test_configuration_snapshot_tracks_destination(
    page,
    input_path,
    tmp_path,
):
    page.select_file(input_path)

    previous = page._configuration_snapshot()

    page.set_output_path(
        tmp_path / "custom.mp4"
    )

    assert (
        page._configuration_snapshot()
        != previous
    )


def test_configuration_snapshot_tracks_stream_mode(
    page,
    input_path,
):
    page.select_file(input_path)

    previous = page._configuration_snapshot()

    page._video_panel.set_mode(
        StreamMode.DISCARD
    )

    assert (
        page._configuration_snapshot()
        != previous
    )


def test_configuration_snapshot_ignores_inactive_bitrate(
    page,
    input_path,
):
    page.select_file(input_path)

    page._video_panel.set_mode(
        StreamMode.COPY
    )

    previous = page._configuration_snapshot()

    page._video_panel._bit_rate.setValue(2500)

    assert (
        page._configuration_snapshot()
        == previous
    )


def test_configuration_snapshot_tracks_active_bitrate(
    page,
    input_path,
):
    page.select_file(input_path)

    page._video_panel.set_mode(
        StreamMode.ENCODE
    )

    page._video_panel.set_encoder("libx264")

    previous = page._configuration_snapshot()

    page._video_panel._bit_rate.setValue(2500)

    assert (
        page._configuration_snapshot()
        != previous
    )


def test_configuration_snapshot_without_container(page):
    page._container_combo.setCurrentIndex(-1)

    snapshot = page._configuration_snapshot()

    assert snapshot[2] is None


def test_new_input_resets_video_parameters(
    page,
    input_path,
    tmp_path,
):
    page.select_file(input_path)

    panel = page._video_panel

    panel.set_mode(StreamMode.ENCODE)
    panel.set_encoder("libx265")

    panel._quality.setValue(24)
    panel._preset_combo.setCurrentText("slow")

    panel._width.setValue(1280)
    panel._height.setValue(720)
    panel._frame_rate.setValue(30)

    another = tmp_path / "another.mkv"
    another.write_bytes(b"another")

    page.select_file(another)

    assert panel.mode == StreamMode.COPY

    panel.set_mode(StreamMode.ENCODE)

    assert panel.options() == VideoOptions(
        mode=StreamMode.ENCODE,
        encoder="libx264",
    )


def test_new_input_resets_audio_parameters(
    page,
    input_path,
    tmp_path,
):
    page.select_file(input_path)

    panel = page._audio_panel

    panel.set_mode(StreamMode.ENCODE)
    panel.set_encoder("libmp3lame")

    panel._bit_rate.setValue(192)
    panel._sample_rate.setValue(48_000)
    panel._channels.setValue(2)

    another = tmp_path / "another.mkv"
    another.write_bytes(b"another")

    page.select_file(another)

    assert panel.mode == StreamMode.COPY

    panel.set_mode(StreamMode.ENCODE)

    assert panel.options() == AudioOptions(
        mode=StreamMode.ENCODE,
        encoder="aac",
    )


def test_new_input_resets_subtitle_mode(
    page,
    input_path,
    tmp_path,
):
    page.select_file(input_path)

    page._subtitle_panel.set_mode(
        StreamMode.DISCARD
    )

    another = tmp_path / "another.mkv"
    another.write_bytes(b"another")

    page.select_file(another)

    assert (
        page._subtitle_panel.mode
        == StreamMode.COPY
    )


def test_new_input_preserves_container(
    page,
    input_path,
    tmp_path,
):
    page.select_file(input_path)

    select_container(page, ".webm")

    another = tmp_path / "another.mkv"
    another.write_bytes(b"another")

    page.select_file(another)

    assert page.container.extension == ".webm"


def test_new_input_preserves_metadata_preference(
    page,
    input_path,
    tmp_path,
):
    page.select_file(input_path)

    page._preserve_metadata.setChecked(False)

    another = tmp_path / "another.mkv"
    another.write_bytes(b"another")

    page.select_file(another)

    assert not page._preserve_metadata.isChecked()


def test_invalid_input_preserves_stream_configuration(
    page,
    input_path,
    tmp_path,
):
    page.select_file(input_path)

    panel = page._video_panel

    panel.set_mode(StreamMode.ENCODE)
    panel.set_encoder("libx265")
    panel._quality.setValue(24)

    previous = page._configuration_snapshot()

    with pytest.raises(ValidationError):
        page.select_file(
            tmp_path / "missing.mkv"
        )

    assert (
        page._configuration_snapshot()
        == previous
    )


def test_reselecting_input_resets_parameters(
    page,
    input_path,
):
    page.select_file(input_path)

    panel = page._audio_panel

    panel.set_mode(StreamMode.ENCODE)
    panel._bit_rate.setValue(192)

    page.select_file(input_path)

    panel.set_mode(StreamMode.ENCODE)

    assert panel.options().bit_rate is None


def test_select_input_emits_configuration_once(
    page,
    input_path,
):
    callback = Mock()

    page.configuration_changed.connect(callback)

    page.select_file(input_path)

    callback.assert_called_once_with()


def test_select_input_updates_controls_once(
    page,
    input_path,
    monkeypatch,
):
    update = Mock(wraps=page._update_controls)

    monkeypatch.setattr(
        page,
        "_update_controls",
        update,
    )

    page.select_file(input_path)

    update.assert_called_once_with()


def test_destination_emits_configuration_once(
    page,
    input_path,
    tmp_path,
):
    page.select_file(input_path)

    callback = Mock()

    page.configuration_changed.connect(callback)

    page.set_output_path(
        tmp_path / "custom.mp4"
    )

    callback.assert_called_once_with()


def test_destination_updates_controls_once(
    page,
    input_path,
    tmp_path,
    monkeypatch,
):
    page.select_file(input_path)

    update = Mock(wraps=page._update_controls)

    monkeypatch.setattr(
        page,
        "_update_controls",
        update,
    )

    page.set_output_path(
        tmp_path / "custom.mp4"
    )

    update.assert_called_once_with()


def test_container_emits_configuration_once(
    page,
    input_path,
):
    page.select_file(input_path)

    callback = Mock()

    page.configuration_changed.connect(callback)

    select_container(page, ".webm")

    callback.assert_called_once_with()


def test_container_updates_controls_once(
    page,
    input_path,
    monkeypatch,
):
    page.select_file(input_path)

    update = Mock(wraps=page._update_controls)

    monkeypatch.setattr(
        page,
        "_update_controls",
        update,
    )

    select_container(page, ".webm")

    update.assert_called_once_with()


def test_unchanged_custom_destination_emits_nothing(
    page,
    input_path,
    tmp_path,
):
    page.select_file(input_path)

    destination = tmp_path / "custom.mp4"

    page.set_output_path(destination)

    configuration_changed = Mock()
    output_changed = Mock()

    page.configuration_changed.connect(
        configuration_changed
    )

    page.output_changed.connect(output_changed)

    page.set_output_path(destination)

    configuration_changed.assert_not_called()
    output_changed.assert_not_called()


def test_unchanged_suggested_destination_emits_nothing(
    page,
    input_path,
):
    page.select_file(input_path)

    configuration_changed = Mock()
    output_changed = Mock()

    page.configuration_changed.connect(
        configuration_changed
    )

    page.output_changed.connect(output_changed)

    page.reset_output_path()

    configuration_changed.assert_not_called()
    output_changed.assert_not_called()


def test_unchanged_encoder_inventory_emits_nothing(
    page,
):
    panel = page._video_panel

    callback = Mock()

    panel.options_changed.connect(callback)

    panel.set_encoders(
        panel.available_encoders
    )

    callback.assert_not_called()


def test_unchanged_container_inventory_emits_nothing(
    page,
):
    configuration_changed = Mock()
    container_changed = Mock()

    page.configuration_changed.connect(
        configuration_changed
    )

    page.container_changed.connect(
        container_changed
    )

    page._replace_containers(
        CONTAINER_OPTIONS
    )

    configuration_changed.assert_not_called()
    container_changed.assert_not_called()