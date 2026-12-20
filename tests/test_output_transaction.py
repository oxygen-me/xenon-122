"""Tests for transactional media output management."""

from dataclasses import replace
from pathlib import Path

import pytest

from xenon.core.conversion import ConversionRequest
from xenon.core.errors import (
    FileOperationError,
    OperationCancelledError,
    ValidationError,
)
from xenon.tools.output_transaction import (
    OutputTransaction,
)


@pytest.fixture
def request_model(tmp_path):
    input_path = tmp_path / "input.mkv"

    input_path.write_bytes(b"original input")

    return ConversionRequest(
        input_path=input_path.resolve(),
        output_path=tmp_path.resolve() / "output.mp4",
    )


def test_relative_paths_rejected():
    request = ConversionRequest(
        input_path=Path("input.mkv"),
        output_path=Path("output.mp4"),
    )

    with pytest.raises(ValueError):
        OutputTransaction(request)


def test_temporary_path_before_enter(
    request_model,
):
    transaction = OutputTransaction(
        request_model
    )

    with pytest.raises(RuntimeError):
        _ = transaction.temporary_path


def test_execution_request_before_enter(
    request_model,
):
    transaction = OutputTransaction(
        request_model
    )

    with pytest.raises(RuntimeError):
        _ = transaction.execution_request


def test_commit_before_enter(request_model):
    transaction = OutputTransaction(
        request_model
    )

    with pytest.raises(RuntimeError):
        transaction.commit()


def test_temporary_directory_location(
    request_model,
):
    with OutputTransaction(request_model) as output:
        temporary_directory = (
            output.temporary_path.parent
        )

        assert temporary_directory.is_dir()

        assert (
            temporary_directory.parent
            == request_model.output_path.parent
        )

        assert temporary_directory.name.startswith(
            ".xenon-"
        )


def test_temporary_filename_preserved(
    request_model,
):
    with OutputTransaction(request_model) as output:
        assert (
            output.temporary_path.name
            == request_model.output_path.name
        )

        assert (
            output.temporary_path.suffix
            == ".mp4"
        )


def test_temporary_output_not_precreated(
    request_model,
):
    with OutputTransaction(request_model) as output:
        assert not output.temporary_path.exists()


def test_execution_request(request_model):
    request = replace(
        request_model,
        overwrite=True,
        container="mp4",
    )

    with OutputTransaction(request) as output:
        execution_request = output.execution_request

        assert (
            execution_request.output_path
            == output.temporary_path
        )

        assert (
            execution_request.input_path
            == request.input_path
        )

        assert execution_request.container == "mp4"
        assert not execution_request.overwrite
        assert request.overwrite


def test_successful_commit(request_model):
    with OutputTransaction(request_model) as output:
        output.temporary_path.write_bytes(
            b"converted media"
        )

        destination = output.commit()

        assert output.committed

        assert (
            destination
            == request_model.output_path
        )

        assert not output.temporary_path.exists()

    assert (
        request_model.output_path.read_bytes()
        == b"converted media"
    )


def test_commit_preserves_input(request_model):
    with OutputTransaction(request_model) as output:
        output.temporary_path.write_bytes(
            b"converted media"
        )

        output.commit()

    assert (
        request_model.input_path.read_bytes()
        == b"original input"
    )


def test_cleanup_after_commit(request_model):
    with OutputTransaction(request_model) as output:
        temporary_directory = (
            output.temporary_path.parent
        )

        output.temporary_path.write_bytes(
            b"converted media"
        )

        output.commit()

    assert not temporary_directory.exists()


def test_exit_without_commit(request_model):
    with OutputTransaction(request_model) as output:
        temporary_directory = (
            output.temporary_path.parent
        )

        output.temporary_path.write_bytes(
            b"partial media"
        )

    assert not temporary_directory.exists()
    assert not request_model.output_path.exists()
    assert not output.committed


def test_cleanup_after_exception(request_model):
    with pytest.raises(RuntimeError):
        with OutputTransaction(request_model) as output:
            temporary_directory = (
                output.temporary_path.parent
            )

            output.temporary_path.write_bytes(
                b"partial media"
            )

            raise RuntimeError("Conversion failed.")

    assert not temporary_directory.exists()
    assert not request_model.output_path.exists()


