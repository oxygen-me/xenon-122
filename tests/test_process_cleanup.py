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

    for reader in readers:
        reader.is_alive.return_value = False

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
        "first_reader.is_alive",
        "second_reader.join",
        "second_reader.is_alive",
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

    process.close.assert_called_once_with(skip_streams=True)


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

    process.close.assert_called_once_with(skip_streams=True)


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


def test_first_cleanup_failure_preserved(resources):
    _, process, readers = resources

    original = OSError("Termination failed")
    secondary = OSError("Close failed")

    process.terminate_tree.side_effect = original
    process.close.side_effect = secondary

    with pytest.raises(OSError) as raised:
        cleanup_process(
            process,
            readers,
        )

    assert raised.value is original

    process.close.assert_called_once_with(skip_streams=True)


def test_wait_failure_preserved_when_close_fails(
    resources,
):
    _, process, readers = resources

    original = OSError("Wait failed")

    process.wait.side_effect = original

    process.close.side_effect = OSError(
        "Close failed"
    )

    with pytest.raises(OSError) as raised:
        cleanup_process(
            process,
            readers,
        )

    assert raised.value is original


def test_remaining_readers_joined_after_failure(
    resources,
):
    _, process, readers = resources

    original = RuntimeError("Reader failed")

    readers[0].join.side_effect = original

    with pytest.raises(RuntimeError) as raised:
        cleanup_process(
            process,
            readers,
        )

    assert raised.value is original

    readers[0].join.assert_called_once_with(timeout=3.0)
    readers[1].join.assert_called_once_with(timeout=3.0)

    process.close.assert_called_once_with(skip_streams=True)


def test_multiple_reader_failures_preserve_first(
    resources,
):
    _, process, readers = resources

    original = RuntimeError("First reader failed")

    readers[0].join.side_effect = original

    readers[1].join.side_effect = RuntimeError(
        "Second reader failed"
    )

    with pytest.raises(RuntimeError) as raised:
        cleanup_process(
            process,
            readers,
        )

    assert raised.value is original

    readers[1].join.assert_called_once_with(timeout=3.0)

    process.close.assert_called_once_with(skip_streams=True)


def test_reader_failure_preserved_when_close_fails(
    resources,
):
    _, process, readers = resources

    original = RuntimeError("Reader failed")

    readers[0].join.side_effect = original

    process.close.side_effect = OSError(
        "Close failed"
    )

    with pytest.raises(RuntimeError) as raised:
        cleanup_process(
            process,
            readers,
        )

    assert raised.value is original


def test_all_reader_failures_logged(
    resources,
    caplog,
):
    _, process, readers = resources

    readers[0].join.side_effect = RuntimeError(
        "First reader failed"
    )

    readers[1].join.side_effect = RuntimeError(
        "Second reader failed"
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

    assert "First reader failed" in caplog.text
    assert "Second reader failed" in caplog.text
    assert "Close failed" in caplog.text


@pytest.mark.parametrize(
    "method",
    ["terminate_tree", "wait"],
)
def test_readers_not_joined_after_process_failure(
    resources,
    method,
):
    _, process, readers = resources

    getattr(process, method).side_effect = OSError(
        "Process cleanup failed"
    )

    with pytest.raises(OSError):
        cleanup_process(
            process,
            readers,
        )

    for reader in readers:
        reader.join.assert_not_called()

    process.close.assert_called_once_with(skip_streams=True)


def test_active_exception_preserved(resources):
    _, process, readers = resources

    original = ValueError("Execution failed")

    process.terminate_tree.side_effect = OSError(
        "Termination failed"
    )

    process.close.side_effect = OSError(
        "Close failed"
    )

    with pytest.raises(ValueError) as raised:
        try:
            raise original

        finally:
            cleanup_process(
                process,
                readers,
                preserve_exception=True,
            )

    assert raised.value is original


def test_cleanup_preserves_base_exception(resources):
    _, process, readers = resources

    original = KeyboardInterrupt()

    process.terminate_tree.side_effect = original

    process.close.side_effect = OSError(
        "Close failed"
    )

    with pytest.raises(KeyboardInterrupt) as raised:
        cleanup_process(
            process,
            readers,
        )

    assert raised.value is original

    process.close.assert_called_once_with(skip_streams=True)


def test_stuck_reader_skips_stream_closure(resources):
    _, process, readers = resources
    readers[0].is_alive.return_value = True
    with pytest.raises(OSError, match="reader did not stop"):
        cleanup_process(process, readers)
    readers[0].join.assert_called_once_with(timeout=3.0)
    readers[1].join.assert_called_once_with(timeout=3.0)
    process.close.assert_called_once_with(skip_streams=True)


def test_cleanup_wait_is_bounded(resources):
    _, process, readers = resources
    cleanup_process(process, readers)
    process.wait.assert_called_once_with(timeout=3.0)
