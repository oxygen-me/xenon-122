"""Tests for transactional download output management."""

from dataclasses import replace
from pathlib import Path

import pytest

from xenon.core.download import DownloadRequest
from xenon.core.errors import (
    FileOperationError,
    OperationCancelledError,
    ValidationError,
)
from xenon.tools.download_output_transaction import (
    DownloadOutputTransaction,
)


@pytest.fixture
def request_model(tmp_path):
    return DownloadRequest(
        url="https://example.com/media",
        output_path=(
            tmp_path.resolve() / "video.mp4"
        ),
    )


def test_destination_before_enter(request_model):
    transaction = DownloadOutputTransaction(
        request_model
    )

    assert (
        transaction.destination
        == request_model.output_path
    )

    assert not transaction.committed


def test_relative_destination(
    request_model,
    tmp_path,
    monkeypatch,
):
    monkeypatch.chdir(tmp_path)

    request = replace(
        request_model,
        output_path=Path("video.mp4"),
    )

    transaction = DownloadOutputTransaction(
        request
    )

    assert (
        transaction.destination
        == tmp_path.resolve() / "video.mp4"
    )


def test_invalid_request(request_model):
    request = replace(
        request_model,
        url="invalid",
    )

    with pytest.raises(ValidationError):
        DownloadOutputTransaction(request)


def test_staging_directory_before_enter(
    request_model,
):
    transaction = DownloadOutputTransaction(
        request_model
    )

    with pytest.raises(RuntimeError):
        _ = transaction.staging_directory


def test_temporary_path_before_enter(
    request_model,
):
    transaction = DownloadOutputTransaction(
        request_model
    )

    with pytest.raises(RuntimeError):
        _ = transaction.temporary_path


def test_source_path_before_enter(request_model):
    transaction = DownloadOutputTransaction(
        request_model
    )

    with pytest.raises(RuntimeError):
        transaction.source_path(0, "mp4")


def test_commit_before_enter(request_model):
    transaction = DownloadOutputTransaction(
        request_model
    )

    with pytest.raises(RuntimeError):
        transaction.commit()


def test_staging_directory_location(
    request_model,
):
    with DownloadOutputTransaction(
        request_model
    ) as output:
        directory = output.staging_directory

        assert directory.is_dir()

        assert directory.parent == (
            request_model.output_path.parent
        )

        assert directory.name.startswith(
            ".xenon-download-"
        )


def test_temporary_output_location(
    request_model,
):
    with DownloadOutputTransaction(
        request_model
    ) as output:
        assert output.temporary_path == (
            output.staging_directory
            / "output.mp4"
        )


@pytest.mark.parametrize(
    "extension",
    [
        ".mp4",
        ".mkv",
        ".webm",
        ".mp3",
        ".flac",
        ".m4a",
        ".MP4",
    ],
)
def test_output_extension_preserved(
    request_model,
    extension,
):
    request = replace(
        request_model,
        output_path=(
            request_model.output_path.with_suffix(
                extension
            )
        ),
    )

    with DownloadOutputTransaction(
        request
    ) as output:
        assert (
            output.temporary_path.suffix
            == extension
        )


def test_temporary_output_not_precreated(
    request_model,
):
    with DownloadOutputTransaction(
        request_model
    ) as output:
        assert not output.temporary_path.exists()


@pytest.mark.parametrize(
    ("index", "extension", "expected"),
    [
        (0, "mp4", "source-0.mp4"),
        (1, "m4a", "source-1.m4a"),
        (2, "webm", "source-2.webm"),
        (0, ".mp4", "source-0.mp4"),
        (1, "M4A", "source-1.m4a"),
        (10, ".WEBM", "source-10.webm"),
        (0, "3gp", "source-0.3gp"),
        (0, "a" * 16, "source-0." + "a" * 16),
    ],
)
def test_source_path(
    request_model,
    index,
    extension,
    expected,
):
    with DownloadOutputTransaction(
        request_model
    ) as output:
        assert output.source_path(
            index,
            extension,
        ) == (
            output.staging_directory / expected
        )


@pytest.mark.parametrize(
    "index",
    [
        -1,
        -100,
        None,
        True,
        False,
        "0",
        0.0,
        1.5,
    ],
)
def test_invalid_source_index(
    request_model,
    index,
):
    with DownloadOutputTransaction(
        request_model
    ) as output:
        with pytest.raises(
            ValidationError,
            match="index",
        ):
            output.source_path(
                index,
                "mp4",
            )


