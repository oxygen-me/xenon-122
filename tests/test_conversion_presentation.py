"""Tests for conversion presentation helpers."""

import pytest

from xenon.engines.ffmpeg_output_formats import (
    OUTPUT_FORMATS,
)
from xenon.gui.conversion_presentation import (
    CONTAINER_OPTIONS,
    find_container_option,
    suggest_output_path,
)


@pytest.mark.parametrize(
    "option",
    CONTAINER_OPTIONS,
    ids=lambda option: option.extension,
)
def test_container_supported_by_backend(option):
    assert OUTPUT_FORMATS[option.extension] == option.muxer


def test_unique_extensions():
    extensions = [
        option.extension
        for option in CONTAINER_OPTIONS
    ]

    assert len(extensions) == len(set(extensions))


def test_find_container():
    option = find_container_option(".mp4")

    assert option is not None
    assert option.muxer == "mp4"


def test_find_container_case_insensitive():
    assert (
        find_container_option(".FLAC")
        == find_container_option(".flac")
    )


def test_unknown_container():
    assert find_container_option(".unknown") is None


def test_suggest_output_path(tmp_path):
    source = tmp_path / "video.mkv"

    option = find_container_option(".mp4")

    assert option is not None

    assert suggest_output_path(source, option) == (
        tmp_path / "video.converted.mp4"
    )


def test_same_input_and_output_container(tmp_path):
    source = tmp_path / "video.mp4"

    option = find_container_option(".mp4")

    assert option is not None

    destination = suggest_output_path(source, option)

    assert destination != source

    assert destination.name == "video.converted.mp4"


def test_existing_suggested_output(tmp_path):
    source = tmp_path / "video.mkv"

    existing = tmp_path / "video.converted.mp4"
    existing.write_bytes(b"existing")

    option = find_container_option(".mp4")

    assert option is not None

    assert suggest_output_path(source, option) == (
        tmp_path / "video.converted.2.mp4"
    )


def test_multiple_existing_outputs(tmp_path):
    source = tmp_path / "video.mkv"

    for name in (
        "video.converted.mp4",
        "video.converted.2.mp4",
        "video.converted.3.mp4",
    ):
        (tmp_path / name).write_bytes(b"existing")

    option = find_container_option(".mp4")

    assert option is not None

    assert suggest_output_path(source, option) == (
        tmp_path / "video.converted.4.mp4"
    )


def test_suggested_output_is_not_created(tmp_path):
    source = tmp_path / "video.mkv"

    option = find_container_option(".mp4")

    assert option is not None

    destination = suggest_output_path(source, option)

    assert not destination.exists()


def test_unicode_filename(tmp_path):
    source = tmp_path / "日本語.mkv"

    option = find_container_option(".mp4")

    assert option is not None

    assert suggest_output_path(source, option).name == (
        "日本語.converted.mp4"
    )


def test_multiple_filename_suffixes(tmp_path):
    source = tmp_path / "video.final.mkv"

    option = find_container_option(".mp4")

    assert option is not None

    assert suggest_output_path(source, option).name == (
        "video.final.converted.mp4"
    )