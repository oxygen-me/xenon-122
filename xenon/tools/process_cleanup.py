"""Cleanup of managed subprocesses and output readers."""

import logging

from collections.abc import Sequence
from threading import Thread

from xenon.tools.managed_process import ManagedProcess


logger = logging.getLogger(__name__)


def cleanup_process(
    process: ManagedProcess,
    readers: Sequence[Thread],
    *,
    preserve_exception: bool = False,
) -> None:
    """Terminate a process tree and release its resources."""

    try:
        process.terminate_tree()
        process.wait()

        for reader in readers:
            reader.join()

    except BaseException:
        if not preserve_exception:
            raise

        logger.exception(
            "Unable to terminate managed process."
        )

    finally:
        try:
            process.close()

        except BaseException:
            if not preserve_exception:
                raise

            logger.exception(
                "Unable to close managed process."
            )