@pytest.mark.parametrize(
    "extension",
    [
        None,
        "",
        ".",
        "..",
        "...mp4",
        "../mp4",
        "..\\mp4",
        "mp4/other",
        "mp4\\other",
        "mp4.exe",
        "mp4:stream",
        "mp4?",
        "mp4*",
        "mp4|",
        "mp4 ",
        " mp4",
        "mp4\n",
        "mp4\x00",
        "動画",
        123,
        True,
        "a" * 17,
    ],
)
def test_invalid_source_extension(
    request_model,
    extension,
):
    with DownloadOutputTransaction(
        request_model
    ) as output:
        with pytest.raises(
            ValidationError,
            match="extension",
        ):
            output.source_path(
                0,
                extension,
            )


def test_source_paths_are_deterministic(
    request_model,
):
    with DownloadOutputTransaction(
        request_model
    ) as output:
        assert (
            output.source_path(0, "mp4")
            == output.source_path(0, "mp4")
        )


def test_source_paths_are_independent(
    request_model,
):
    with DownloadOutputTransaction(
        request_model
    ) as output:
        first = output.source_path(
            0,
            "mp4",
        )

        second = output.source_path(
            1,
            "mp4",
        )

        assert first != second
        assert first != output.temporary_path
        assert second != output.temporary_path


def test_source_paths_not_precreated(
    request_model,
):
    with DownloadOutputTransaction(
        request_model
    ) as output:
        assert not output.source_path(
            0,
            "mp4",
        ).exists()


def test_successful_commit(request_model):
    with DownloadOutputTransaction(
        request_model
    ) as output:
        output.temporary_path.write_bytes(
            b"downloaded media"
        )

        destination = output.commit()

        assert output.committed

        assert (
            destination
            == request_model.output_path
        )

        assert not output.temporary_path.exists()

    assert destination.read_bytes() == (
        b"downloaded media"
    )


def test_cleanup_after_commit(request_model):
    with DownloadOutputTransaction(
        request_model
    ) as output:
        directory = output.staging_directory

        output.source_path(
            0,
            "mp4",
        ).write_bytes(b"video")

        output.source_path(
            1,
            "m4a",
        ).write_bytes(b"audio")

        output.temporary_path.write_bytes(
            b"merged media"
        )

        output.commit()

    assert not directory.exists()

    assert request_model.output_path.read_bytes() == (
        b"merged media"
    )


def test_exit_without_commit(request_model):
    with DownloadOutputTransaction(
        request_model
    ) as output:
        directory = output.staging_directory

        output.temporary_path.write_bytes(
            b"partial media"
        )

    assert not directory.exists()
    assert not request_model.output_path.exists()
    assert not output.committed


def test_cleanup_multiple_intermediate_files(
    request_model,
):
    with DownloadOutputTransaction(
        request_model
    ) as output:
        directory = output.staging_directory

        source = output.source_path(
            0,
            "mp4",
        )

        source.write_bytes(b"partial video")

        source.with_suffix(
            ".mp4.part"
        ).write_bytes(b"partial data")

        source.with_suffix(
            ".mp4.ytdl"
        ).write_bytes(b"download state")

        nested = directory / "fragments"
        nested.mkdir()

        (nested / "fragment-1").write_bytes(
            b"fragment"
        )

    assert not directory.exists()


@pytest.mark.parametrize(
    "exception_type",
    [
        RuntimeError,
        OperationCancelledError,
        FileOperationError,
    ],
)
def test_cleanup_after_exception(
    request_model,
    exception_type,
):
    with pytest.raises(exception_type):
        with DownloadOutputTransaction(
            request_model
        ) as output:
            directory = output.staging_directory

            output.source_path(
                0,
                "mp4",
            ).write_bytes(b"partial media")

            raise exception_type(
                "Download interrupted."
            )

    assert not directory.exists()
    assert not request_model.output_path.exists()


def test_missing_temporary_output(
    request_model,
):
    with DownloadOutputTransaction(
        request_model
    ) as output:
        with pytest.raises(
            FileOperationError,
            match="missing or invalid",
        ):
            output.commit()

        assert not output.committed


def test_empty_temporary_output(
    request_model,
):
    with DownloadOutputTransaction(
        request_model
    ) as output:
        output.temporary_path.touch()

        with pytest.raises(
            FileOperationError,
            match="empty",
        ):
            output.commit()

        assert not output.committed


def test_directory_temporary_output(
    request_model,
):
    with DownloadOutputTransaction(
        request_model
    ) as output:
        output.temporary_path.mkdir()

        with pytest.raises(
            FileOperationError,
            match="missing or invalid",
        ):
            output.commit()


