"""Tests for download destination validation."""

from pathlib import Path

import pytest

from xenon.core.download_execution_validation import (
    resolve_download_destination,
    validate_download_destination,
)
from xenon.core.errors import (
    FileOperationError,
    ValidationError,
)


@pytest.fixture
def destination(tmp_path):
    return tmp_path.resolve() / "output.mp4"


def test_resolve_absolute_destination(destination):
    assert (
        resolve_download_destination(destination)
        == destination
    )


def test_resolve_relative_destination(
    tmp_path,
    monkeypatch,
):
    monkeypatch.chdir(tmp_path)

    assert resolve_download_destination(
        Path("output.mp4")
    ) == (
        tmp_path.resolve() / "output.mp4"
    )


def test_resolve_parent_components(tmp_path):
    directory = tmp_path / "media"
    directory.mkdir()

    destination = (
        directory / ".." / "output.mp4"
    )

    assert resolve_download_destination(
        destination
    ) == (
        tmp_path.resolve() / "output.mp4"
    )


def test_resolve_existing_destination(destination):
    destination.write_bytes(b"existing media")

    assert (
        resolve_download_destination(destination)
        == destination
    )

    assert destination.read_bytes() == (
        b"existing media"
    )


def test_resolve_missing_parent(tmp_path):
    destination = (
        tmp_path / "missing" / "output.mp4"
    )

    with pytest.raises(
        ValidationError,
        match="Unable to resolve",
    ):
        resolve_download_destination(
            destination
        )


@pytest.mark.parametrize(
    "path",
    [
        None,
        "",
        "output.mp4",
        123,
        True,
    ],
)
def test_resolve_invalid_path_type(path):
    with pytest.raises(ValidationError):
        resolve_download_destination(path)


@pytest.mark.parametrize(
    "path",
    [
        Path("."),
        Path("output"),
        Path("CON.mp4"),
        Path("NUL.mp4"),
        Path("output?.mp4"),
        Path("output*.mp4"),
        Path("output|file.mp4"),
    ],
)
def test_resolve_invalid_path(path):
    with pytest.raises(ValidationError):
        resolve_download_destination(path)


def test_resolve_failure(
    destination,
    monkeypatch,
):
    def fail(*args, **kwargs):
        raise PermissionError(
            "Unable to resolve parent."
        )

    monkeypatch.setattr(
        Path,
        "resolve",
        fail,
    )

    with pytest.raises(
        ValidationError,
        match="Unable to resolve",
    ):
        resolve_download_destination(
            destination
        )


def test_valid_destination(destination):
    validate_download_destination(destination)

    assert not destination.exists()


def test_relative_destination_rejected():
    with pytest.raises(
        ValidationError,
        match="must be absolute",
    ):
        validate_download_destination(
            Path("output.mp4")
        )


@pytest.mark.parametrize(
    "path",
    [
        None,
        "",
        "output.mp4",
        123,
        True,
    ],
)
def test_invalid_destination_type(path):
    with pytest.raises(ValidationError):
        validate_download_destination(path)


def test_destination_extension_required(tmp_path):
    with pytest.raises(
        ValidationError,
        match="extension",
    ):
        validate_download_destination(
            tmp_path / "output"
        )


def test_missing_destination_directory(tmp_path):
    destination = (
        tmp_path / "missing" / "output.mp4"
    )

    with pytest.raises(
        ValidationError,
        match="does not exist",
    ):
        validate_download_destination(
            destination
        )


def test_parent_is_file(tmp_path):
    parent = tmp_path / "media"
    parent.touch()

    with pytest.raises(ValidationError):
        validate_download_destination(
            parent / "output.mp4"
        )


def test_existing_destination_rejected(
    destination,
):
    destination.write_bytes(b"existing media")

    with pytest.raises(
        ValidationError,
        match="already exists",
    ):
        validate_download_destination(
            destination
        )


def test_existing_destination_allowed(
    destination,
):
    destination.write_bytes(b"existing media")

    validate_download_destination(
        destination,
        overwrite=True,
    )

    assert destination.read_bytes() == (
        b"existing media"
    )


@pytest.mark.parametrize(
    "overwrite",
    [True, False],
)
def test_directory_destination_rejected(
    destination,
    overwrite,
):
    destination.mkdir()

    with pytest.raises(
        ValidationError,
        match="regular file",
    ):
        validate_download_destination(
            destination,
            overwrite=overwrite,
        )


@pytest.mark.parametrize(
    "overwrite",
    [
        None,
        0,
        1,
        "true",
        [],
    ],
)
def test_invalid_overwrite_permission(
    destination,
    overwrite,
):
    with pytest.raises(
        ValidationError,
        match="boolean",
    ):
        validate_download_destination(
            destination,
            overwrite=overwrite,
        )


@pytest.mark.parametrize(
    "overwrite",
    [True, False],
)
def test_symbolic_link_destination_rejected(
    destination,
    monkeypatch,
    overwrite,
):
    original = Path.is_symlink

    def is_symlink(path):
        if path == destination:
            return True

        return original(path)

    monkeypatch.setattr(
        Path,
        "is_symlink",
        is_symlink,
    )

    with pytest.raises(
        ValidationError,
        match="symbolic link",
    ):
        validate_download_destination(
            destination,
            overwrite=overwrite,
        )


def test_destination_inspection_failure(
    destination,
    monkeypatch,
):
    def fail(path):
        raise PermissionError(
            "Unable to inspect directory."
        )

    monkeypatch.setattr(
        Path,
        "is_dir",
        fail,
    )

    with pytest.raises(
        FileOperationError,
        match="Unable to inspect",
    ):
        validate_download_destination(
            destination
        )


def test_resolve_does_not_resolve_final_component(
    destination,
    monkeypatch,
):
    original = Path.resolve
    resolved_paths = []

    def resolve(path, *args, **kwargs):
        resolved_paths.append(path)

        return original(
            path,
            *args,
            **kwargs,
        )

    monkeypatch.setattr(
        Path,
        "resolve",
        resolve,
    )

    result = resolve_download_destination(
        destination
    )

    assert result == destination
    assert destination not in resolved_paths
    assert destination.parent in resolved_paths