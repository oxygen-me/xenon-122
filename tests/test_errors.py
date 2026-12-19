
from xenon.core.errors import (
    XenonError,
    ValidationError,
    OperationError,
    ExternalToolError,
    FileOperationError,
    OperationCancelledError,
    ConfigurationError,
)


def test_all_application_errors_inherit_from_xenon_error() -> None:
    error_types = [
        ValidationError,
        OperationError,
        ExternalToolError,
        FileOperationError,
        OperationCancelledError,
        ConfigurationError,
    ]

    for error_type in error_types:
        assert issubclass(error_type, XenonError)


def test_external_tool_error_inheritance() -> None:
    assert issubclass(ExternalToolError, OperationError)


def test_file_operation_error_inheritance() -> None:
    assert issubclass(FileOperationError, OperationError)


def test_cancelled_operation_inheritance() -> None:
    assert issubclass(OperationCancelledError, OperationError)


def test_error_messages_are_preserved() -> None:
    error = ExternalToolError("FFmpeg failed.")

    assert str(error) == "FFmpeg failed."