def test_symbolic_link_temporary_output(
    request_model,
    monkeypatch,
):
    with DownloadOutputTransaction(
        request_model
    ) as output:
        output.temporary_path.write_bytes(
            b"media"
        )

        original = Path.is_symlink

        def is_symlink(path):
            if path == output.temporary_path:
                return True

            return original(path)

        with monkeypatch.context() as patch:
            patch.setattr(
                Path,
                "is_symlink",
                is_symlink,
            )

            with pytest.raises(
                FileOperationError,
                match="missing or invalid",
            ):
                output.commit()

        assert not output.committed


def test_existing_destination_rejected(
    request_model,
):
    request_model.output_path.write_bytes(
        b"existing media"
    )

    with pytest.raises(ValidationError):
        with DownloadOutputTransaction(
            request_model
        ):
            pytest.fail(
                "Transaction should not have started."
            )

    assert request_model.output_path.read_bytes() == (
        b"existing media"
    )


def test_overwrite_preserves_destination_until_commit(
    request_model,
):
    request_model.output_path.write_bytes(
        b"existing media"
    )

    request = replace(
        request_model,
        overwrite=True,
    )

    with DownloadOutputTransaction(
        request
    ) as output:
        output.temporary_path.write_bytes(
            b"downloaded media"
        )

        assert request.output_path.read_bytes() == (
            b"existing media"
        )

        output.commit()

    assert request.output_path.read_bytes() == (
        b"downloaded media"
    )


@pytest.mark.parametrize(
    "exception_type",
    [
        RuntimeError,
        OperationCancelledError,
    ],
)
def test_failed_overwrite_preserves_destination(
    request_model,
    exception_type,
):
    request_model.output_path.write_bytes(
        b"existing media"
    )

    request = replace(
        request_model,
        overwrite=True,
    )

    with pytest.raises(exception_type):
        with DownloadOutputTransaction(
            request
        ) as output:
            output.temporary_path.write_bytes(
                b"partial media"
            )

            raise exception_type(
                "Download interrupted."
            )

    assert request.output_path.read_bytes() == (
        b"existing media"
    )


def test_destination_created_during_download(
    request_model,
):
    with DownloadOutputTransaction(
        request_model
    ) as output:
        output.temporary_path.write_bytes(
            b"downloaded media"
        )

        request_model.output_path.write_bytes(
            b"another application's media"
        )

        with pytest.raises(ValidationError):
            output.commit()

    assert request_model.output_path.read_bytes() == (
        b"another application's media"
    )


def test_destination_created_during_rename(
    request_model,
    monkeypatch,
):
    original = Path.rename

    def rename(path, target):
        Path(target).write_bytes(
            b"another application's media"
        )

        return original(
            path,
            target,
        )

    monkeypatch.setattr(
        Path,
        "rename",
        rename,
    )

    with DownloadOutputTransaction(
        request_model
    ) as output:
        output.temporary_path.write_bytes(
            b"downloaded media"
        )

        with pytest.raises(FileOperationError):
            output.commit()

    assert request_model.output_path.read_bytes() == (
        b"another application's media"
    )


def test_commit_failure_preserves_destination(
    request_model,
    monkeypatch,
):
    request_model.output_path.write_bytes(
        b"existing media"
    )

    request = replace(
        request_model,
        overwrite=True,
    )

    def fail(path, target):
        raise PermissionError(
            "Destination is locked."
        )

    monkeypatch.setattr(
        Path,
        "replace",
        fail,
    )

    with DownloadOutputTransaction(
        request
    ) as output:
        output.temporary_path.write_bytes(
            b"downloaded media"
        )

        with pytest.raises(
            FileOperationError,
            match="Unable to commit",
        ):
            output.commit()

        assert not output.committed

    assert request.output_path.read_bytes() == (
        b"existing media"
    )


def test_destination_becomes_directory(
    request_model,
):
    with DownloadOutputTransaction(
        request_model
    ) as output:
        output.temporary_path.write_bytes(
            b"downloaded media"
        )

        request_model.output_path.mkdir()

        with pytest.raises(
            ValidationError,
            match="regular file",
        ):
            output.commit()

    assert request_model.output_path.is_dir()


def test_duplicate_commit_rejected(
    request_model,
):
    with DownloadOutputTransaction(
        request_model
    ) as output:
        output.temporary_path.write_bytes(
            b"downloaded media"
        )

        output.commit()

        with pytest.raises(RuntimeError):
            output.commit()


