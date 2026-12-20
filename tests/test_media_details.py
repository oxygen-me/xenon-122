"""Tests for structured media presentation."""

import pytest

from unittest.mock import Mock

from PySide6.QtWidgets import QApplication

from xenon.core.media import (
    AudioStream,
    MediaFormat,
    MediaInfo,
    MediaStream,
    VideoStream,
)
from xenon.gui.components.media_details import MediaDetails


@pytest.fixture
def details(qt_app):
    widget = MediaDetails()

    yield widget

    widget.close()
    widget.deleteLater()


@pytest.fixture
def clipboard(monkeypatch):
    clipboard = Mock()

    monkeypatch.setattr(
        QApplication,
        "clipboard",
        staticmethod(lambda: clipboard),
    )

    return clipboard


def make_media(*streams, tags=None):
    return MediaInfo(
        format=MediaFormat(
            filename="example.mkv",
            format_name="matroska",
            duration=60.0,
            tags=tags or {},
        ),
        streams=streams,
    )


def properties(section):
    return {
        section.child(index).text(0):
        section.child(index).text(1)
        for index in range(section.childCount())
    }


def test_initially_empty(details):
    assert details.topLevelItemCount() == 0


def test_container_section(details):
    details.set_media(make_media())

    section = details.topLevelItem(0)

    assert section.text(0) == "container"
    assert properties(section)["file"] == "example.mkv"
    assert properties(section)["format"] == "matroska"
    assert properties(section)["duration"] == "00:01:00.000"


def test_video_properties(details):
    stream = VideoStream(
        index=0,
        codec_type="video",
        codec_name="hevc",
        width=1920,
        height=1080,
        frame_rate=24,
    )

    details.set_media(make_media(stream))

    section = details.topLevelItem(1)
    values = properties(section)

    assert section.text(0) == "stream 0 · video"
    assert values["codec"] == "hevc"
    assert values["resolution"] == "1920 × 1080"
    assert values["frame rate"] == "24 fps"


def test_audio_properties(details):
    stream = AudioStream(
        index=0,
        codec_type="audio",
        codec_name="aac",
        sample_rate=48000,
        channels=2,
    )

    details.set_media(make_media(stream))

    values = properties(details.topLevelItem(1))

    assert values["sample rate"] == "48,000 Hz"
    assert values["channels"] == "2"


def test_unknown_stream(details):
    stream = MediaStream(
        index=0,
        codec_type="data",
    )

    details.set_media(make_media(stream))

    assert details.topLevelItem(1).text(0) == (
        "stream 0 · data"
    )


def test_metadata(details):
    details.set_media(
        make_media(tags={"title": "Example"})
    )

    container = details.topLevelItem(0)

    metadata = container.child(
        container.childCount() - 1
    )

    assert metadata.text(0) == "metadata"
    assert metadata.child(0).text(0) == "title"
    assert metadata.child(0).text(1) == "Example"


def test_multiple_streams(details):
    details.set_media(
        make_media(
            VideoStream(index=0, codec_type="video"),
            AudioStream(index=1, codec_type="audio"),
        )
    )

    assert details.topLevelItemCount() == 3


def test_new_media_replaces_previous_results(details):
    details.set_media(
        make_media(
            VideoStream(index=0, codec_type="video")
        )
    )

    details.set_media(make_media())

    assert details.topLevelItemCount() == 1


def test_clear_results(details):
    details.set_media(make_media())
    details.clear()

    assert details.topLevelItemCount() == 0


def test_sections_expanded_by_default(details):
    details.set_media(
        make_media(
            VideoStream(index=0, codec_type="video")
        )
    )

    assert details.topLevelItem(0).isExpanded()
    assert details.topLevelItem(1).isExpanded()


def test_metadata_collapsed_by_default(details):
    details.set_media(
        make_media(tags={"title": "Example"})
    )

    container = details.topLevelItem(0)

    metadata = container.child(
        container.childCount() - 1
    )

    assert not metadata.isExpanded()


def test_copy_value(details, clipboard):
    details.set_media(make_media())

    item = details.topLevelItem(0).child(0)

    details.copy_value(item)

    clipboard.setText.assert_called_once_with(
        "example.mkv"
    )


def test_copy_property(details, clipboard):
    details.set_media(make_media())

    item = details.topLevelItem(0).child(0)

    details.copy_property(item)

    clipboard.setText.assert_called_once_with(
        "file: example.mkv"
    )


def test_copy_section(details, clipboard):
    details.set_media(make_media())

    item = details.topLevelItem(0).child(0)

    details.copy_section(item)

    clipboard.setText.assert_called_once()

    text = clipboard.setText.call_args.args[0]

    assert text.startswith("container\n")
    assert "    file: example.mkv" in text


def test_copy_all(details, clipboard):
    details.set_media(
        make_media(
            VideoStream(
                index=0,
                codec_type="video",
                codec_name="hevc",
            )
        )
    )

    details.copy_all()

    clipboard.setText.assert_called_once()

    text = clipboard.setText.call_args.args[0]

    assert "container\n" in text
    assert "stream 0 · video\n" in text
    assert "    codec: hevc" in text


def test_copy_empty_tree_preserves_clipboard(
    details,
    clipboard,
):
    details.copy_all()

    clipboard.setText.assert_not_called()