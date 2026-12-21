"""Tests for yt-dlp exception inheritance."""

import pytest

from xenon.core.errors import (
    ExternalToolError,
    OperationError,
    XenonError,
    YtDlpError,
    YtDlpExecutionError,
    YtDlpExtractionError,
    YtDlpNotFoundError,
    YtDlpParseError,
    YtDlpVerificationError,
)


@pytest.mark.parametrize(
    "error_type",
    [
        YtDlpError,
        YtDlpNotFoundError,
        YtDlpExecutionError,
        YtDlpExtractionError,
        YtDlpParseError,
        YtDlpVerificationError,
    ],
)
def test_ytdlp_error_hierarchy(error_type):
    error = error_type("operation failed")

    assert isinstance(error, YtDlpError)
    assert isinstance(error, ExternalToolError)
    assert isinstance(error, OperationError)
    assert isinstance(error, XenonError)

    assert str(error) == "operation failed"


def test_parse_error_is_extraction_error():
    assert issubclass(
        YtDlpParseError,
        YtDlpExtractionError,
    )


def test_verification_error_is_execution_error():
    assert issubclass(
        YtDlpVerificationError,
        YtDlpExecutionError,
    )