def test_source_path_after_commit_rejected(
    request_model,
):
    with DownloadOutputTransaction(
        request_model
    ) as output:
        output.temporary_path.write_bytes(
            b"downloaded media"
        )

        output.commit()

        with pytest.raises(RuntimeError):
            output.source_path(
                0,
                "mp4",
            )


def test_commit_after_exit_rejected(
    request_model,
):
    with DownloadOutputTransaction(
        request_model
    ) as output:
        output.temporary_path.write_bytes(
            b"partial media"
        )

    with pytest.raises(RuntimeError):
        output.commit()


def test_source_path_after_exit_rejected(
    request_model,
):
    with DownloadOutputTransaction(
        request_model
    ) as output:
        pass

    with pytest.raises(RuntimeError):
        output.source_path(
            0,
            "mp4",
        )


def test_transaction_reuse_rejected(
    request_model,
):
    transaction = DownloadOutputTransaction(
        request_model
    )

    with transaction:
        pass

    with pytest.raises(RuntimeError):
        with transaction:
            pass


def test_nested_enter_rejected(request_model):
    transaction = DownloadOutputTransaction(
        request_model
    )

    with transaction:
        with pytest.raises(RuntimeError):
            with transaction:
                pass


def test_independent_staging_directories(
    request_model,
):
    with DownloadOutputTransaction(
        request_model
    ) as first:
        with DownloadOutputTransaction(
            request_model
        ) as second:
            assert (
                first.staging_directory
                != second.staging_directory
            )

            assert first.source_path(
                0,
                "mp4",
            ) != second.source_path(
                0,
                "mp4",
            )


def test_competing_transactions(
    request_model,
):
    with DownloadOutputTransaction(
        request_model
    ) as first:
        with DownloadOutputTransaction(
            request_model
        ) as second:
            first.temporary_path.write_bytes(
                b"first download"
            )

            second.temporary_path.write_bytes(
                b"second download"
            )

            first.commit()

            with pytest.raises(ValidationError):
                second.commit()

    assert request_model.output_path.read_bytes() == (
        b"first download"
    )


def test_directory_creation_failure(
    request_model,
    monkeypatch,
):
    def fail(*args, **kwargs):
        raise PermissionError(
            "Unable to create directory."
        )

    monkeypatch.setattr(
        "xenon.tools.download_output_transaction."
        "tempfile.TemporaryDirectory",
        fail,
    )

    with pytest.raises(
        FileOperationError,
        match="staging directory",
    ):
        with DownloadOutputTransaction(
            request_model
        ):
            pass


def test_request_is_not_modified(
    request_model,
):
    original_path = request_model.output_path

    with DownloadOutputTransaction(
        request_model
    ) as output:
        output.source_path(
            0,
            "mp4",
        )

    assert request_model.output_path == original_path
    assert not request_model.overwrite


@pytest.fixture
def failing_cleanup(monkeypatch):
    import tempfile

    original = tempfile.TemporaryDirectory.cleanup

    def fail(directory):
        original(directory)

        raise PermissionError(
            "Simulated cleanup failure."
        )

    monkeypatch.setattr(
        tempfile.TemporaryDirectory,
        "cleanup",
        fail,
    )


def test_cleanup_failure_without_commit(
    request_model,
    failing_cleanup,
):
    with pytest.raises(
        FileOperationError,
        match="Unable to clean up",
    ):
        with DownloadOutputTransaction(
            request_model
        ):
            pass


def test_cleanup_failure_preserves_original_exception(
    request_model,
    failing_cleanup,
    caplog,
):
    with pytest.raises(
        RuntimeError,
        match="Original failure",
    ):
        with DownloadOutputTransaction(
            request_model
        ):
            raise RuntimeError(
                "Original failure"
            )

    assert (
        "Unable to clean up staged download"
        in caplog.text
    )


def test_cleanup_failure_preserves_cancellation(
    request_model,
    failing_cleanup,
    caplog,
):
    with pytest.raises(
        OperationCancelledError,
        match="Download cancelled",
    ):
        with DownloadOutputTransaction(
            request_model
        ):
            raise OperationCancelledError(
                "Download cancelled"
            )

    assert (
        "Unable to clean up staged download"
        in caplog.text
    )


def test_cleanup_failure_after_commit(
    request_model,
    failing_cleanup,
    caplog,
):
    with DownloadOutputTransaction(
        request_model
    ) as output:
        output.temporary_path.write_bytes(
            b"downloaded media"
        )

        output.commit()

    assert output.committed

    assert request_model.output_path.read_bytes() == (
        b"downloaded media"
    )

    assert (
        "Unable to clean up staged download"
        in caplog.text
    )