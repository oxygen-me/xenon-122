"""Cleanup of managed subprocesses and output readers."""

import logging

from collections.abc import Sequence
from threading import Thread

from xenon.tools.managed_process import CLEANUP_TIMEOUT, ManagedProcess


logger = logging.getLogger(__name__)


def read_owned_stream(target, stream, *args, **kwargs) -> None:
    try:
        target(stream, *args, **kwargs)
    finally:
        stream.close()


def join_reader(reader: Thread) -> None:
    reader.join(timeout=CLEANUP_TIMEOUT)
    if reader.is_alive():
        raise OSError("Managed process reader did not stop.")


def cleanup_process(
    process: ManagedProcess,
    readers: Sequence[Thread],
    *,
    preserve_exception: bool = False,
) -> None:
    """Terminate a process tree and release its resources."""

    failures: list[BaseException] = []

    unsafe_streams = False
    try:
        process.terminate_tree()
        process.wait(timeout=CLEANUP_TIMEOUT)

        for reader in readers:
            try:
                join_reader(reader)

            except BaseException as error:
                unsafe_streams = True
                failures.append(error)

                logger.exception(
                    "Unable to join managed process reader."
                )

    except BaseException as error:
        unsafe_streams = bool(readers)
        failures.append(error)

        logger.exception(
            "Unable to terminate managed process."
        )

    finally:
        try:
            if unsafe_streams:
                process.close(skip_streams=True)
            else:
                process.close()

        except BaseException as error:
            failures.append(error)

            logger.exception(
                "Unable to close managed process."
            )

    if failures and not preserve_exception:
        raise failures[0]