def test_cleanup_after_cancellation(request_model):
    with pytest.raises(OperationCancelledError):
        with OutputTransaction(request_model) as output:
            temporary_directory = (
                output.temporary_path.parent
            )

            output.temporary_path.write_bytes(
                b"partial media"
            )

            raise OperationCancelledError(
                "Conversion cancelled."
            )

    assert not temporary_directory.exists()
    assert not request_model.output_path.exists()


def test_missing_temporary_output(request_model):
    with OutputTransaction(request_model) as output:
        with pytest.raises(
            FileOperationError,
            match="missing or invalid",
        ):
            output.commit()

        assert not output.committed


def test_empty_temporary_output(request_model):
    with OutputTransaction(request_model) as output:
        output.temporary_path.touch()

        with pytest.raises(
            FileOperationError,
            match="empty",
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
        with OutputTransaction(request_model):
            pytest.fail(
                "Transaction should not have started."
            )

    assert (
        request_model.output_path.read_bytes()
        == b"existing media"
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

    with OutputTransaction(request) as output:
        output.temporary_path.write_bytes(
            b"converted media"
        )

        assert (
            request.output_path.read_bytes()
            == b"existing media"
        )

        output.commit()

    assert (
        request.output_path.read_bytes()
        == b"converted media"
    )


def test_failed_overwrite_preserves_destination(
    request_model,
):
    request_model.output_path.write_bytes(
        b"existing media"
    )

    request = replace(
        request_model,
        overwrite=True,
    )

    with pytest.raises(RuntimeError):
        with OutputTransaction(request) as output:
            output.temporary_path.write_bytes(
                b"partial media"
            )

            raise RuntimeError("Conversion failed.")

    assert (
        request.output_path.read_bytes()
        == b"existing media"
    )


def test_destination_created_during_conversion(
    request_model,
):
    with OutputTransaction(request_model) as output:
        output.temporary_path.write_bytes(
            b"converted media"
        )

        request_model.output_path.write_bytes(
            b"another application's media"
        )

        with pytest.raises(ValidationError):
            output.commit()

    assert (
        request_model.output_path.read_bytes()
        == b"another application's media"
    )


def test_destination_created_during_rename(
    request_model,
    monkeypatch,
):
    original_rename = Path.rename

    def rename(path, target):
        Path(target).write_bytes(
            b"another application's media"
        )

        return original_rename(path, target)

    monkeypatch.setattr(
        Path,
        "rename",
        rename,
    )

    with OutputTransaction(request_model) as output:
        output.temporary_path.write_bytes(
            b"converted media"
        )

        with pytest.raises(FileOperationError):
            output.commit()

    assert (
        request_model.output_path.read_bytes()
        == b"another application's media"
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

    def fail_replace(path, target):
        raise PermissionError(
            "Destination is locked."
        )

    monkeypatch.setattr(
        Path,
        "replace",
        fail_replace,
    )

    with OutputTransaction(request) as output:
        output.temporary_path.write_bytes(
            b"converted media"
        )

        with pytest.raises(FileOperationError):
            output.commit()

        assert not output.committed

    assert (
        request.output_path.read_bytes()
        == b"existing media"
    )


def test_duplicate_commit_rejected(request_model):
    with OutputTransaction(request_model) as output:
        output.temporary_path.write_bytes(
            b"converted media"
        )

        output.commit()

        with pytest.raises(RuntimeError):
            output.commit()


def test_commit_after_exit_rejected(request_model):
    with OutputTransaction(request_model) as output:
        output.temporary_path.write_bytes(
            b"partial media"
        )

    with pytest.raises(RuntimeError):
        output.commit()


def test_transaction_reuse_rejected(request_model):
    transaction = OutputTransaction(
        request_model
    )

    with transaction:
        pass

    with pytest.raises(RuntimeError):
        with transaction:
            pass


def test_independent_temporary_directories(
    request_model,
):
    with OutputTransaction(request_model) as first:
        with OutputTransaction(request_model) as second:
            assert (
                first.temporary_path.parent
                != second.temporary_path.parent
            )


def test_directory_creation_failure(
    request_model,
    monkeypatch,
):
    def fail_creation(*args, **kwargs):
        raise PermissionError(
            "Unable to create directory."
        )

    monkeypatch.setattr(
        "xenon.tools.output_transaction."
        "tempfile.TemporaryDirectory",
        fail_creation,
    )

    with pytest.raises(FileOperationError):
        with OutputTransaction(request_model):
            pass