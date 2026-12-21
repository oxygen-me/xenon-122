"""Tests for managed subprocess cleanup."""

import logging

from unittest.mock import Mock

import pytest

from xenon.tools.process_cleanup import cleanup_process


@pytest.fixture
def resources():
    parent = Mock()

    process = parent.process

    readers = [
        parent.first_reader,
        parent.second_reader,
    ]

    return parent, process, readers


def test_cleanup_order(resources):
    parent, process, readers = resources

    cleanup_process(
        process,
        readers,
    )

    names = [
        call[0]
        for call in parent.mock_calls
    ]

    assert names == [
        "process.terminate_tree",
        "process.wait",
        "first_reader.join",
        "second_reader.join",
        "process.close",
    ]


def test_cleanup_without_readers(resources):
    parent, process, _ = resources

    cleanup_process(
        process,
        [],
    )

    assert [
        call[0]
        for call in parent.mock_calls
    ] == [
        "process.terminate_tree",
        "process.wait",
        "process.close",
    ]


@pytest.mark.parametrize(
    "method",
    [
        "terminate_tree",
        "wait",
    ],
)
def test_cleanup_failure(resources, method):
    _, process, readers = resources

    getattr(
        process,
        method,
    ).side_effect = OSError("Cleanup failed")

    with pytest.raises(
        OSError,
        match="Cleanup failed",
    ):
        cleanup_process(
            process,
            readers,
        )

    process.close.assert_called_once_with()


@pytest.mark.parametrize(
    "method",
    [
        "terminate_tree",
        "wait",
        "close",
    ],
)
def test_cleanup_preserves_exception(
    resources,
    method,
    caplog,
):
    _, process, readers = resources

    getattr(
        process,
        method,
    ).side_effect = OSError("Cleanup failed")

    with caplog.at_level(logging.ERROR):
        cleanup_process(
            process,
            readers,
            preserve_exception=True,
        )

    assert "Cleanup failed" in caplog.text


def test_reader_join_failure(resources):
    _, process, readers = resources

    readers[0].join.side_effect = RuntimeError(
        "Reader failure"
    )

    with pytest.raises(
        RuntimeError,
        match="Reader failure",
    ):
        cleanup_process(
            process,
            readers,
        )

    process.close.assert_called_once_with()


def test_close_failure(resources):
    _, process, readers = resources

    process.close.side_effect = OSError(
        "Close failed"
    )

    with pytest.raises(
        OSError,
        match="Close failed",
    ):
        cleanup_process(
            process,
            readers,
        )


def test_multiple_cleanup_failures(
    resources,
    caplog,
):
    _, process, readers = resources

    process.terminate_tree.side_effect = OSError(
        "Termination failed"
    )

    process.close.side_effect = OSError(
        "Close failed"
    )

    with caplog.at_level(logging.ERROR):
        cleanup_process(
            process,
            readers,
            preserve_exception=True,
        )

    assert "Termination failed" in caplog.text
    assert "Close failed" in caplog.text